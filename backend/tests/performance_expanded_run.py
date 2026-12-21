"""Incremental production evaluator performance observations; synthetic frozen inputs."""
import asyncio, json, time, os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import httpx
from app.core.config import settings
from app.services.internship_evaluator import evaluate
from app.services.ai.ai_service import GeminiAuthenticationError
from phase8_benchmark import contract

ROOT=Path(__file__).resolve().parents[2]
CASES=ROOT/'docs/implementation/evaluation_revalidation/benchmark_blinded_40.json'
OUT=ROOT/'docs/implementation/performance_expanded/measurements.json'
ROLES=('frontend_developer','backend_developer','full_stack_developer','data_analyst','mobile_app_developer')
def now(): return datetime.now(timezone.utc).isoformat()
def persist(data):
 OUT.parent.mkdir(parents=True,exist_ok=True)
 tmp=OUT.with_suffix('.tmp'); tmp.write_text(json.dumps(data,indent=2),encoding='utf8'); os.replace(tmp,OUT)
async def main():
 cases=json.loads(CASES.read_text(encoding='utf8'))['cases']
 pools={role:[c for c in cases if c['role']==role] for role in ROLES}
 design=[pools[role][i%len(pools[role])] for i in range(20) for role in ROLES]
 data=json.loads(OUT.read_text(encoding='utf8')) if OUT.exists() else {'description':'expanded performance only; historical results excluded','model':settings.GEMINI_MODEL,'requests':[],'operations':[],'stop':None}
 if data['model']!=settings.GEMINI_MODEL or data.get('inflight') or data['stop']: raise RuntimeError('Check model or unresolved prior stop/inflight before resuming')
 original=httpx.AsyncClient.post; active=None; invocation=0; stop=False
 async def counted(client,url,*args,**kwargs):
  nonlocal invocation,stop
  if 'generativelanguage.googleapis.com' not in str(url): return await original(client,url,*args,**kwargs)
  if stop or invocation>=10 or len(data['requests'])>=400: raise GeminiAuthenticationError('benchmark request cap')
  delay=max(0,8-(time.time()-data.get('last_epoch',0)))
  if delay: await asyncio.sleep(delay)
  invocation+=1
  item={'operation_id':active['id'],'operation_type':'practical_evaluation','role':active['role'],'difficulty':active['difficulty'],'model':settings.GEMINI_MODEL,'timestamp_utc':now(),'retry_count':sum(x['operation_id']==active['id'] for x in data['requests']), 'workload_bytes':active['workload_bytes'],'validation_status':'pending'}
  data['requests'].append(item); data['inflight']=active['id']; data['last_epoch']=time.time(); persist(data); start=time.perf_counter()
  try:
   response=await original(client,url,*args,**kwargs); item['http_status']=response.status_code
   if response.is_success:
    usage=response.json().get('usageMetadata') or {}
    item['input_tokens']=usage.get('promptTokenCount'); item['output_tokens']=usage.get('candidatesTokenCount'); item['total_tokens']=usage.get('totalTokenCount')
   else:
    item['input_tokens']=item['output_tokens']=item['total_tokens']=None
    item['retry_after']=response.headers.get('Retry-After')
    if (response.status_code in (401,402,403,429) or (response.status_code==503 and len(data['requests'])>1 and data['requests'][-2].get('http_status')==503)): stop=True; data['stop']={'status':response.status_code,'retry_after':item['retry_after'],'timestamp_utc':now()}
   return response
  except Exception as exc:
   item['transport_error']=type(exc).__name__; stop=True; data['stop']={'status':'transport_error','reason':type(exc).__name__}; raise
  finally:
   item['request_latency_ms']=round((time.perf_counter()-start)*1000,1); persist(data)
 with patch.object(httpx.AsyncClient,'post',counted):
  for n,case in enumerate(design):
   key=f'practical-{n+1:03d}'
   if any(x['id']==key for x in data['operations']): continue
   if stop or invocation>=10: break
   spec=case['specification']; raw=(case['case_id'],case['role'],case['difficulty'],case['format'],spec['title'],spec['criteria'][0]['description'],spec['criteria'][1]['description'],case['evidence'],(),None,'UNRELATED')
   task,context,_=contract(raw)
   task=task.model_copy(update={'workplace_context':spec['context'],'deliverable':spec['deliverable'],'constraints':spec['constraints']}); context['task']=task.model_dump(mode='json'); context['project_context']=spec['context']
   if case.get('previous_evidence') is not None:
    prior=case['previous_evidence']; context['previous']={'changed_files_before':prior,'added_or_modified_paths':sorted(p for p,v in case['evidence'].items() if prior.get(p)!=v),'feedback':[]}
   active={'id':key,'role':case['role'],'difficulty':case['difficulty'],'case_id':case['case_id'],'workload_bytes':len(json.dumps(context,ensure_ascii=False).encode('utf8')),'started_utc':now()}; start=time.perf_counter(); first=len(data['requests'])
   try:
    _, outcome, _ = await evaluate(task,context); active.update(status='completed',outcome=outcome)
   except Exception as exc: active.update(status='failed',failure=getattr(exc,'code',type(exc).__name__))
   active['end_to_end_ms']=round((time.perf_counter()-start)*1000,1); active['request_count']=len(data['requests'])-first
   for item in data['requests'][first:]: item['validation_status']='passed' if active['status']=='completed' and item is data['requests'][-1] else 'not_individually_confirmed'; item['end_to_end_ms']=active['end_to_end_ms']
   data['operations'].append(active); data['inflight']=None; persist(data)
 print(json.dumps({'requests_this_run':invocation,'completed_total':sum(x['status']=='completed' for x in data['operations']),'operations_total':len(data['operations']),'stop':data['stop']}))
asyncio.run(main())
