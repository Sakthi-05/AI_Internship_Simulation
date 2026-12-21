"""Focused, offline safety checks for the lifecycle pilot harness."""
import json
from datetime import datetime,timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine,Integer
from sqlalchemy.orm import DeclarativeBase,Mapped,mapped_column,Session
from app.models.base import TimestampMixin
from app.services import internship_telemetry
import lifecycle_pilot as pilot


def test_clock_strictly_increases_and_rejects_nonpositive_advance(monkeypatch):
 state={'clock':'2099-01-01T00:00:00+00:00'}; monkeypatch.setattr(pilot,'atomic',lambda *_:None)
 clock=pilot.Clock(state); points=[clock.now() for _ in range(100)]
 assert all(a<b for a,b in zip(points,points[1:]))
 with pytest.raises(ValueError): clock.advance(0)
 clock.advance(7200); assert clock.now()>points[-1]


def test_business_creation_uses_domain_clock_and_telemetry_uses_wall_time(monkeypatch):
 class Base(DeclarativeBase): pass
 class Record(TimestampMixin,Base):
  __tablename__='domain_record'; id:Mapped[int]=mapped_column(Integer,primary_key=True)
 engine=create_engine('sqlite://'); Base.metadata.create_all(engine)
 state={'clock':'2099-01-01T00:00:00+00:00'}; clock=pilot.Clock(state); original=internship_telemetry.now
 patches=pilot.install_clock(clock)
 try:
  assert internship_telemetry.now is original
  with Session(engine) as session:
   row=Record(); session.add(row); session.commit(); assert row.created_at.year==2099 and row.updated_at.year==2099
 finally:
  for item in reversed(patches): item.stop()
  engine.dispose()


def test_atomic_checkpoint_retries_transient_windows_lock(monkeypatch,tmp_path):
 target=tmp_path/'checkpoint.json'; target.write_text('{"old": true}',encoding='utf8'); real=pilot.os.replace; calls=[]
 def flaky(src,dst):
  calls.append(1)
  if len(calls)<3: raise PermissionError('controlled Windows file lock')
  return real(src,dst)
 monkeypatch.setattr(pilot.os,'replace',flaky); monkeypatch.setattr(pilot.time,'sleep',lambda _:None)
 pilot.atomic(target,{'new':True}); assert len(calls)==3 and json.loads(target.read_text())=={'new':True}


def test_atomic_checkpoint_failure_preserves_previous_data(monkeypatch,tmp_path):
 target=tmp_path/'checkpoint.json'; target.write_text('{"old": true}',encoding='utf8')
 def fail(*_): raise PermissionError('controlled permanent lock')
 monkeypatch.setattr(pilot.os,'replace',fail); monkeypatch.setattr(pilot.time,'sleep',lambda _:None)
 with pytest.raises(PermissionError): pilot.atomic(target,{'new':True})
 assert json.loads(target.read_text())=={'old':True}


def test_recovery_and_budget_fail_closed():
 for state in ({'inflight':'ambiguous','requests':[]},{'stop':{'status':429},'requests':[]},{'requests':[{}]*180}):
  with pytest.raises(RuntimeError): pilot.check_budget(state)
 with pytest.raises(ValueError): pilot.check_url('postgresql+psycopg://postgres@localhost:5432/ai_internship')


def test_availability_probe_is_single_bounded_and_keeps_existing_stop(monkeypatch):
 import httpx
 state={'stop':{'status':503},'inflight':'existing-evaluation','requests':[{'phase':'prior'} for _ in range(9)]}
 class Response:
  status_code=200; is_success=True; headers={}
  def json(self): return {'candidates':[{'content':{'parts':[{'text':'OK'}]}}],'usageMetadata':{}}
 calls=[]
 monkeypatch.setattr(httpx,'post',lambda *a,**kw:(calls.append(1) or Response()))
 monkeypatch.setattr(pilot,'atomic',lambda *_:None)
 pilot.provider_probe(state)
 assert len(calls)==1 and len(state['requests'])==10 and state['provider_probe']['status']=='available'
 assert state['stop']['status']==503 and state['inflight']=='existing-evaluation'
 with pytest.raises(RuntimeError): pilot.provider_probe(state)
 assert len(calls)==1
