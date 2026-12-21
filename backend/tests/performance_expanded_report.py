"""Summarize only recorded expanded-benchmark observations (no API access)."""
import csv,json,statistics
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'docs/implementation/performance_expanded'
d=json.loads((OUT/'measurements.json').read_text(encoding='utf8'))
ops=('practical_evaluation','adaptive_task_generation','final_synthesis')
labels=('Practical evaluation','Adaptive task generation','Final synthesis')
rows=d['requests']; executions=d['operations']
for r in rows:
 if r.get('validation_status')=='pending': r['validation_status']='pending_or_interrupted'
with (OUT/'requests.csv').open('w',newline='',encoding='utf8') as stream:
 fields=sorted({key for row in rows for key in row}); writer=csv.DictWriter(stream,fieldnames=fields); writer.writeheader(); writer.writerows(rows)
summary={}
for op in ops:
 req=[x for x in rows if x['operation_type']==op]; successful=[x for x in req if x.get('http_status')==200 and x.get('request_latency_ms') is not None]; vals=[x['request_latency_ms']/1000 for x in successful]
 work=[x for x in executions if x.get('operation_type','practical_evaluation')==op]
 def metric(values): return round(statistics.mean(values),2) if values else None
 def token(k): return metric([x[k] for x in successful if type(x.get(k)) in (int,float)])
 summary[op]={'attempts':len(req),'http_200':len(successful),'http_success_rate':len(successful)/len(req) if req else None,'operations':len(work),'completed_operations':sum(x['status']=='completed' for x in work),'completion_rate':sum(x['status']=='completed' for x in work)/len(work) if work else None,'successful_request_latency_s':{'n':len(vals),'min':min(vals) if vals else None,'q1':float(np.percentile(vals,25,method='linear')) if vals else None,'median':statistics.median(vals) if vals else None,'mean':statistics.mean(vals) if vals else None,'q3':float(np.percentile(vals,75,method='linear')) if vals else None,'p95':float(np.percentile(vals,95,method='linear')) if vals else None,'max':max(vals) if vals else None,'sample_sd':statistics.stdev(vals) if len(vals)>1 else None},'mean_input_tokens':token('input_tokens'),'mean_output_tokens':token('output_tokens'),'mean_total_tokens':token('total_tokens'),'input_token_n':sum(type(x.get('input_tokens')) in (int,float) for x in successful),'output_token_n':sum(type(x.get('output_tokens')) in (int,float) for x in successful),'total_token_n':sum(type(x.get('total_tokens')) in (int,float) for x in successful),'failed_request_latencies_s':[round(x['request_latency_ms']/1000,3) for x in req if x.get('http_status')!=200 and x.get('request_latency_ms') is not None],'retry_request_latencies_s':[round(x['request_latency_ms']/1000,3) for x in req if (x.get('retry_count') or 0)>0 and x.get('request_latency_ms') is not None]}
for op in ops:
 work=[x['end_to_end_ms']/1000 for x in executions if x.get('operation_type','practical_evaluation')==op and x.get('status')=='completed' and x.get('end_to_end_ms') is not None]
 summary[op]['completed_operation_latency_s']={'n':len(work),'mean':statistics.mean(work) if work else None,'median':statistics.median(work) if work else None,'p95':float(np.percentile(work,95,method='linear')) if work else None,'max':max(work) if work else None,'sample_sd':statistics.stdev(work) if len(work)>1 else None}

for op in ops:
 measured=[x for x in rows if x['operation_type']==op]
 failed=[x for x in executions if x.get('operation_type','practical_evaluation')==op and x.get('status')=='failed']
 summary[op]['operation_failure_codes']={str(code):sum(x.get('failure')==code for x in failed) for code in sorted({x.get('failure') or 'unknown' for x in failed})}
 summary[op]['http_status_counts']={str(status):sum(x.get('http_status')==status for x in measured) for status in sorted({x['http_status'] for x in measured if x.get('http_status') is not None})}
 summary[op]['transport_error_count']=sum(bool(x.get('transport_error')) for x in measured)
 summary[op]['reported_input_tokens_sum']=sum(x['input_tokens'] for x in measured if type(x.get('input_tokens')) in (int,float))
 summary[op]['reported_output_tokens_sum']=sum(x['output_tokens'] for x in measured if type(x.get('output_tokens')) in (int,float))
 summary[op]['role_counts']={role:sum(x.get('role')==role for x in measured) for role in sorted({x.get('role') for x in measured if x.get('role')})}
 summary[op]['difficulty_counts']={level:sum(x.get('difficulty')==level for x in measured) for level in sorted({x.get('difficulty') for x in measured if x.get('difficulty')})}
 summary[op]['request_stage_counts']={stage:sum(x.get('request_stage','unavailable')==stage for x in measured) for stage in sorted({x.get('request_stage','unavailable') for x in measured})}
 summary[op]['successful_request_stage_counts']={stage:sum(x.get('request_stage','unavailable')==stage and x.get('http_status')==200 for x in measured) for stage in sorted({x.get('request_stage','unavailable') for x in measured})}
 sizes=[x['workload_bytes'] for x in measured if type(x.get('workload_bytes')) is int]
 summary[op]['workload_context_bytes']={'min':min(sizes) if sizes else None,'max':max(sizes) if sizes else None}

(OUT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
fig,ax=plt.subplots(figsize=(8,4.8)); groups=[[x['request_latency_ms']/1000 for x in rows if x['operation_type']==op and x.get('http_status')==200 and x.get('request_latency_ms') is not None] for op in ops]
for i,v in enumerate(groups,1):
 if v: ax.boxplot([v],positions=[i],widths=.48,patch_artist=True,boxprops={'facecolor':'#b8d4ec'},medianprops={'color':'#163b60','linewidth':1.8},showmeans=True,meanprops={'marker':'D','markerfacecolor':'white','markeredgecolor':'#163b60','markersize':4})
 else: ax.text(i,.5,'No data',transform=ax.get_xaxis_transform(),ha='center',color='#555555')
ax.set_xticks([1,2,3], [f'{label}\n(n={len(group)})' for label,group in zip(labels,groups)]); ax.set_ylabel('HTTP 200 request latency (seconds)'); ax.grid(axis='y',alpha=.25); fig.tight_layout(); fig.savefig(OUT/'figure_6_6_latency.png',dpi=300); fig.savefig(OUT/'figure_6_6_latency.svg'); plt.close(fig)
fig,ax=plt.subplots(figsize=(8,4.8)); width=.33
for offset,key,color,tag in ((-width/2,'input_tokens','#377eb8','Input'),(width/2,'output_tokens','#e58d36','Output')):
 for i,op in enumerate(ops):
  vals=[x[key] for x in rows if x['operation_type']==op and x.get('http_status')==200 and type(x.get(key)) in (int,float)]
  if vals:
   avg=statistics.mean(vals); sd=statistics.stdev(vals) if len(vals)>1 else 0
   ax.bar(i+offset,avg,width,color=color,yerr=sd if len(vals)>1 else None,capsize=3,label=tag if i==0 else None); ax.annotate(f'n={len(vals)}',(i+offset,avg+sd),xytext=(0,4),textcoords='offset points',ha='center',fontsize=8)
ax.set_xticks(range(3),labels); ax.set_ylabel('Mean tokens per HTTP 200 request'); ax.grid(axis='y',alpha=.25); ax.legend(); fig.tight_layout(); fig.savefig(OUT/'figure_6_7_tokens.png',dpi=300); fig.savefig(OUT/'figure_6_7_tokens.svg'); plt.close(fig)
def fmt(x): return '—' if x is None else f'{x:.2f}'
lines=['# Expanded AI performance: measured observations','','Preliminary. Historical observations are excluded. HTTP 200 request latency includes first attempts and retries; it does not imply that structured validation passed. Operation completion requires the production validation pipeline to complete. Sample standard deviation uses n−1; Q1, Q3 and p95 use linear interpolation (NumPy percentile method=linear). Box whiskers extend to the most extreme observation within 1.5×IQR; diamonds are means. Adaptive-task request counts include generation and its independent verification; stage counts are reported separately when captured. Token bars show mean ± sample SD; token counts are provider-reported and total can include additional token categories. Missing counts are excluded, never zero-filled.','','## Request latency (seconds)','', '| Operation | HTTP 200 n | Min | Q1 | Median | Mean | Q3 | p95 | Max | SD |','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for op,label in zip(ops,labels):
 m=summary[op]['successful_request_latency_s']; lines.append('| '+label+' | '+str(m['n'])+' | '+' | '.join(fmt(m[k]) for k in ('min','q1','median','mean','q3','p95','max','sample_sd'))+' |')
lines+=['','## Tokens and reliability','','| Operation | Mean input (n) | Mean output (n) | Mean total (n) | HTTP 200 / attempts | Completed / operations |','|---|---:|---:|---:|---:|---:|']
for op,label in zip(ops,labels):
 m=summary[op]; lines.append(f"| {label} | {fmt(m['mean_input_tokens'])} ({m['input_token_n']}) | {fmt(m['mean_output_tokens'])} ({m['output_token_n']}) | {fmt(m['mean_total_tokens'])} ({m['total_token_n']}) | {m['http_200']}/{m['attempts']} | {m['completed_operations']}/{m['operations']} |")
lines+=['','## API status and fixture coverage','']
for op,label in zip(ops,labels):
 m=summary[op]; lines.append(f"- {label}: HTTP statuses {m['http_status_counts']}; operation failure codes {m['operation_failure_codes']}; roles {m['role_counts']}; difficulties {m['difficulty_counts']}; context bytes {m['workload_context_bytes']}.")
lines+=['', 'Adaptive request stage counts (HTTP 200): ' + json.dumps(summary['adaptive_task_generation']['successful_request_stage_counts'], sort_keys=True) + '. Early stage metadata is unavailable and is not guessed.', '', '## Completed end-to-end operation latency (seconds)','','The measured end-to-end time includes the benchmark’s minimum spacing before and between requests, including waits caused by a preceding operation. It therefore includes artificial pacing as well as provider and validation time.','','| Operation | Completed n | Mean | Median | p95 | Max | SD |','|---|---:|---:|---:|---:|---:|---:|']
for op,label in zip(ops,labels):
 m=summary[op]['completed_operation_latency_s']; lines.append('| '+label+' | '+str(m['n'])+' | '+' | '.join(fmt(m[k]) for k in ('mean','median','p95','max','sample_sd'))+' |')
lines+=['','Failed-request and retry latencies, uncompleted operations, individual timestamps, workload sizes and token availability are retained in `summary.json` and `requests.csv`. End-to-end operation durations are retained in `measurements.json`. Synthetic fixtures are not a random production sample. Some task-generation request stages and retry counts are unavailable in the earliest observations. Synthesis role coverage is listed in `summary.json`. Frontend synthesis reuses retained evidence; any other-role synthesis snapshots are explicitly synthetic reconstructions, not canonical internship records. Validation is only attributed to a request when the associated operation completed and it was the final request.','', 'Commands (from backend, PowerShell):', '', '```powershell', "$env:PYTHONPATH=(Get-Location).Path", '& .\\venv\\Scripts\\python.exe tests/performance_expanded_run.py', '& .\\venv\\Scripts\\python.exe tests/performance_expanded_other.py', '& .\\venv\\Scripts\\python.exe tests/performance_expanded_tasks.py', '& .\\venv\\Scripts\\python.exe tests/performance_expanded_synthesis_roles.py', '& .\\venv\\Scripts\\python.exe tests/performance_expanded_synthesis_more.py', 'python tests/performance_expanded_report.py', '```','', 'Rerunning the live runner commands can incur additional API requests; existing recorded operations are skipped. Each runner invocation is capped at 10 HTTP requests, spaces calls by at least eight seconds and stops on 401/402/403/429 or consecutive 503 responses. A recorded stop or ambiguous in-flight request requires investigation before resuming. The per-batch request cap can interrupt an operation and surface the production wrapper’s generic provider-authentication failure code; check HTTP status before interpreting it as an actual 401/403. The user-supplied 500/day quota is a planning assumption; concurrent application use and provider retries share the project budget.']
(OUT/'PERFORMANCE_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
print(json.dumps({key:{'http_200':value['http_200'],'attempts':value['attempts'],'completed_operations':value['completed_operations']} for key,value in summary.items()},indent=2))
