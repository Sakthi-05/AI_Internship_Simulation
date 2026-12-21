"""Offline rehearsal of the actual operator runner; no native Gemini requests."""
import hashlib,json,logging,os
from pathlib import Path
from datetime import datetime,timezone
from uuid import uuid4
from zipfile import ZipFile
from unittest.mock import patch
import httpx
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from pytest import MonkeyPatch

u=make_url(os.environ.get('DATABASE_URL',''))
if (u.host,u.port,u.username,u.database)!=('127.0.0.1',55482,'aiwsepilot','aiwse_lifecycle_rehearsal'): raise RuntimeError('Unsafe rehearsal target')
engine=create_engine(u)
with engine.connect() as c:
 name,path,head=c.execute(text("SELECT current_database(),current_setting('data_directory'),(SELECT version_num FROM alembic_version)")).one()
 if name!='aiwse_lifecycle_rehearsal' or 'aiwse_lifecycle_pilot_20261201' not in path or head!='phase8_telemetry_001': raise RuntimeError('Unsafe database identity')
from app.main import scheduler
from app.services import baseline_generation,internship_blueprint,internship_task_generation,internship_evaluator,internship_workplace_ai
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_technical_onboarding import api,checked
from test_internship_submissions import zip_payload
from phase8_demo import ProjectTasks,ProjectEvaluation,ProjectDefence,ProjectWorkplace,PROJECT_CHECKS,WORKPLACE_EVIDENCE,project_answer
import lifecycle_pilot as pilot
logging.getLogger('httpx').setLevel(logging.WARNING)
root=Path(__file__).resolve().parents[2]/'docs/implementation/lifecycle_experiment/offline_runner_rehearsal'/datetime.now(timezone.utc).strftime('attempt_%Y%m%dT%H%M%S%fZ')
pilot.OUT=root; pilot.STATE=root/'checkpoint.json'; pilot.EMAIL='offline-runner-'+uuid4().hex+'@example.invalid'
state=pilot.load(); state['model']='offline-controlled-provider'; clock=pilot.Clock(state); clock.advance(1)
fixture=api.__wrapped__(engine); client,sessions=next(fixture)
if scheduler.running: raise RuntimeError('Unexpected scheduler')
patches=pilot.install_clock(clock)
async def no_network(*args,**kwargs): raise RuntimeError('Network blocked in offline rehearsal')
def payload(value):
 path=root/'operator_payload.json'; pilot.atomic(path,value); return str(path)
def last(group): return json.loads((root/state[group][-1]).read_text(encoding='utf8'))
def freeze(task,version,content):
 folder=root/'tasks'/f"{task['sequence']:02d}"; spec=folder/'task_specification.json'; fmt=task['task']['submission_format']
 path=folder/f'submission_v{version}.zip' if fmt=='zip' else folder/f'submission_v{version}.txt'
 if fmt=='zip':
  with ZipFile(path,'x') as archive: archive.writestr('README.md',content)
 else: path.write_text(content,encoding='utf8')
 ref={'label':'provisional_automated_reference_not_independent_human','submission_version':version,'task_specification_sha256':hashlib.sha256(spec.read_bytes()).hexdigest(),'artifact_sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'criteria':{x['id']:{'status':'unmet' if version==1 and task['sequence']==1 else 'passed'} for x in task['task']['criteria']},'expected_outcome':'CHANGES_REQUESTED' if version==1 and task['sequence']==1 else 'APPROVED'}
 pilot.atomic(folder/f'reference_v{version}.json',ref)
try:
 with MonkeyPatch.context() as mp,patch.object(httpx.AsyncClient,'post',no_network):
  mp.setattr(baseline_generation,'get_ai_service',Provider); mp.setattr(internship_blueprint,'get_ai_service',lambda:BlueprintProvider(sessions))
  mp.setattr(internship_task_generation,'get_ai_service',lambda:ProjectTasks(sessions))
  class DebugEvaluation(ProjectEvaluation):
   async def generate_json(self,prompt,system):
    try: return await super().generate_json(prompt,system)
    except Exception as exc: print('Controlled evaluation fixture error:',type(exc).__name__,str(exc),flush=True); raise
  mp.setattr(internship_evaluator,'get_ai_service',DebugEvaluation)
  defence=ProjectDefence(sessions); defence.final_coverage=True; workplace=ProjectWorkplace(); workplace.mode='written'
  class Dispatch:
   async def generate_json(self,prompt,system):
    data=json.loads(prompt); name=data['schema'].get('title',''); result=await (defence if name in ('Synthesis','QuestionSet','SprintAssessment') else workplace).generate_json(prompt,system)
    if name=='Synthesis':
     ctx=data['context']; ref=ctx['references']['workplace'][0]; basis='acknowledgement' if 'acknowledgement' in ctx['evidence_index'][ref]['kinds'] else 'workplace_response'
     result['workplace_competencies']={'text':'The student acknowledged the requested responsibility.' if basis=='acknowledgement' else 'The student described a local validation step in a workplace response.','evidence_refs':[ref],'basis':basis}
    return result
  mp.setattr(internship_workplace_ai,'get_ai_service',lambda:Dispatch())
  pilot.init(state,client); pilot.baseline(state,client); pilot.blueprint(state,client)
  for sprint in range(1,5):
   for number in range(1,6):
    pilot.task(state,client); current=state['current_task']; task=json.loads((root/current['specification_path']).read_text(encoding='utf8'))
    if sprint==1 and number==1:
     headers=pilot.auth(client); workspace='/api/internships-v2/workspaces/'+state['workspace_id']; before=checked(client.get(workspace+'/timing',headers=headers))
     checked(client.post(workspace+'/timing',headers=headers,json={'action':'pause'})); clock.advance(3600)
     during=checked(client.get(workspace+'/timing',headers=headers))
     if during['elapsed_seconds']!=before['elapsed_seconds']: raise AssertionError('Paused time was not excluded')
     checked(client.post(workspace+'/timing',headers=headers,json={'action':'resume'}))
    clock.advance(7200)
    if sprint==1 and number==1:
     pilot.workplace_action(state,client,'mentor',payload({'agent_id':'technical_lead','message':'How should I check local setup?'}))
     freeze(task,1,'# Setup\nNo verification procedure was supplied.'); pilot.submission_version(state,client)
     if state['phase']!='revision_required': raise AssertionError('Revision gate was not exercised')
     headers=pilot.auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']
     blocked=client.post(base+'/submissions/zip',headers=headers|{'Content-Type':'application/zip'},params={'request_id':str(uuid4())},content=zip_payload('README.md','blocked cooldown submission'))
     if blocked.status_code!=409: raise AssertionError('Cooldown was not enforced before revision')
     clock.advance(120); version=2
    else: version=1
    check=PROJECT_CHECKS[(sprint-1)*5+number-1]; title=task['task']['title']
    content=f'# {title}\nSetup reproduced with troubleshooting.\nExpected: {check}.\nObserved: {check} in the supplied fixture description.\nTroubleshooting: Compare the expected and observed fixture rows.\n'
    freeze(task,version,content); pilot.submission_version(state,client)
    if state['phase']!='task_accepted': raise AssertionError('Task was not accepted')
    if task['sequence'] in {1,6,7,11,12,17}:
     pilot.workplace_action(state,client,'event-prepare'); event=last('workplace_records')
     if event:
      eid=event['id']; pilot.workplace_action(state,client,'event-ack',payload({'event_id':eid}))
      if event['specification']['mode']=='technical_change':
       from test_internship_submissions import zip_payload
       z=root/'event_change.zip'; z.write_bytes(zip_payload('README.md','Compare available and unavailable rooms with fixture data.'))
       pilot.workplace_action(state,client,'event-zip',payload({'event_id':eid,'artifact_path':str(z)}))
      else: pilot.workplace_action(state,client,'event-text',payload({'event_id':eid,'text':' '.join(x[1] for x in WORKPLACE_EVIDENCE)}))
      response=last('workplace_records'); pilot.workplace_action(state,client,'event-evaluate',payload({'event_id':eid,'response_id':response['id']}))
   pilot.defence_action(state,client,'defence-prepare'); pilot.defence_action(state,client,'defence-start'); started=last('defence_records'); revision=0
   started_at=datetime.fromisoformat(started['started_at'].replace('Z','+00:00')); deadline=datetime.fromisoformat(started['deadline_at'].replace('Z','+00:00'))
   if (deadline-started_at).total_seconds()!=1800: raise AssertionError('Defence deadline differs from 30 minutes')
   for q in started['questions']:
    pilot.defence_action(state,client,'defence-answer',payload({'question_id':q['id'],'revision':revision,'answer':project_answer(sprint,q['id'])})); revision=last('defence_records')['answer_revision']
   pilot.defence_action(state,client,'defence-submit',payload({'revision':revision})); pilot.defence_action(state,client,'defence-evaluate')
  pilot.final_action(state,client)
  final=json.loads((root/state['final_record']).read_text(encoding='utf8'))
  sprint_times=final['data']['timing']['sprints']
  if len(sprint_times)!=4 or any(x['elapsed_seconds']<36000 or x['elapsed_seconds']>36300 for x in sprint_times): raise AssertionError('Final sprint timing is inconsistent')
  if state['phase']!='completed' or len(state.get('reviewed_sprints',[]))!=4: raise AssertionError('Lifecycle incomplete')
  pilot.atomic(root/'verification.json',{'status':'passed','network_requests':0,'tasks':20,'sprints':4,'pdf':True,'fixture_based':True,'direct_progression_state_writes':0})
  print('Actual runner offline rehearsal passed: 20 tasks, four reviews, event flows, revision, mentoring and PDF.',flush=True)
except Exception as exc:
 pilot.atomic(root/'verification.json',{'status':'failed','reason':type(exc).__name__+': '+str(exc)[:500],'network_requests':0}); raise
finally:
 for x in reversed(patches): x.stop()
 fixture.close(); engine.dispose()
