"""Reproduce the bounded portable-prefix admission/verification scaling check."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from pathwitness.archive import export_prefix,verify_archive
from pathwitness.__main__ import demo_request
from pathwitness.store import Store

def run():
    with TemporaryDirectory() as temp:
        s=Store.initialize(Path(temp)/'bench.db');s.create('Bench')
        results=[];commit_total=0
        for n in range(1,257):
            r=demo_request(s,'Bench',f'Op{n}','baseline',1)
            p=s.preview(r);start=perf_counter();v=s.commit(r,p['preview_id'])
            elapsed=perf_counter()-start;commit_total+=elapsed
            if n in (1,16,64,128,256):
                start=perf_counter();raw=export_prefix(s,'Bench',v['receipt_id'])
                duration=perf_counter()-start
                independent=verify_archive(raw,v['receipt_id'])
                assert independent['records']==n and independent['declared_replay_budget']==n
                results.append({'generation':n,'prefix_bytes':len(raw),
                    'commit_ms':round(elapsed*1000,3),'export_ms':round(duration*1000,3),
                    'declared_budget':independent['declared_replay_budget']})
        assert s.head('Bench')['generation']==256
        return {'results':results,'total_commit_seconds':round(commit_total,4),
                'fixture':'synthetic baseline with 1 declared node; one local run, timing descriptive only'}

if __name__=='__main__':print(json.dumps(run(),indent=2))
