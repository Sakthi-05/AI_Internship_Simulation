"""Offline four-sprint rehearsal; controlled fixtures, no live Gemini or state edits."""
import json,sys,logging
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from pytest import MonkeyPatch
import httpx

ROOT=Path(__file__).resolve().parents[2]
OUTPUT=ROOT/'docs/implementation/lifecycle_experiment/offline_rehearsal'/datetime.now(timezone.utc).strftime('attempt_%Y%m%dT%H%M%S%fZ')
url=make_url(__import__('os').environ.get('DATABASE_URL',''))
if (url.host,url.port,url.username,url.database)!=('127.0.0.1',55482,'aiwsepilot','aiwse_lifecycle_rehearsal'):
 raise RuntimeError('Refusing a non-rehearsal database')
engine=create_engine(url)
with engine.connect() as c:
 db,user,port,path,head=c.execute(text("SELECT current_database(), current_user, inet_server_port(), current_setting('data_directory'), (SELECT version_num FROM alembic_version)")).one()
 if (db,user,port,head)!=('aiwse_lifecycle_rehearsal','aiwsepilot',55482,'phase8_telemetry_001') or 'aiwse_lifecycle_pilot_20261201' not in path:
  raise RuntimeError('Rehearsal database identity mismatch')

from app.main import scheduler
logging.getLogger("httpx").setLevel(logging.WARNING)
from app.services import baseline_generation,internship_blueprint,internship_task_generation,internship_evaluator,internship_workplace_ai
from lifecycle_pilot import install_clock
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import bootstrap,zip_payload
from test_technical_onboarding import api,account,checked
from phase8_demo import ProjectTasks,ProjectEvaluation,ProjectDefence,ProjectWorkplace,PROJECT_CHECKS,WORKPLACE_EVIDENCE,submit_artifact,project_answer

class Clock:
 def __init__(self): self.value=datetime.now(timezone.utc)+timedelta(minutes=2)
 def now(self): return self.value
 def advance(self,**kwargs):
  delta=timedelta(**kwargs)
  if delta.total_seconds()<=0: raise ValueError('Clock must increase')
  self.value+=delta

clock=Clock(); report={'mode':'offline_controlled_provider_fixtures','network_requests':0,'direct_progression_state_writes':0,'tasks':[],'sprints':[],'events':[],'issues':[]}
def save():
 OUTPUT.mkdir(parents=True,exist_ok=True)
 (OUTPUT/'rehearsal.json').write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf8')

async def deny_network(*args,**kwargs): raise RuntimeError('Offline rehearsal network forbidden')
fixture=api.__wrapped__(engine); client,sessions=next(fixture)
if scheduler.running: raise RuntimeError('Scheduler unexpectedly running')
patches=install_clock(clock)
try:
 with MonkeyPatch.context() as mp,patch.object(httpx.AsyncClient,'post',deny_network):
  mp.setattr(baseline_generation,'get_ai_service',Provider)
  mp.setattr(internship_blueprint,'get_ai_service',lambda: BlueprintProvider(sessions))
  mp.setattr(internship_task_generation,'get_ai_service',lambda: ProjectTasks(sessions))
  mp.setattr(internship_evaluator,'get_ai_service',ProjectEvaluation)
  defence=ProjectDefence(sessions); defence.final_coverage=True
  workplace=ProjectWorkplace(); workplace.mode='written'
  class Dispatch:
   async def generate_json(self,prompt,system):
    payload=json.loads(prompt); name=payload['schema'].get('title','')
    result=await (defence if name in ('Synthesis','QuestionSet','SprintAssessment') else workplace).generate_json(prompt,system)
    if name=='Synthesis':
     context=payload['context']; ref=context['references']['workplace'][0]; kinds=context['evidence_index'][ref]['kinds']
     if 'acknowledgement' in kinds:
      result['workplace_competencies']={'text':'The student acknowledged the requested responsibility.','evidence_refs':[ref],'basis':'acknowledgement'}
     else:
      result['workplace_competencies']={'text':'The student described a local validation step in a workplace response.','evidence_refs':[ref],'basis':'workplace_response'}
    return result
  mp.setattr(internship_workplace_ai,'get_ai_service',lambda:Dispatch())
  headers,_=account(client); path,_,task=bootstrap(client,headers,'frontend_developer'); task=checked(client.get(path+'/task',headers=headers))
  for sprint in range(1,5):
   for number in range(1,6):
    if sprint!=1 or number!=1:
     task=checked(client.post(path+'/task/prepare',headers=headers))
     if not task or task.get('sequence')!=(sprint-1)*5+number: raise AssertionError('Task sequence or generation failure')
     task=checked(client.post(path+'/task/'+task['task_id']+'/start',headers=headers))
    if sprint==1 and number==1:
     mentor=checked(client.post(path+'/workplace/chat',headers=headers,json={'request_id':str(uuid4()),'task_id':task['task_id'],'agent_id':'technical_lead','message':'How can I verify my setup without external deployment?'}))
     if mentor['status']!='completed': raise AssertionError('Controlled mentor not completed')
    task_path=path+'/task/'+task['task_id']; title=task['task']['title']
    clock.advance(hours=2)
    if sprint==1 and number==1:
     weak=submit_artifact(client,headers,task_path,task,f'# {title}\nNo verification procedure was supplied.')
     weak_result=checked(client.post(task_path+'/submissions/'+weak['id']+'/evaluate',headers=headers))
     if weak_result.get('outcome')!='CHANGES_REQUESTED': raise AssertionError('Controlled revision did not require changes')
     clock.advance(minutes=2)
    check=PROJECT_CHECKS[(sprint-1)*5+number-1]
    content=(f'# {title}\nSetup reproduced with troubleshooting for this project milestone.\n'
             f'Expected: {check}.\nObserved: {check} in the supplied fixture description.\n'
             f'Troubleshooting: If the check for {title.lower()} differs, record the room, expected result and corresponding fixture row before changing the implementation.\n'
             'Static synthetic fixture documentation.')
    if task['sequence']%3==0: content+='\nBoundary: An empty fixture must show no selectable room and keep the current filter.'
    submission=submit_artifact(client,headers,task_path,task,content)
    result=checked(client.post(task_path+'/submissions/'+submission['id']+'/evaluate',headers=headers))
    if result.get('outcome')!='APPROVED': raise AssertionError('Controlled task not accepted: '+str(result.get('failure_code') or result.get('outcome')))
    started=datetime.fromisoformat(task['started_at'].replace('Z','+00:00')); submitted=datetime.fromisoformat(submission['submitted_at'].replace('Z','+00:00'))
    seconds=(submitted-started).total_seconds()
    if seconds<7199 or seconds>7400: raise AssertionError(f'Domain timestamp mismatch: {seconds}')
    report['tasks'].append({'sequence':task['sequence'],'outcome':result['outcome'],'domain_elapsed_seconds':seconds}); save()
    print(f'Offline rehearsal: task {task["sequence"]}/20 accepted; elapsed {seconds:.0f}s',flush=True)
    if task['sequence'] in {1,6,7,11,12,17}:
     event=checked(client.post(path+'/workplace/events/prepare',headers=headers))
     if event:
      ep=path+'/workplace/events/'+event['id']; checked(client.post(ep+'/acknowledge',headers=headers))
      if event['specification']['mode']!='technical_change':
       response=checked(client.post(ep+'/responses/text',headers=headers,json={'request_id':str(uuid4()),'text':' '.join(x[1] for x in WORKPLACE_EVIDENCE)}))
      else:
       response=checked(client.post(ep+'/responses/zip',headers=headers|{'Content-Type':'application/zip'},params={'request_id':str(uuid4())},content=zip_payload('README.md','Compare available and unavailable rooms with fixture data for '+title+'.')))
      outcome=checked(client.post(ep+'/responses/'+response['id']+'/evaluate',headers=headers))
      if outcome['evaluation']['verdict']!='ACCEPTED': raise AssertionError('Workplace response failed')
      report['events'].append({'sprint':sprint,'mode':event['specification']['mode'],'verdict':'ACCEPTED'}); save()
   workspace=checked(client.get(path,headers=headers))
   if workspace['status']!='sprint_review': raise AssertionError('Sprint gate did not open: '+workspace['status'])
   base=path+f'/sprints/{sprint}/defence'; ready=checked(client.post(base+'/prepare',headers=headers))
   if ready['status']!='ready': raise AssertionError('Defence generation failed: '+str(ready.get('failure_code')))
   started=checked(client.post(base+'/start',headers=headers)); revision=0
   for q in started['questions']:
    answer=checked(client.put(base+'/answers/'+q['id'],headers=headers,json={'revision':revision,'answer':project_answer(sprint,q['id'])})); revision=answer['answer_revision']
   checked(client.post(base+'/submit',headers=headers,json={'revision':revision}))
   reviewed=checked(client.post(base+'/evaluate',headers=headers))
   if reviewed['status']!='reviewed': raise AssertionError('Sprint review failed: '+str(reviewed.get('failure_code')))
   workspace=checked(client.get(path,headers=headers))
   if workspace['sprints'][sprint-1]['status']!='completed': raise AssertionError('Sprint not published')
   report['sprints'].append({'sprint':sprint,'status':'reviewed','remaining_seconds':workspace['sprints'][sprint-1].get('remaining_seconds')}); save()
   print(f'Offline rehearsal: sprint {sprint}/4 reviewed',flush=True)
  final=checked(client.post(path+'/final',headers=headers))
  if final['status']!='completed': raise AssertionError('Final report failed: '+str(final.get('failure_code') or final.get('blockers')))
  pdf=client.get(path+'/final/pdf',headers=headers)
  if pdf.status_code!=200 or not pdf.content.startswith(b'%PDF-'): raise AssertionError('PDF unavailable')
  OUTPUT.mkdir(parents=True,exist_ok=True); (OUTPUT/'controlled_rehearsal.pdf').write_bytes(pdf.content)
  report.update(status='completed',pdf_bytes=len(pdf.content),workspace_status=checked(client.get(path,headers=headers))['status']); save()
  print('Offline rehearsal complete: four sprints, 20 tasks and PDF.',flush=True)
except Exception as exc:
 report['status']='failed'; report['issues'].append(type(exc).__name__+': '+str(exc)[:500]); save(); raise
finally:
 for item in reversed(patches): item.stop()
 fixture.close(); engine.dispose()
