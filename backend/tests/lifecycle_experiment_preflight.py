"""Read-only preflight for the proposed lifecycle experiment; makes no DB/network calls."""
import argparse, hashlib, importlib, json, os, subprocess
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.engine import make_url
from app.core.config import settings
from app.services.internship_framework import FRAMEWORKS
from app.services.technical_skill_catalogue import SKILL_CATALOGUE_VERSION
from app.services import baseline_generation, internship_blueprint, internship_task_generation, internship_evaluator

ROOT=Path(__file__).resolve().parents[2]
FILES=('baseline_generation.py','internship_blueprint.py','internship_task_generation.py','internship_evaluator.py',
       'internship_workplace_events.py','internship_workplace_chat.py','internship_defence_ai.py','internship_final_ai.py')

def preflight():
 url=make_url(settings.DATABASE_URL)
 def git(*args): return subprocess.run(['git',*args],cwd=ROOT,text=True,capture_output=True,check=True).stdout.strip()
 return {'captured_utc':datetime.now(timezone.utc).isoformat(), 'commit':git('rev-parse','HEAD'),
  'branch':git('branch','--show-current'), 'working_tree_dirty':bool(git('status','--porcelain')),
  'model':settings.GEMINI_MODEL,'credential_present':bool(settings.GEMINI_API_KEY),
  'credential_environment_override_present':'GEMINI_API_KEY' in os.environ,
  'database_environment_override_present':'DATABASE_URL' in os.environ,
  'configured_database_backend':url.get_backend_name(), 'database_connected':False,
  'experimental_database_isolation':'not_established', 'network_requests':0,
  'roles':{role:{'sprints':len(framework.sprints),'slots':len(framework.slots),
                 'slots_per_sprint':[len(s.slots) for s in framework.sprints]} for role,framework in FRAMEWORKS.items()},
  'declared_versions':{'skill_catalogue':SKILL_CATALOGUE_VERSION,'baseline_generation':baseline_generation.GENERATION_VERSION,
   'baseline_verification':baseline_generation.VERIFICATION_VERSION,'blueprint':internship_blueprint.BLUEPRINT_VERSION,
   'blueprint_verification':internship_blueprint.VERIFICATION_VERSION,'task':internship_task_generation.TASK_VERSION,
   'evaluation_schema':internship_evaluator.SCHEMA_VERSION,'evaluation_rubric':internship_evaluator.RUBRIC_VERSION},
  'service_file_sha256':{f:hashlib.sha256((ROOT/'backend/app/services'/f).read_bytes()).hexdigest() for f in FILES},
  'prompt_sha256':{f'{f[:-3]}.{name}':hashlib.sha256(value.encode('utf8')).hexdigest() for f in FILES
      for module in [importlib.import_module('app.services.'+f[:-3])] for name,value in vars(module).items()
      if isinstance(value,str) and (name.endswith('PROMPT') or name in ('_GENERATOR','_VERIFIER','_SYSTEM','_PROPOSE'))},
  'limitations':['No experimental database is established by this preflight.',
                 'The complete live lifecycle runner and independent human reference process are not yet established.']}

if __name__=='__main__':
 parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
 if args.output.exists(): raise SystemExit('Refusing to overwrite a preflight manifest')
 value=preflight(); args.output.parent.mkdir(parents=True,exist_ok=True)
 with args.output.open('x',encoding='utf8') as stream: json.dump(value,stream,indent=2); stream.write('\n')
 print('Saved sanitized read-only preflight; no database connections or Gemini requests.')
