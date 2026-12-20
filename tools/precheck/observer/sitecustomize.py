import os,sys
if sys.argv[0]=="tools/run_full_regression.py":os.environ["DX_OBSERVER"]=str(os.getpid())
special=sys.argv[0].startswith('tests/test_') and os.getenv('DX_SPECIAL')=='yes'
if special or sys.argv[0].startswith('/work/tests/test_') and os.getenv("DX_OBSERVER")==str(os.getppid()):
 os.environ.pop("DX_SPECIAL" if special else "DX_OBSERVER");os.environ.pop("PYTHONPATH");sys.path.remove("/driver/observer")
 import time,atexit,unittest
 file=os.path.basename(sys.argv[0])
 def emit(action,test='-'):
  with open('/work/.precheck-logs/special.tsv' if special else '/work/.precheck-logs/cases.tsv','a') as f:print(time.time_ns(),file,action,test,sep='\t',file=f)
 emit('start')
 if file=='test_agent_capture_harness_safety.py':
  import subprocess,runpy,json
  _save=runpy.run_path('/driver/sanitize.py')['save']
  _orig=subprocess.run
  def _observe(*args,**kwargs):
   cmd=args[0] if args else kwargs.get("args")
   if not isinstance(cmd,list) or len(cmd)<2 or not str(cmd[1]).endswith('/real_evidence_capture.py'):return _orig(*args,**kwargs)
   label=('special' if special else 'full')+'-child-'+str(time.time_ns())
   def finish(rc,err):
    _save(label,err or '')
    with open('/work/.precheck-logs/children.jsonl','a') as f:
     print(json.dumps(dict(label=label,end=time.time_ns(),rc=rc,timeout=kwargs.get("timeout"),parent=os.getpid())),file=f)
   try:res=_orig(*args,**kwargs)
   except subprocess.TimeoutExpired as ex:
    finish('timeout',ex.stderr.decode(errors='replace') if isinstance(ex.stderr,bytes) else ex.stderr)
    raise
   finish(res.returncode,res.stderr)
   return res
  subprocess.run=_observe
 atexit.register(emit,'exit')
 def observe(name):
  original=getattr(unittest.TextTestResult,name)
  def record(self,test,*args,**kw):
   emit(name,test.id().split(' (')[0])
   return original(self,test,*args,**kw)
  setattr(unittest.TextTestResult,name,record)
 for name in ['startTest','stopTest','addSuccess','addSkip','addError','addFailure','addExpectedFailure','addUnexpectedSuccess']:observe(name)
