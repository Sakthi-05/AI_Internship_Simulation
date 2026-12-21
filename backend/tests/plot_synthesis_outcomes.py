"""Plot expanded final-synthesis operation outcomes; reads local measurements only."""
from collections import Counter
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/implementation/performance_expanded'
data=json.loads((OUT/'measurements.json').read_text(encoding='utf8'))
operations=[o for o in data['operations'] if o.get('operation_type')=='final_synthesis']
requests=data['requests']
if data.get('inflight'):
 raise ValueError('Resolve the in-flight request before producing a final distribution')
if not operations or len({o['id'] for o in operations})!=len(operations):
 raise ValueError('Missing or duplicate synthesis operation identifiers')
grounding={'unsupported_concern_progression','unsupported_cross_sprint_claim','insufficient_strengths_support',
           'workplace_behaviour_from_acknowledgement','incompatible_observable_independence_evidence_basis'}
CATEGORIES=[('Validated completion','#729f91'),('Grounding rejection','#d9ad61'),('Other structured validation rejection','#dc8750'),
            ('Blocked before AI invocation','#bfc4c7'),('Confirmed provider or network failure','#c96d67'),
            ('Incomplete or interrupted','#929ca2'),('Failure cause indeterminate','#a9adb4')]
counts=Counter()
for op in operations:
 associated=[r for r in requests if r.get('operation_id')==op['id']]
 if len(associated)!=op.get('request_count'):
  raise ValueError('Request count does not match operation record: '+op['id'])
 status=op.get('status'); failure=op.get('failure')
 if status=='completed': category='Validated completion'
 elif status in ('pending','running','incomplete','interrupted'): category='Incomplete or interrupted'
 elif status=='failed' and failure in grounding: category='Grounding rejection'
 elif status=='failed' and failure=='invalid_provider_response': category='Other structured validation rejection'
 elif status=='blocked' and not associated: category='Blocked before AI invocation'
 elif status=='failed' and failure in ('provider_timeout','provider_unavailable'):
  category='Confirmed provider or network failure'
 elif status=='failed' and failure=='provider_authentication_failed':
  # The benchmark injects the same exception at its batch cap. A prior 503 followed by
  # HTTP 200 does not establish that the operation finally failed due to the provider.
  category='Failure cause indeterminate'
 else: raise ValueError(f'Unclassified operation outcome: {status}, {failure}')
 counts[category]+=1
n=len(operations)
assert sum(counts.values())==n
assert abs(sum(100*counts[name]/n for name,_ in CATEGORIES)-100)<1e-9
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'svg.fonttype':'none'})
fig,ax=plt.subplots(figsize=(10,5.4),facecolor='white')
fig.subplots_adjust(left=.03,right=.97,top=.94,bottom=.08)
ax.set_position([.025,.09,.49,.82]); ax.set_aspect('equal')
shown=[(name,color,counts[name]) for name,color in CATEGORIES if counts[name]]
ax.pie([count for _,_,count in shown], colors=[color for _,color,_ in shown], startangle=90,
       counterclock=False, wedgeprops={'width':.37,'edgecolor':'white','linewidth':2},
       autopct=lambda p:f'{p:.1f}%' if p>=6 else '',pctdistance=.81,
       textprops={'fontsize':12,'color':'#202b34','weight':'medium'})
ax.text(0,.12,str(n),ha='center',va='center',fontsize=33,fontweight='bold',color='#253544')
ax.text(0,-.18,'attempted\noperations',ha='center',va='center',fontsize=11,color='#4d5c68',linespacing=1.35)
legend=[Patch(facecolor=color,edgecolor='none',label=f'{name}: {counts[name]} ({100*counts[name]/n:.1f}%)') for name,color in CATEGORIES]
fig.legend(handles=legend,loc='center left',bbox_to_anchor=(.52,.5),frameon=False,fontsize=10.5,
           handlelength=1.15,handleheight=1.1,labelspacing=1.2,borderaxespad=0)
fig.savefig(OUT/'figure_final_synthesis_outcomes.png',dpi=300,facecolor='white')
fig.savefig(OUT/'figure_final_synthesis_outcomes.svg',facecolor='white')
plt.close(fig)
summary={'total_operations':n,'categories':[{'category':name,'count':counts[name],'percentage':100*counts[name]/n} for name,_ in CATEGORIES],
         'unresolved_failure_codes':{'provider_authentication_failed':counts['Failure cause indeterminate']},
         'method':'One final-synthesis operation per recorded operation id; retries and corrections remain within that operation.'}
(OUT/'synthesis_outcomes.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
lines=['# Final synthesis workflow outcomes','','| Outcome | Operations | Percentage |','|---|---:|---:|']
for name,_ in CATEGORIES: lines.append(f'| {name} | {counts[name]} | {100*counts[name]/n:.2f}% |')
lines += [f'| **Total** | **{n}** | **{sum(100*counts[name]/n for name,_ in CATEGORIES):.2f}%** |',
'', '**Figure caption:** Distribution of Final Synthesis Workflow Outcomes Across the Expanded Experimental Benchmark.',
'', '**Note:** An HTTP 200 response is not necessarily a validated workflow completion. Counts use operation IDs and keep correction requests and retries within their operation. The zero rows mean no *confirmed* cases were identifiable in those categories; they do not establish that none occurred. Five failed operations carry the generic `provider_authentication_failed` code, but the benchmark can emit that code when its request cap interrupts an operation. Their terminal cause cannot be established from the recorded data, so they are classified separately as indeterminate. Synthetic fixtures were used, with uneven role coverage; the historical seven-workflow experiment is excluded.',
'', '## Academic interpretation',
'', f'Among the {n} recorded final-synthesis operations, {counts["Validated completion"]} ({100*counts["Validated completion"]/n:.2f}%) completed the full structured validation process. Grounding checks rejected {counts["Grounding rejection"]} operations ({100*counts["Grounding rejection"]/n:.2f}%), while {counts["Other structured validation rejection"]} ({100*counts["Other structured validation rejection"]/n:.2f}%) ended with an invalid structured provider response. A further {counts["Failure cause indeterminate"]} operations ({100*counts["Failure cause indeterminate"]/n:.2f}%) had an ambiguous terminal failure code that may reflect the benchmark request boundary; the available records do not support a more specific attribution. These figures are operation-level outcomes, not counts of HTTP responses, and corrections and retries are included within their corresponding operations. The findings indicate that receiving an HTTP success did not guarantee a validated synthesis. However, the workload used synthetic and reconstructed fixtures, with a strong frontend imbalance, so the distribution should not be generalized to all internship contexts or interpreted as a measure of assessment accuracy.',
'', 'Reproduce from `backend`: `python tests/plot_synthesis_outcomes.py`. The script reads the preserved expanded measurement JSON and makes no network requests.']
(OUT/'SYNTHESIS_OUTCOMES.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
print(json.dumps(summary,indent=2))
