"""Production adaptive task and final synthesis measurements using synthetic/retained fixtures."""
import asyncio, json, os, time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import httpx
from app.core.config import settings
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_task_generation import generate_verified_task
from app.services.internship_framework import FRAMEWORKS
from app.schemas.internship_task import HOURS
from app.services.internship_defence import _request
from app.services.internship_final_ai import PROMPT, Synthesis, synthesis_contract, validate_synthesis

ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'docs/implementation/performance_expanded/measurements.json'
ROLES=('frontend_developer','backend_developer','full_stack_developer','data_analyst','mobile_app_developer')
def now(): return datetime.now(timezone.utc).isoformat()
def save(d):
 t=OUT.with_suffix('.tmp'); t.write_text(json.dumps(d,indent=2),encoding='utf8'); os.replace(t,OUT)
def context_for(role,index):
 slot=asdict(FRAMEWORKS[role].slots[1+5*(index%4)])
 difficulty=('BEGINNER','INTERMEDIATE','ADVANCED')[index%3]; fmt='zip'; technology={'frontend_developer':'javascript','backend_developer':'python','full_stack_developer':'javascript','data_analyst':'python','mobile_app_developer':'kotlin'}[role]
 return {'blueprint':{'title':'Local reservations','scenario':'A simulated local reservations project with synthetic data.','objectives':['Track availability'],'scope_boundaries':['No external deployment']},'role_id':role,'sprint':{'sprint_number':slot['sprint_number'],'description':'Build the next independently reviewable feature.'},'slot':slot,
 'plan':{'skill_ids':list(slot['role_skill_ids']),'competency_ids':list(slot['competencies'])},'difficulty':difficulty,'allowed_difficulties':[difficulty],
 'adaptation_evidence':{'previous_difficulty':difficulty,'initial_correctness':55,'accepted_correctness':75,'strengths':['Documented intended behaviour'],'defects':[],'initial_defects':['Insufficient boundary evidence'],'criterion_statuses':{'c1':'passed'},'accepted_outcome':'APPROVED','meaningful_revision':True,'evaluation_id':'synthetic-evaluation'},
 'workplace_event':None,'sprint_guidance':None,'workplace_event_schema':None,'hours_by_format':{fmt:HOURS[fmt][difficulty]},'hours_by_allowed_difficulty':{difficulty:{fmt:HOURS[fmt][difficulty]}},'submission_formats':[fmt],
 'locked_stack':[{'technology_id':technology,'purposes':[]}],'technology_ids':[technology],'dependencies':{},'dependency_version_ids':[],'accepted_objectives':[],'authorized_correction':None,
 'skills':[{'id':x,'name':x,'description':'Apply the role skill to the local task.'} for x in slot['role_skill_ids']]}
def snapshot_for(count,role):
 evidence=json.loads((ROOT/'backend/tests/phase82_synthesis_observations.json').read_text(encoding='utf8'))['requests'][0]['evidence']
 idx=evidence['evidence_index']; selected={k:v for k,v in idx.items() if v['sprint']<=count}
 sources={}; tasks=[]; reviews=[]
 for ref,v in selected.items():
  scope='technical' if ref.startswith(('technical:','defence:')) else ref.split(':')[0]
  row={'scope':scope,'sprint':v['sprint'],'summary':evidence['source_summaries'].get(ref,''),'competencies':[v.get('behaviour') or 'TC01']}
  if scope=='learning': row.update(evidence['learning_states'].get(ref,{'dimension':'technical','state':'identified'}))
  sources[ref]=row
 for ref,ctx in evidence['task_context'].items():
  if ref not in sources: continue
  findings=[{'criterion_id':c['criterion'],'status':'passed','explanation':c['finding'],'evidence':[{'path':c['path'],'excerpt':c['excerpt']}]} for c in ctx['accepted_criteria']]
  tasks.append({'ref':ref,'specification':{'difficulty':ctx['difficulty']},'accepted_submission_id':'accepted','revisions':[{'submission_id':'accepted','finding':{'findings':findings,'feedback':ctx['first_feedback']}}]})
 for sprint in range(1,count+1):
  defence=[{'ref':ref,'answer':answer,'evaluation':{'status':'demonstrated'}} for ref,answer in evidence['defence_samples'].items() if ref in sources and idx[ref]['sprint']==sprint]
  reviews.append({'sprint':sprint,'defence':defence,'assessment':{'satisfaction':{'category':'Neutral','timing_available':False}},'workplace':{'observations':[]}})
 # Substitute actual synthetic role-specific artifacts and keep all claims fixture-only.
 pool=[case for case in json.loads((ROOT/'docs/implementation/evaluation_revalidation/benchmark_blinded_40.json').read_text(encoding='utf8'))['cases'] if case['role']==role]
 for number,row in enumerate(tasks):
  case=pool[number % len(pool)]; path,excerpt=next(iter(case['evidence'].items()))
  row['specification']['difficulty']=case['difficulty']
  row['revisions'][-1]['finding']={'feedback':[],'findings':[{'criterion_id':'synthetic-evidence','status':'passed','explanation':'The synthetic artifact contains the quoted excerpt.','evidence':[{'path':path,'excerpt':excerpt}]}]}
  sources[row['ref']]['summary']='Synthetic '+role+' artifact: '+excerpt[:250]
 for review in reviews:
  for defence in review['defence']:
   defence['answer']='No independently demonstrated answer is supplied in this synthetic role fixture.'
   defence['evaluation']['status']='insufficient'
   sources[defence['ref']]['summary']='Synthetic fixture: defence evidence unavailable.'
 return {'role':role,'sources':sources,'tasks':tasks,'reviews':reviews}
async def main():
 data=json.loads(OUT.read_text(encoding='utf8'))
 if data['model']!=settings.GEMINI_MODEL or data.get('inflight') or data['stop']: raise RuntimeError('Check prior stop or unresolved request before resuming')
 # Four non-frontend synthetic role fixtures, each with one to four sprints.
 design=[('final_synthesis',role,i) for i in range(4) for role in ROLES if role!='frontend_developer']
 original=httpx.AsyncClient.post; active=None; invocation=0; stopped=False
 async def counted(client,url,*args,**kwargs):
  nonlocal invocation,stopped
  if 'generativelanguage.googleapis.com' not in str(url): return await original(client,url,*args,**kwargs)
  if stopped or invocation>=10 or len(data['requests'])>=400: raise GeminiAuthenticationError('benchmark request cap')
  delay=max(0,8-(time.time()-data.get('last_epoch',0)))
  if delay: await asyncio.sleep(delay)
  invocation+=1; body=kwargs.get('json') or {}; instruction=str(body.get('systemInstruction') or body.get('contents') or '').lower(); stage=('verification' if 'independently assess the generated task' in instruction else 'generation') if active['operation_type']=='adaptive_task_generation' else 'synthesis'; entry={'request_stage':stage,'operation_id':active['id'],'operation_type':active['operation_type'],'role':active['role'],'difficulty':active['difficulty'],'model':settings.GEMINI_MODEL,'timestamp_utc':now(),'retry_count':sum(x['operation_id']==active['id'] and x.get('request_stage')==stage for x in data['requests']),'request_sequence':1+sum(x['operation_id']==active['id'] for x in data['requests']),'workload_bytes':active['workload_bytes'],'validation_status':'pending'}
  data['requests'].append(entry); data['inflight']=active['id']; data['last_epoch']=time.time(); save(data); start=time.perf_counter()
  try:
   response=await original(client,url,*args,**kwargs); entry['http_status']=response.status_code
   if response.is_success:
    u=response.json().get('usageMetadata') or {}; entry['input_tokens']=u.get('promptTokenCount'); entry['output_tokens']=u.get('candidatesTokenCount'); entry['total_tokens']=u.get('totalTokenCount')
   else:
    entry['input_tokens']=entry['output_tokens']=entry['total_tokens']=None; entry['retry_after']=response.headers.get('Retry-After')
    if (response.status_code in (401,402,403,429) or (response.status_code==503 and len(data['requests'])>1 and data['requests'][-2].get('http_status')==503)): stopped=True; data['stop']={'status':response.status_code,'retry_after':entry['retry_after'],'timestamp_utc':now()}
   return response
  except Exception as exc:
   entry['transport_error']=type(exc).__name__; stopped=True; data['stop']={'status':'transport_error','reason':type(exc).__name__}; raise
  finally: entry['request_latency_ms']=round((time.perf_counter()-start)*1000,1); save(data)
 with patch.object(httpx.AsyncClient,'post',counted):
  for operation,role,index in design:
   key=f'{operation}-{role}-{index+1:03d}'
   if any(row['id']==key for row in data['operations']): continue
   if stopped or invocation>=10: break
   if operation=='adaptive_task_generation':
    context=context_for(role,index); workload=context; difficulty=context['difficulty']
   else:
    snapshot=snapshot_for(index%4+1,role); schema,context,eligible=synthesis_contract(snapshot); workload=context; difficulty=None
   active={'id':key,'operation_type':operation,'role':role,'difficulty':difficulty,'workload_bytes':len(json.dumps(workload,ensure_ascii=False).encode('utf8')),'started_utc':now()}; start=time.perf_counter(); first=len(data['requests'])
   try:
    if operation=='adaptive_task_generation':
     value=await generate_verified_task(context); active['cycles']=len(value.attempts); active['status']='completed'
    else:
     value,_,failure=await _request(Synthesis,context,PROMPT,lambda result:validate_synthesis(result,snapshot,eligible),response_schema=schema)
     active['status']='completed' if value else 'failed'; active['failure']=failure
   except Exception as exc: active.update(status='failed',failure=getattr(exc,'code',type(exc).__name__))
   active['end_to_end_ms']=round((time.perf_counter()-start)*1000,1); active['request_count']=len(data['requests'])-first
   for entry in data['requests'][first:]: entry['validation_status']='passed' if active['status']=='completed' and entry is data['requests'][-1] else 'not_individually_confirmed'; entry['end_to_end_ms']=active['end_to_end_ms']
   data['operations'].append(active); data['inflight']=None; save(data)
 print(json.dumps({'requests_this_run':invocation,'stop':data['stop'],'adaptive_completed':sum(x['status']=='completed' and x.get('operation_type')=='adaptive_task_generation' for x in data['operations']),'synthesis_completed':sum(x['status']=='completed' and x.get('operation_type')=='final_synthesis' for x in data['operations'])}))
asyncio.run(main())
