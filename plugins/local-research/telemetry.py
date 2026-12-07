"""Privacy-bounded append-only routing telemetry and explicit parent feedback."""
import json,time
from pathlib import Path

MAX_BYTES=5*1024*1024
ALLOWED={'event','time','job_id','model','tier','task_class','confidence','duration_sec','load_time_sec','generation_time_sec','tool_calls','tool_errors','verified_findings','rejected_findings','evidence_density','changed_during_run','parent_used_result','useful_findings','result_quality','failure_kind','reroute_of'}

def read(store):
    path=Path(store)/'routing-history.jsonl'
    if not path.exists():return []
    rows=[]
    for line in path.read_text(encoding='utf-8').splitlines()[-2000:]:
        try:rows.append(json.loads(line))
        except (ValueError,TypeError):continue
    return rows

def append(store,record,lock_factory):
    extra=set(record)-ALLOWED
    if extra:raise ValueError('telemetry field prohibited: '+','.join(sorted(extra)))
    record={k:v for k,v in record.items() if v is not None};record.setdefault('time',time.time())
    path=Path(store)/'routing-history.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
    with lock_factory(Path(store)/'routing-history.lock',30):
        if path.exists() and path.stat().st_size>MAX_BYTES:
            previous=path.with_suffix('.previous.jsonl')
            previous.write_bytes(path.read_bytes()[-MAX_BYTES//2:]);path.unlink()
        with path.open('a',encoding='utf-8') as f:
            f.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
    return record

def feedback(store,job_id,model,task_class,parent_used_result,verified_findings,rejected_findings,useful_findings,result_quality,lock_factory):
    vals=(verified_findings,rejected_findings,useful_findings)
    if any(type(x) is not int or x<0 or x>100 for x in vals):raise ValueError('finding counts must be integers 0..100')
    if type(parent_used_result) is not bool:raise ValueError('parent_used_result must be boolean')
    if type(result_quality) is not int or not 0<=result_quality<=5:raise ValueError('result_quality must be integer 0..5')
    return append(store,{'event':'feedback','job_id':job_id,'model':model,'task_class':task_class,'parent_used_result':parent_used_result,'verified_findings':verified_findings,'rejected_findings':rejected_findings,'useful_findings':useful_findings,'result_quality':result_quality},lock_factory)
