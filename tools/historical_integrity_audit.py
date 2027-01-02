"""Independent fresh-DB probes, only synthetic PathWitness fixtures."""
import json, sqlite3, tempfile
from pathlib import Path
from pathwitness.store import Store, CorruptStore
from pathwitness.archive import export_prefix,verify_archive
from pathwitness.__main__ import demo_request

keys=('request_id','preview_id','receipt_id','catalog_revision','context_id','witness_id','check_id')
results=[]
for key in keys:
    with tempfile.TemporaryDirectory() as temp:
        db=Path(temp)/'evidence.sqlite';s=Store.initialize(db);s.create('Test')
        def req(story,op):
            r=demo_request(s,'Test',op,story,10000);return r,s.preview(r)['preview_id']
        def snap():
            with sqlite3.connect(db) as c:
                return [c.execute('SELECT * FROM '+t+' ORDER BY 1,2').fetchall() for t in ('objects','receipts','workspaces')]
        first=s.commit(*req('baseline','First'));second=s.commit(*req('revision','Second'))
        good=export_prefix(s,'Test',second['receipt_id']);assert verify_archive(good,second['receipt_id'])['records']==2
        third=req('baseline','Third');oid=first['receipt_id'] if key=='receipt_id' else first['receipt'][key]
        with sqlite3.connect(db) as c:
            body=c.execute('SELECT payload FROM objects WHERE id=?',(oid,)).fetchone()[0]
            changed=body[:-1]+b'!';assert len(changed)==len(body) and changed!=body
            c.execute('UPDATE objects SET payload=? WHERE id=?',(changed,oid))
        assert s.preview(third[0])['preview_id']==third[1];before=snap()
        try: export_prefix(s,'Test',second['receipt_id'])
        except CorruptStore: pass
        else: raise AssertionError('corruption went undetected')
        try:
            res=s.commit(*third);status='APPENDED';assert res['receipt']['generation']==3
        except CorruptStore: status='REFUSED';assert snap()==before and s.head('Test')['generation']==2
        with sqlite3.connect(db) as c:c.execute('UPDATE objects SET payload=? WHERE id=?',(body,oid))
        assert export_prefix(s,'Test',second['receipt_id'])==good
        if status=='REFUSED':
            result=s.commit(*third);assert verify_archive(export_prefix(s,'Test',result['receipt_id']),result['receipt_id'])['records']==3
        results.append({'object':key,'status':status})
print(json.dumps({'results':results,'refused':sum(x['status']=='REFUSED' for x in results),'appended':sum(x['status']=='APPENDED' for x in results)},indent=2))
