"""Isolated live lifecycle pilot: durable checkpoints and bounded transport.

Runs an in-process production FastAPI application without its scheduler. No AI
response is mocked. All submissions require a separately frozen artifact and
reference; the runner never invents a grade or bypasses workflow gates.
"""
import argparse, asyncio, hashlib, json, os, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/implementation/lifecycle_experiment/pilot_frontend'
STATE=OUT/'checkpoint.json'
TARGET=('127.0.0.1',55482,'aiwsepilot','aiwse_lifecycle_pilot')
EMAIL='lifecycle-pilot-frontend@example.invalid'
PASSWORD='isolated-pilot-local-only-2026'
CAP=180

def check_url(value):
 from sqlalchemy.engine import make_url
 url=make_url(value)
 if (url.host,url.port,url.username,url.database)!=TARGET or url.get_backend_name()!='postgresql':
  raise ValueError('Refusing non-pilot PostgreSQL target')
 return url

def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_name(path.name+'.tmp'); temp.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
 for attempt in range(8):
  try: os.replace(temp,path); break
  except PermissionError:
   if attempt==7: raise
   time.sleep(.1*(attempt+1))

def load():
 if not STATE.exists():
  return {'version':1,'role':'frontend_developer','clock':datetime.now(timezone.utc).isoformat(),
          'phase':'new','requests':[],'operations':[],'inflight':None,'stop':None,'artifacts':[]}
 return json.loads(STATE.read_text(encoding='utf8'))

def check_budget(state):
 if state.get('inflight'): raise RuntimeError('Prior operation is ambiguous; inspect and reconcile before any retry')
 if state.get('stop'): raise RuntimeError('Provider stop recorded; inspect before resuming')
 if len(state['requests'])>=CAP: raise RuntimeError('180-request pilot ceiling reached')

def verify_database():
 from sqlalchemy import create_engine,text
 url=check_url(os.environ.get('DATABASE_URL',''))
 engine=create_engine(url,pool_pre_ping=True)
 with engine.connect() as c:
  db,user,port,path,head=c.execute(text("SELECT current_database(),current_user,inet_server_port(),current_setting('data_directory'),(SELECT version_num FROM alembic_version)" )).one()
  if (db,user,port)!=(TARGET[3],TARGET[2],TARGET[1]) or 'aiwse_lifecycle_pilot_20261201' not in path or head!='phase8_telemetry_001':
   raise RuntimeError('Pilot database identity or migration head mismatch')
 engine.dispose()

class Clock:
 def __init__(self,state): self.state=state
 def now(self):
  stored=datetime.fromisoformat(self.state['clock']); floor=datetime.now(timezone.utc)+timedelta(seconds=120)
  value=max(stored+timedelta(milliseconds=1),floor); self.state['clock']=value.isoformat(); return value
 def advance(self,seconds):
  if seconds<=0: raise ValueError('Clock must advance monotonically')
  self.state['clock']=(self.now()+timedelta(seconds=seconds)).isoformat(); atomic(STATE,self.state)

def install_clock(clock):
 # Experiment-only injection: business timestamps use the virtual clock. Provider
 # telemetry stays on wall time, and request latency is measured by perf_counter.
 from app.services.baseline_lifecycle import now as original
 from app.services.technical_onboarding import now as onboarding_now
 from app.models.base import TimestampMixin
 from sqlalchemy import event
 from sqlalchemy.orm import Session
 patches=[]
 for module in tuple(sys.modules.values()):
  name=getattr(module,'__name__','') if module else ''
  if name.startswith('app.') and name!='app.services.internship_telemetry' and getattr(module,'now',None) in (original,onboarding_now):
   patches.append(patch.object(module,'now',clock.now)); patches[-1].start()
 def stamp(session,flush_context,instances):
  for row in session.new:
   if isinstance(row,TimestampMixin):
    if getattr(row,'created_at',None) is None: row.created_at=clock.now()
    if getattr(row,'updated_at',None) is None: row.updated_at=clock.now()
  for row in session.dirty:
   if isinstance(row,TimestampMixin) and session.is_modified(row,include_collections=False): row.updated_at=clock.now()
 event.listen(Session,'before_flush',stamp)
 class Listener:
  def stop(self): event.remove(Session,'before_flush',stamp)
 patches.append(Listener())
 return patches

def setup_client(state):
 from fastapi.testclient import TestClient
 from app.main import app,scheduler
 if scheduler.running: raise RuntimeError('Unrelated scheduler must remain disabled')
 return TestClient(app)

def json_response(response):
 if not 200<=response.status_code<300:
  raise RuntimeError('HTTP '+str(response.status_code)+' '+response.text[:800])
 return response.json()

def auth(client):
 response=client.post('/api/auth/login',json={'email':EMAIL,'password':PASSWORD})
 data=json_response(response); return {'Authorization':'Bearer '+data['access_token']}

def start_transport(state,operation):
 import httpx
 from app.services.ai.ai_service import GeminiAuthenticationError
 original=httpx.AsyncClient.post
 async def recorded(client,url,*args,**kwargs):
  if 'generativelanguage.googleapis.com' not in str(url): return await original(client,url,*args,**kwargs)
  if state.get('stop') or len(state['requests'])>=CAP: raise GeminiAuthenticationError('Experiment transport stop')
  wait=max(0,8-(time.time()-state.get('last_request_epoch',0)))
  if wait: await asyncio.sleep(wait)
  event={'request_id':str(uuid4()),'operation_id':operation['id'],'phase':operation['phase'],
         'timestamp_utc':datetime.now(timezone.utc).isoformat(),'retry_or_call_index':sum(x['operation_id']==operation['id'] for x in state['requests']),
         'pacing_wait_seconds':round(wait,3),'model':state['model']}
  state['requests'].append(event); state['last_request_epoch']=time.time(); atomic(STATE,state); start=time.perf_counter()
  try:
   response=await original(client,url,*args,**kwargs); event['http_status']=response.status_code
   if response.is_success:
    usage=response.json().get('usageMetadata') or {}; event['tokens']={k:usage.get(k) for k in ('promptTokenCount','candidatesTokenCount','totalTokenCount')}
   else:
    event['retry_after']=response.headers.get('Retry-After')
    if response.status_code in (401,402,403,429) or (response.status_code==503 and (event['retry_after'] or (len(state['requests'])>1 and state['requests'][-2].get('http_status')==503))):
     state['stop']={'status':response.status_code,'retry_after':event['retry_after'],'at':event['timestamp_utc']}
   return response
  except Exception as exc:
   event['transport_error']=type(exc).__name__; state['stop']={'status':'transport_error','reason':type(exc).__name__}; raise
  finally:
   event['request_latency_ms']=round((time.perf_counter()-start)*1000,1); atomic(STATE,state)
 return patch.object(httpx.AsyncClient,'post',recorded)

def operate(state,phase,fn):
 check_budget(state)
 operation={'id':str(uuid4()),'phase':phase,'start_utc':datetime.now(timezone.utc).isoformat(),'clock_start':state['clock']}
 state['operations'].append(operation); state['inflight']=operation['id']; atomic(STATE,state); start=time.perf_counter()
 try:
  with start_transport(state,operation): value=fn()
  operation['status']='completed'; return value
 except Exception as exc:
  operation['status']='failed'; operation['failure']=str(exc)[:500]; raise
 finally:
  operation['elapsed_ms']=round((time.perf_counter()-start)*1000,1); operation['request_count']=sum(x['operation_id']==operation['id'] for x in state['requests'])
  if operation['status']=='completed': state['inflight']=None
  atomic(STATE,state)

def init(state,client):
 if state['phase']!='new': raise RuntimeError('Pilot account already initialized')
 from test_phase1_baseline_e2e import finalize_profile
 from test_technical_onboarding import checked
 def work():
  registered=json_response(client.post('/api/auth/register',json={'email':EMAIL,'password':PASSWORD,'full_name':'Synthetic Pilot Student'}))
  headers=auth(client); checked(client.put('/api/students/me',headers=headers,json={'career_goal':'Learn through a simulation','domain':'Education'}))
  profile=finalize_profile(client,headers,'frontend_developer')
  state['student_id']=registered['student_id']; state['profile_id']=profile.get('id'); state['phase']='profile_ready'; atomic(STATE,state)
 operate(state,'profile',work)

def baseline(state,client):
 if state['phase']!='profile_ready': raise RuntimeError('Baseline requires a finalized profile')
 def work():
  headers=auth(client); result=json_response(client.post('/api/baseline-v2/prepare',headers=headers))
  state['baseline_id']=result['id']; state['baseline_prepare_status']=result['status']; atomic(STATE,state)
  if result['status']!='ready': raise RuntimeError('Baseline generation did not reach ready: '+str(result.get('failure_code')))
  path='/api/baseline-v2/'+result['id']; started=json_response(client.post(path+'/start',headers=headers))
  # Intentionally unanswered; preserve legitimate baseline scoring, no private keys read.
  result=json_response(client.post(path+'/submit',headers=headers)); state['baseline_submission']=result.get('status'); state['phase']='baseline_submitted'; atomic(STATE,state)
 operate(state,'baseline_generation_and_submission',work)

def blueprint(state,client):
 if state['phase']!='baseline_submitted': raise RuntimeError('Blueprint requires a submitted baseline')
 def work():
  headers=auth(client); result=json_response(client.post('/api/internships-v2/blueprints/prepare',headers=headers))
  state['blueprint_id']=result['id']; state['blueprint_status']=result['status']; atomic(STATE,state)
  if result['status'] not in ('ready','verified','generated'): raise RuntimeError('Blueprint did not reach ready: '+str(result.get('failure_code')))
  workspace=json_response(client.post('/api/internships-v2/blueprints/'+result['id']+'/confirm',headers=headers))
  state['workspace_id']=workspace['id']; state['phase']='workspace_ready'; atomic(STATE,state)
 operate(state,'blueprint_generation_and_confirmation',work)

def task(state,client):
 if state['phase'] not in ('workspace_ready','task_accepted'): raise RuntimeError('Current phase does not permit task preparation')
 def work():
  headers=auth(client); path='/api/internships-v2/workspaces/'+state['workspace_id']
  current=json_response(client.get(path+'/task',headers=headers))
  if current is None or (current.get('status')=='eligible' and not current.get('task')): current=json_response(client.post(path+'/task/prepare',headers=headers))
  if not current or not current.get('task'): raise RuntimeError('Task generation did not produce a verified task')
  started=json_response(client.post(path+'/task/'+current['task_id']+'/start',headers=headers))
  sequence=started['sequence']; artifact_dir=OUT/'tasks'/f'{sequence:02d}'; artifact_dir.mkdir(parents=True,exist_ok=True)
  frozen=artifact_dir/'task_specification.json'
  if frozen.exists() and json.loads(frozen.read_text(encoding='utf8'))!=started: raise RuntimeError('Task snapshot differs from existing frozen task')
  if not frozen.exists(): atomic(frozen,started)
  state['current_task']={'task_id':started['task_id'],'sequence':sequence,'specification_path':str(frozen.relative_to(OUT)),
                         'specification_sha256':hashlib.sha256(frozen.read_bytes()).hexdigest()}
  state['phase']='task_started'; atomic(STATE,state)
 operate(state,'task_preparation',work)

def submit_zip(state,client):
 if state['phase']!='task_started': raise RuntimeError('A started task and frozen reference are required')
 current=state['current_task']; directory=OUT/'tasks'/f"{current['sequence']:02d}"
 artifact=directory/'submission_v1.zip'; reference_path=directory/'reference_v1.json'; spec=OUT/current['specification_path']
 reference=json.loads(reference_path.read_text(encoding='utf8'))
 if reference.get('label')!='provisional_automated_reference_not_independent_human': raise RuntimeError('Reference provenance missing')
 if hashlib.sha256(artifact.read_bytes()).hexdigest()!=reference['artifact_sha256'] or hashlib.sha256(spec.read_bytes()).hexdigest()!=reference['task_specification_sha256']:
  raise RuntimeError('Frozen artifact or task does not match its reference')
 if current.get('submission_id'): raise RuntimeError('Submission already exists; reconcile its canonical evaluation rather than uploading again')
 def work():
  headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']+'/submissions'
  request_id=str(uuid4()); current['submission_request_id']=request_id; current['reference_sha256']=hashlib.sha256(reference_path.read_bytes()).hexdigest(); atomic(STATE,state)
  uploaded=json_response(client.post(base+'/zip',headers=headers|{'Content-Type':'application/zip'},params={'request_id':request_id},content=artifact.read_bytes()))
  current['submission_id']=uploaded['id']; current['artifact_sha256']=reference['artifact_sha256']; atomic(STATE,state)
  result=json_response(client.post(base+'/'+uploaded['id']+'/evaluate',headers=headers))
  atomic(directory/'evaluation_v1.json',result)
  current['evaluation_status']=result.get('status'); current['actual_outcome']=result.get('outcome'); current['failure_code']=result.get('failure_code')
  if result.get('status')!='completed': raise RuntimeError('Evaluation did not complete: '+str(result.get('failure_code')))
  state['phase']='task_accepted' if result.get('outcome')=='APPROVED' else 'revision_required'
  state['artifacts'].append({'task':current['sequence'],'submission':uploaded['id'],'reference_sha256':current['reference_sha256'],
                             'artifact_sha256':reference['artifact_sha256'],'expected_outcome':reference['expected_outcome'],'actual_outcome':result.get('outcome')})
  atomic(STATE,state)
 operate(state,'submission_evaluation',work)

def save_response(state,kind,value):
 folder=OUT/'events'; folder.mkdir(parents=True,exist_ok=True)
 name=kind+'_'+str(len(state['operations'])).zfill(4)+'.json'; target=folder/name
 if target.exists(): raise RuntimeError('Refusing to overwrite an existing operation record')
 atomic(target,value); return str(target.relative_to(OUT))

def submission_version(state,client):
 if state['phase'] not in ('task_started','revision_required'): raise RuntimeError('Submission is not allowed in this phase')
 current=state['current_task']; directory=OUT/'tasks'/f"{current['sequence']:02d}"; spec=OUT/current['specification_path']
 version=len(current.get('submissions',[]))+1
 if current.get('submission_id') and not current.get('submissions'): version=2
 reference_path=directory/f'reference_v{version}.json'; reference=json.loads(reference_path.read_text(encoding='utf8'))
 expected_label='provisional_automated_reference_not_independent_human'
 if reference.get('label')!=expected_label or reference.get('submission_version')!=version: raise RuntimeError('Versioned provisional reference is required')
 task_info=json.loads(spec.read_text(encoding='utf8'))['task']; fmt=task_info['submission_format']
 artifact=directory/f'submission_v{version}.zip' if fmt=='zip' else directory/f'submission_v{version}.txt'
 if reference.get('task_specification_sha256')!=hashlib.sha256(spec.read_bytes()).hexdigest() or reference.get('artifact_sha256')!=hashlib.sha256(artifact.read_bytes()).hexdigest(): raise RuntimeError('Frozen task or submission hash mismatch')
 if set(reference.get('criteria',{}))!={c['id'] for c in task_info['criteria']}: raise RuntimeError('Reference must cover every task criterion')
 def work():
  headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']; request_id=str(uuid4())
  pending={'version':version,'request_id':request_id,'artifact_sha256':reference['artifact_sha256'],'reference_sha256':hashlib.sha256(reference_path.read_bytes()).hexdigest()}
  current['pending_submission']=pending; atomic(STATE,state)
  if fmt=='zip': uploaded=json_response(client.post(base+'/submissions/zip',headers=headers|{'Content-Type':'application/zip'},params={'request_id':request_id},content=artifact.read_bytes()))
  else:
   history=json_response(client.get(base+'/submissions',headers=headers)); draft=json_response(client.put(base+'/draft',headers=headers,json={'revision':history['draft']['revision'],'document':artifact.read_text(encoding='utf8')}))
   uploaded=json_response(client.post(base+'/submissions/document',headers=headers,json={'request_id':request_id,'revision':draft['revision']}))
  pending['submission_id']=uploaded['id']; atomic(STATE,state)
  result=json_response(client.post(base+'/submissions/'+uploaded['id']+'/evaluate',headers=headers)); record=directory/f'evaluation_v{version}.json'
  if record.exists(): raise RuntimeError('Evaluation record already exists')
  atomic(record,result)
  pending.update(status=result.get('status'),outcome=result.get('outcome'),failure_code=result.get('failure_code'))
  if result.get('status')!='completed': raise RuntimeError('Evaluation did not complete: '+str(result.get('failure_code')))
  current.setdefault('submissions',[]).append(pending); current.pop('pending_submission',None)
  state['phase']='task_accepted' if result.get('outcome')=='APPROVED' else 'revision_required'; atomic(STATE,state)
  print(f"Task {current['sequence']}/20: {result.get('outcome')}; submissions {version}; API attempts {len(state['requests'])}/{CAP}",flush=True)
 operate(state,'submission_revision' if version>1 else 'submission_evaluation',work)

def workplace_action(state,client,action,payload_path=None):
 if state['phase'] not in ('task_started','task_accepted','revision_required'): raise RuntimeError('Workplace action requires an active task')
 payload=json.loads(Path(payload_path).read_text(encoding='utf8')) if payload_path else {}
 def work():
  headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/workplace'
  if action=='mentor':
   payload['task_id']=state['current_task']['task_id']; payload.setdefault('request_id',str(uuid4())); result=json_response(client.post(base+'/chat',headers=headers,json=payload))
  elif action=='event-prepare': result=json_response(client.post(base+'/events/prepare',headers=headers))
  elif action=='event-ack': result=json_response(client.post(base+'/events/'+payload['event_id']+'/acknowledge',headers=headers))
  elif action=='event-text':
   event=payload['event_id']; result=json_response(client.post(base+'/events/'+event+'/responses/text',headers=headers,json={'request_id':payload.get('request_id',str(uuid4())),'text':payload['text']}))
  elif action=='event-zip':
   event=payload['event_id']; content=Path(payload['artifact_path']).read_bytes(); result=json_response(client.post(base+'/events/'+event+'/responses/zip',headers=headers|{'Content-Type':'application/zip'},params={'request_id':payload.get('request_id',str(uuid4()))},content=content))
  else: result=json_response(client.post(base+'/events/'+payload['event_id']+'/responses/'+payload['response_id']+'/evaluate',headers=headers))
  record=save_response(state,action,result); state.setdefault('workplace_records',[]).append(record); atomic(STATE,state)
  if isinstance(result,dict) and result.get('status')=='failed': raise RuntimeError(action+' failed: '+str(result.get('failure_code')))
 operate(state,action,work)

def defence_action(state,client,action,payload_path=None):
 payload=json.loads(Path(payload_path).read_text(encoding='utf8')) if payload_path else {}
 def work():
  headers=auth(client); workspace='/api/internships-v2/workspaces/'+state['workspace_id']; before=json_response(client.get(workspace,headers=headers))
  sprint=payload.get('sprint') or next((x['number'] for x in before['sprints'] if x['status']=='review'),None)
  if not sprint: raise RuntimeError('No canonical sprint is ready for defence')
  base=workspace+f'/sprints/{sprint}/defence'
  if action=='defence-prepare': result=json_response(client.post(base+'/prepare',headers=headers))
  elif action=='defence-start': result=json_response(client.post(base+'/start',headers=headers))
  elif action=='defence-answer': result=json_response(client.put(base+'/answers/'+payload['question_id'],headers=headers,json={'revision':payload['revision'],'answer':payload['answer']}))
  elif action=='defence-submit': result=json_response(client.post(base+'/submit',headers=headers,json={'revision':payload['revision']}))
  else: result=json_response(client.post(base+'/evaluate',headers=headers))
  state.setdefault('defence_records',[]).append(save_response(state,action,result)); atomic(STATE,state)
  if result.get('status') in ('generation_failed','evaluation_failed'): raise RuntimeError('Defence failed: '+str(result.get('failure_code')))
  if action=='defence-evaluate' and result.get('status')=='reviewed':
   after=json_response(client.get(workspace,headers=headers)); state['phase']='ready_for_final' if sprint==4 else 'task_accepted'; state.setdefault('reviewed_sprints',[]).append(sprint); atomic(STATE,state)
   print(f"Sprint {sprint}/4 reviewed; tasks through {sprint*5}/20; API attempts {len(state['requests'])}/{CAP}",flush=True)
 operate(state,action,work)

def final_action(state,client):
 if state['phase']!='ready_for_final': raise RuntimeError('Four reviewed sprints are required')
 def work():
  headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/final'; result=json_response(client.post(base,headers=headers))
  state['final_record']=save_response(state,'final',result); atomic(STATE,state)
  if result.get('status')!='completed': raise RuntimeError('Final report not completed: '+str(result.get('failure_code') or result.get('blockers')))
  response=client.get(base+'/pdf',headers=headers)
  if response.status_code!=200 or not response.content.startswith(b'%PDF-'): raise RuntimeError('Canonical PDF not available')
  pdf=OUT/'frontend_final.pdf'
  if pdf.exists(): raise RuntimeError('Refusing to overwrite existing PDF')
  pdf.write_bytes(response.content); state['final_pdf_sha256']=hashlib.sha256(response.content).hexdigest(); state['phase']='completed'; atomic(STATE,state)
 operate(state,'final_synthesis_and_pdf',work)

def provider_probe(state):
 import httpx
 from app.core.config import settings
 if (state.get('stop') or {}).get('status')!=503 or not state.get('inflight'): raise RuntimeError('No stopped evaluation to probe')
 previous_probe=state.get('provider_probe')
 if previous_probe:
  previous_request=next((r for r in state['requests'] if r.get('request_id')==previous_probe.get('request_id')),None)
  if previous_probe.get('status')=='pending' or not previous_request or previous_request.get('timestamp_utc','')>=(state.get('stop') or {}).get('at',''):
   raise RuntimeError('Availability probe already recorded for this stop; inspect before another attempt')
  state.setdefault('provider_probe_history',[]).append(previous_probe); state.pop('provider_probe',None)
 if len(state['requests'])>=CAP: raise RuntimeError('180-request pilot ceiling reached')
 proof_root=ROOT/'docs/implementation/lifecycle_experiment/offline_runner_rehearsal'
 proofs=sorted(proof_root.glob('attempt_*/verification.json'),reverse=True)
 if not proofs or json.loads(proofs[0].read_text(encoding='utf8')).get('status')!='passed': raise RuntimeError('Final offline rehearsal is not verified')
 item={'request_id':str(uuid4()),'operation_id':'availability-probe','phase':'availability_probe','timestamp_utc':datetime.now(timezone.utc).isoformat(),
       'retry_or_call_index':0,'pacing_wait_seconds':0,'model':settings.GEMINI_MODEL}
 state['requests'].append(item); state['provider_probe']={'status':'pending','request_id':item['request_id']}; atomic(STATE,state); start=time.perf_counter()
 try:
  url='https://generativelanguage.googleapis.com/v1beta/models/'+settings.GEMINI_MODEL+':generateContent'
  response=httpx.post(url,headers={'x-goog-api-key':settings.GEMINI_API_KEY},json={'contents':[{'parts':[{'text':'Reply OK.'}]}],'generationConfig':{'maxOutputTokens':16}},timeout=45)
  item['http_status']=response.status_code; item['retry_after']=response.headers.get('Retry-After')
  if response.is_success:
   body=response.json(); usage=body.get('usageMetadata') or {}; item['tokens']={k:usage.get(k) for k in ('promptTokenCount','candidatesTokenCount','totalTokenCount')}
   valid=bool(body.get('candidates')); state['provider_probe']['status']='available' if valid else 'invalid_response'
  else: state['provider_probe']['status']='unavailable'
 except Exception as exc:
  item['transport_error']=type(exc).__name__; state['provider_probe']['status']='unavailable'
 finally:
  item['request_latency_ms']=round((time.perf_counter()-start)*1000,1); atomic(STATE,state)
 print(json.dumps({'probe_status':state['provider_probe']['status'],'http_status':item.get('http_status'),'requests':len(state['requests'])}))

def main():
 parser=argparse.ArgumentParser(); parser.add_argument('action',choices=['check','init','baseline','recover-baseline','blueprint','task','submit-zip','recover-evaluation','recover-pending','retry-invalid','probe','advance','submit-version','mentor','event-prepare','event-ack','event-text','event-zip','event-evaluate','defence-prepare','defence-start','defence-answer','defence-submit','defence-evaluate','final']); parser.add_argument('--seconds',type=int,default=0); parser.add_argument('--payload'); args=parser.parse_args()
 verify_database(); state=load()
 from app.core.config import settings
 if not settings.GEMINI_API_KEY: raise RuntimeError('Gemini credential absent; mock provider is not permitted')
 if state.get('model') and state['model']!=settings.GEMINI_MODEL: raise RuntimeError('Model differs from checkpoint')
 state.setdefault('model',settings.GEMINI_MODEL); atomic(STATE,state)
 if args.action=='check': print(json.dumps({'isolated_database':'verified','scheduler':'not_started','requests':len(state['requests']),'phase':state['phase'],'ceiling':CAP})); return
 if args.action=='probe': provider_probe(state); return
 if args.action=='advance':
  check_budget(state); Clock(state).advance(args.seconds); print('Experimental clock advanced monotonically.'); return
 if args.action=='recover-pending':
  from sqlalchemy import create_engine,text
  current=state.get('current_task') or {}; pending=current.get('pending_submission') or {}; stop=state.get('stop') or {}
  if stop.get('status')!=503 or state.get('provider_probe',{}).get('status')!='available' or not state.get('inflight') or pending.get('status')!='failed': raise RuntimeError('A failed pending submission and a successful provider probe are required')
  probe=next((r for r in state['requests'] if r.get('request_id')==state['provider_probe']['request_id']),None)
  if not probe or probe.get('timestamp_utc','')<=stop.get('at',''): raise RuntimeError('Provider probe must postdate the latest stop')
  directory=OUT/'tasks'/f"{current['sequence']:02d}"; version=pending['version']; reference=directory/f'reference_v{version}.json'
  fmt=json.loads((OUT/current['specification_path']).read_text(encoding='utf8'))['task']['submission_format']; artifact=directory/f'submission_v{version}.zip' if fmt=='zip' else directory/f'submission_v{version}.txt'
  if hashlib.sha256(reference.read_bytes()).hexdigest()!=pending['reference_sha256'] or hashlib.sha256(artifact.read_bytes()).hexdigest()!=pending['artifact_sha256']: raise RuntimeError('Frozen reference or artifact changed')
  engine=create_engine(check_url(os.environ['DATABASE_URL']))
  with engine.connect() as c:
   row=c.execute(text('SELECT e.status,e.outcome,s.status,(SELECT count(*) FROM internship_evaluations z WHERE z.submission_id=x.id) FROM internship_evaluations e JOIN internship_submissions x ON x.id=e.submission_id JOIN internship_task_specs t ON t.id=x.task_id JOIN internship_slots s ON s.id=t.slot_id WHERE x.id=:id'),{'id':pending['submission_id']}).one()
  engine.dispose()
  if tuple(row)!=('failed',None,'awaiting_evaluation',1): raise RuntimeError('Canonical pending evaluation is not safely retryable')
  if len(state['requests'])>=CAP: raise RuntimeError('180-request pilot ceiling reached')
  prior=next(x for x in state['operations'] if x['id']==state['inflight']); prior['reconciliation']='Canonical failed evaluation verified; retry existing submission following provider probe.'
  state.setdefault('stop_history',[]).append(stop); state['stop']=None; state['inflight']=None; atomic(STATE,state)
  client=setup_client(state); clock=Clock(state); clock.advance(1); patches=install_clock(clock)
  try:
   def retry_pending():
    headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']+'/submissions'
    result=json_response(client.post(base+'/'+pending['submission_id']+'/evaluate',headers=headers,params={'retry':'true'}))
    serial=1
    while (directory/f'evaluation_v{version}_retry{serial}.json').exists(): serial+=1
    atomic(directory/f'evaluation_v{version}_retry{serial}.json',result)
    pending.update(status=result.get('status'),outcome=result.get('outcome'),failure_code=result.get('failure_code'))
    if result.get('status')!='completed': raise RuntimeError('Canonical evaluation retry failed: '+str(result.get('failure_code')))
    current.setdefault('submissions',[]).append(pending); current.pop('pending_submission',None)
    state['phase']='task_accepted' if result.get('outcome')=='APPROVED' else 'revision_required'; atomic(STATE,state)
    print(f"Task {current['sequence']}/20: {result.get('outcome')}; API attempts {len(state['requests'])}/{CAP}",flush=True)
   operate(state,'submission_provider_recovery',retry_pending)
  finally:
   for item in reversed(patches): item.stop()
   client.close()
  return
 if args.action=='retry-invalid':
  from sqlalchemy import create_engine,text
  current=state.get('current_task') or {}; pending=current.get('pending_submission') or {}; previous=next((x for x in state['operations'] if x['id']==state.get('inflight')),None)
  if state.get('stop') or not previous or pending.get('status')!='failed' or pending.get('failure_code')!='invalid_evaluation' or pending.get('invalid_retry_used'):
   raise RuntimeError('No safely retryable invalid evaluation is recorded')
  if len(state['requests'])>=CAP: raise RuntimeError('180-request pilot ceiling reached')
  directory=OUT/'tasks'/f"{current['sequence']:02d}"; version=pending['version']; artifact=directory/f'submission_v{version}.zip'; reference_path=directory/f'reference_v{version}.json'
  if hashlib.sha256(artifact.read_bytes()).hexdigest()!=pending['artifact_sha256'] or hashlib.sha256(reference_path.read_bytes()).hexdigest()!=pending['reference_sha256']:
   raise RuntimeError('Frozen artifact or reference changed')
  engine=create_engine(check_url(os.environ['DATABASE_URL']))
  with engine.connect() as connection:
   row=connection.execute(text('SELECT e.status,e.outcome,s.status,(SELECT count(*) FROM internship_evaluations z WHERE z.submission_id=x.id) FROM internship_evaluations e JOIN internship_submissions x ON x.id=e.submission_id JOIN internship_task_specs t ON t.id=x.task_id JOIN internship_slots s ON s.id=t.slot_id WHERE x.id=:id'),{'id':pending['submission_id']}).one()
  engine.dispose()
  if tuple(row)!=('failed',None,'awaiting_evaluation',1): raise RuntimeError('Canonical evaluation is not safely retryable')
  previous['reconciliation']='Failed canonical evaluation verified; retry existing submission once.'; state['inflight']=None; pending['invalid_retry_used']=True; atomic(STATE,state)
  client=setup_client(state); clock=Clock(state); clock.advance(1); patches=install_clock(clock)
  try:
   def retry():
    headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']+'/submissions'
    result=json_response(client.post(base+'/'+pending['submission_id']+'/evaluate',headers=headers,params={'retry':'true'}))
    path=directory/f'evaluation_v{version}_retry1.json'
    if path.exists(): raise RuntimeError('Refusing to overwrite a prior retry')
    atomic(path,result); pending.update(status=result.get('status'),outcome=result.get('outcome'),failure_code=result.get('failure_code'))
    if result.get('status')!='completed': raise RuntimeError('Evaluation retry failed: '+str(result.get('failure_code')))
    current.setdefault('submissions',[]).append(pending); current.pop('pending_submission',None)
    state['phase']='task_accepted' if result.get('outcome')=='APPROVED' else 'revision_required'; atomic(STATE,state)
   operate(state,'submission_invalid_evaluation_retry',retry)
  finally:
   for item in reversed(patches): item.stop()
   client.close()
  print(json.dumps({'phase':state['phase'],'requests':len(state['requests']),'remaining_request_budget':CAP-len(state['requests']),'stop':state['stop']})); return
 if args.action=='recover-evaluation':
  from sqlalchemy import create_engine,text
  stop=state.get('stop') or {}; current=state.get('current_task') or {}
  if stop.get('status')!=503 or not state.get('inflight') or current.get('evaluation_status')!='failed': raise RuntimeError('No eligible failed evaluation to reconcile')
  if state.get('provider_probe',{}).get('status')!='available' or state.get('recovery_after_probe_used'): raise RuntimeError('A successful availability probe and unused recovery are required')
  if len(state['requests'])>=CAP: raise RuntimeError('180-request pilot ceiling reached')
  elapsed=(datetime.now(timezone.utc)-datetime.fromisoformat(stop['at'])).total_seconds()
  if elapsed<60: raise RuntimeError('Wait at least 60 seconds after the provider stop before the single recovery attempt')
  engine=create_engine(check_url(os.environ['DATABASE_URL']))
  with engine.connect() as connection:
   row=connection.execute(text('SELECT e.status,e.outcome,s.status FROM internship_evaluations e JOIN internship_submissions x ON x.id=e.submission_id JOIN internship_task_specs t ON t.id=x.task_id JOIN internship_slots s ON s.id=t.slot_id WHERE x.id=:id'),{'id':current['submission_id']}).one()
  engine.dispose()
  if tuple(row)!=('failed',None,'awaiting_evaluation'): raise RuntimeError('Canonical evaluation state is not safely retryable')
  directory=OUT/'tasks'/f"{current['sequence']:02d}"; reference_path=directory/'reference_v1.json'; reference=json.loads(reference_path.read_text(encoding='utf8'))
  if hashlib.sha256(reference_path.read_bytes()).hexdigest()!=current['reference_sha256'] or hashlib.sha256((directory/'submission_v1.zip').read_bytes()).hexdigest()!=current['artifact_sha256']:
   raise RuntimeError('Frozen reference or artifact changed; refusing retry')
  previous=next(x for x in state['operations'] if x['id']==state['inflight']); previous['reconciliation']='Canonical evaluation failed without outcome; same submission eligible for retry.'
  state.setdefault('stop_history',[]).append(stop); state['stop']=None; state['inflight']=None; state['evaluation_recovery_attempts']=state.get('evaluation_recovery_attempts',0)+1; state['recovery_after_probe_used']=True; atomic(STATE,state)
  client=setup_client(state); clock=Clock(state); clock.advance(1); patches=install_clock(clock)
  try:
   def retry():
    headers=auth(client); base='/api/internships-v2/workspaces/'+state['workspace_id']+'/task/'+current['task_id']+'/submissions'
    result=json_response(client.post(base+'/'+current['submission_id']+'/evaluate',headers=headers,params={'retry':'true'}))
    retry_record=directory/f"evaluation_v1_retry{state['evaluation_recovery_attempts']}.json"
    if retry_record.exists(): raise RuntimeError('Refusing to overwrite a prior evaluation record')
    atomic(retry_record,result)
    current['evaluation_status']=result.get('status'); current['actual_outcome']=result.get('outcome'); current['failure_code']=result.get('failure_code')
    if result.get('status')!='completed': raise RuntimeError('Evaluation retry did not complete: '+str(result.get('failure_code')))
    state['phase']='task_accepted' if result.get('outcome')=='APPROVED' else 'revision_required'
    state['artifacts'].append({'task':current['sequence'],'submission':current['submission_id'],'reference_sha256':current['reference_sha256'],
                               'artifact_sha256':current['artifact_sha256'],'expected_outcome':reference['expected_outcome'],'actual_outcome':result.get('outcome')})
    atomic(STATE,state)
   operate(state,'submission_evaluation_recovery',retry)
  finally:
   for item in reversed(patches): item.stop()
   client.close()
  print(json.dumps({'phase':state['phase'],'requests':len(state['requests']),'remaining_request_budget':CAP-len(state['requests']),'stop':state['stop']})); return
 if args.action=='recover-baseline':
  from sqlalchemy import create_engine,text
  if state.get('stop') or not state.get('inflight') or state.get('baseline_prepare_status')!='ready': raise RuntimeError('No reconcilable baseline start failure')
  engine=create_engine(check_url(os.environ['DATABASE_URL']))
  with engine.connect() as connection:
   row=connection.execute(text('SELECT status, assessment_snapshot IS NOT NULL, started_at IS NULL FROM assessment_attempts WHERE id=:id'),{'id':state['baseline_id']}).one()
  engine.dispose()
  if tuple(row)!=('ready',True,True): raise RuntimeError('Canonical baseline is not safely resumable')
  prior=next(x for x in state['operations'] if x['id']==state['inflight']); prior['reconciliation']='Canonical baseline ready, snapshot present and not started; no Gemini replay.'
  state['inflight']=None; atomic(STATE,state)
  client=setup_client(state); clock=Clock(state); clock.advance(1); patches=install_clock(clock)
  try:
   def finish():
    headers=auth(client); path='/api/baseline-v2/'+state['baseline_id']
    started=json_response(client.post(path+'/start',headers=headers))
    result=json_response(client.post(path+'/submit',headers=headers)); state['baseline_submission']=result.get('status'); state['phase']='baseline_submitted'; atomic(STATE,state)
   operate(state,'baseline_recovery_and_submission',finish)
  finally:
   for item in reversed(patches): item.stop()
   client.close()
  print(json.dumps({'phase':state['phase'],'requests':len(state['requests']),'remaining_request_budget':CAP-len(state['requests'])})); return
 check_budget(state); client=setup_client(state); clock=Clock(state); clock.advance(1); patches=install_clock(clock)
 try:
  if args.action=='submit-version': submission_version(state,client)
  elif args.action in ('mentor','event-prepare','event-ack','event-text','event-zip','event-evaluate'): workplace_action(state,client,args.action,args.payload)
  elif args.action.startswith('defence-'): defence_action(state,client,args.action,args.payload)
  elif args.action=='final': final_action(state,client)
  else: {'init':init,'baseline':baseline,'blueprint':blueprint,'task':task,'submit-zip':submit_zip}[args.action](state,client)
 finally:
  for item in reversed(patches): item.stop()
  client.close()
 print(json.dumps({'phase':state['phase'],'requests':len(state['requests']),'remaining_request_budget':CAP-len(state['requests']),'stop':state['stop']}))
if __name__=='__main__': main()
