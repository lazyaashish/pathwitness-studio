"""Regression: no new saved review may make the complete prefix unexportable."""
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from pathwitness.archive import export_prefix, verify_archive, ArchiveLimit
from pathwitness.__main__ import demo_request
from pathwitness.model import canonical
from pathwitness.store import (Store, CapacityError, archive_record_bytes,
    archive_prefix_bytes, StaleHead, CorruptStore)

class PortablePrefixTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'local.db';self.s=Store.initialize(self.db)
        self.s.create('Workshop');self.s.create('Other')
    def snapshot(self):
        with sqlite3.connect(self.db) as db:
            return {table:db.execute('SELECT * FROM '+table+' ORDER BY 1,2').fetchall()
                for table in ('objects','workspaces','receipts')}
    def request(self,op,budget=1_000_000,story='baseline',name='Workshop'):
        return demo_request(self.s,name,op,story,budget)
    def prepare(self,*args,**kw):
        r=self.request(*args,**kw);return r,self.s.preview(r)['preview_id']
    def save(self,*args,**kw):return self.s.commit(*self.prepare(*args,**kw))
    def verify(self,result,work):
        rid=result['receipt_id'];data=export_prefix(self.s,result['receipt']['workspace'],rid)
        audit=verify_archive(data,rid)
        self.assertEqual(audit['declared_replay_budget'],work)
        self.assertEqual(audit['records'],result['receipt']['generation'])
        return data
    def test_actual_replay_limit_rejects_without_side_effect_and_retry_still_works(self):
        r,p=self.prepare('One');a=self.s.commit(r,p)
        b=self.save('Two');old=self.verify(b,2_000_000)
        fresh,pid=self.prepare('Three',1);before=self.snapshot()
        # Third real review originally saved successfully but export failed.
        with self.assertRaisesRegex(CapacityError,'Verified prefix replay budget'):
            self.s.commit(fresh,pid)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.s.head('Workshop')['generation'],2)
        self.assertEqual(self.verify(b,2_000_000),old)
        self.assertTrue(Store(self.db).commit(r,p)['replayed'])
        self.assertEqual(self.snapshot(),before)
        # An explicit supplied-witness check consumes zero declared search work.
        saved=self.save('Check',1_000_000,'invalid')
        self.verify(saved,2_000_000)
        # Bounds are per workspace, not per database or across retries.
        other=self.save('OtherOne',name='Other');self.verify(other,1_000_000)
    def test_compare_cost_and_lower_budget_recovery(self):
        first=self.save('Base',600_000)
        before=self.snapshot()
        request,pid=self.prepare('CompareLarge',700_001,'revision')
        with self.assertRaises(CapacityError):self.s.commit(request,pid)
        self.assertEqual(self.snapshot(),before)
        good=self.save('CompareFits',700_000,'revision')
        self.verify(good,2_000_000)
        self.verify(first,600_000)
    def test_exact_canonical_byte_count_and_equal_limit(self):
        # Compute the oracle from an unconstrained clone, not size helpers.
        first=self.save('A',1,'baseline');self.verify(first,1)
        r,pid=self.prepare('B',100,'conflict')
        with tempfile.TemporaryDirectory() as d:
            other_db=Path(d)/'same.db'
            with sqlite3.connect(self.db) as src,sqlite3.connect(other_db) as dst:src.backup(dst)
            copied=Store(other_db);res=copied.commit(r,pid)
            expected=export_prefix(copied,'Workshop',res['receipt_id'])
        before=self.snapshot()
        with patch('pathwitness.store.MAX_ARCHIVE_BYTES',len(expected)-1):
            with self.assertRaisesRegex(CapacityError,'Verified prefix byte limit'):self.s.commit(r,pid)
        self.assertEqual(self.snapshot(),before)
        with patch('pathwitness.store.MAX_ARCHIVE_BYTES',len(expected)):
            saved=self.s.commit(r,pid)
        self.assertEqual(export_prefix(self.s,'Workshop',saved['receipt_id']),expected)
        obj=json.loads(expected)
        individual=[archive_record_bytes(*(len(canonical(row[k])) for k in ('request','preview','receipt'))) for row in obj['records']]
        self.assertEqual(individual,[len(canonical(row)) for row in obj['records']])
        self.assertEqual(archive_prefix_bytes('Workshop',sum(individual),len(individual)),len(expected))
    def test_legacy_over_limit_is_preserved_not_extended(self):
        # Recreate an old-method saved prefix without running a historical replay.
        with patch('pathwitness.store.MAX_REPLAY_BUDGET',4_000_000):
            first=self.save('Old1');r,p=self.prepare('Old2');second=self.s.commit(r,p)
            third=self.save('Old3')
        before=self.snapshot()
        with self.assertRaises(ArchiveLimit):export_prefix(self.s,'Workshop',third['receipt_id'])
        self.verify(first,1_000_000);self.verify(second,2_000_000)
        self.assertEqual(Store(self.db).get_receipt('Workshop',third['receipt_id'])['receipt'],third['receipt'])
        self.assertTrue(self.s.commit(r,p)['replayed'])
        with self.assertRaises(CapacityError):self.s.commit(*self.prepare('NewCheck',1,'invalid'))
        self.assertEqual(self.snapshot(),before)
    def test_concurrent_previews_near_boundary_only_one_can_commit(self):
        self.save('Prior1',1_000_000);self.save('Prior2',999_999)
        pending=[self.prepare('Alpha',1),self.prepare('Beta',1)]
        def submit(pair):
            try:return Store(self.db).commit(*pair)
            except StaleHead:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(submit,pending))
        self.assertEqual(sum(r is not None for r in results),1)
        winner=next(r for r in results if r is not None);self.verify(winner,2_000_000)
        before=self.snapshot()
        with self.assertRaises(CapacityError):self.s.commit(*self.prepare('After',1))
        self.assertEqual(self.snapshot(),before)
        index=0 if results[0] is not None else 1
        self.assertTrue(self.s.commit(*pending[index])['replayed'])
    def test_corrupt_older_preview_or_receipt_refuses_fresh_append(self):
        first = self.save('First', 100)
        second = self.save('Second', 100)
        pristine = self.verify(second, 200)
        r,pid = self.prepare('Third', 100)
        other,pother = self.prepare('Elsewhere', 100, name='Other')
        self.s.commit(other,pother)
        for kind,oid,token,replacement in (
            ('preview',first['receipt']['preview_id'],b'pathwitness-preview-v1',b'pathwitness-preview-v2'),
            ('receipt',first['receipt_id'],b'pathwitness-receipt-v1',b'pathwitness-receipt-v2'),
            ('request',first['receipt']['request_id'],b'pathwitness-commit-v1',b'pathwitness-commit-v2'),
        ):
            with self.subTest(kind=kind):
                with sqlite3.connect(self.db) as db:
                    original=db.execute('SELECT payload FROM objects WHERE id=?',(oid,)).fetchone()[0]
                    corrupt=original.replace(token,replacement,1)
                    self.assertNotEqual(original,corrupt)
                    self.assertEqual(len(original),len(corrupt))
                    db.execute('UPDATE objects SET payload=? WHERE id=?',(corrupt,oid))
                before=self.snapshot()
                with self.assertRaises(CorruptStore):
                    export_prefix(self.s,'Workshop',second['receipt_id'])
                # Head-only validation intentionally leaves this preview usable;
                # commit must refuse to extend the corrupt historical prefix.
                self.assertEqual(self.s.preview(r)['preview_id'],pid)
                with self.assertRaises(CorruptStore): self.s.commit(r,pid)
                self.assertEqual(self.snapshot(),before)
                self.assertEqual(self.s.head('Workshop')['generation'],2)
                # An unrelated, intact workspace remains readable/exportable.
                self.assertEqual(self.s.head('Other')['generation'],1)
                with sqlite3.connect(self.db) as db:
                    db.execute('UPDATE objects SET payload=? WHERE id=?',(original,oid))
                self.assertEqual(self.verify(second,200),pristine)
        saved=self.s.commit(r,pid)
        self.verify(saved,300)

    def test_older_revision_dependencies_are_authenticated_before_append(self):
        a=self.save('Baseline',10000)
        b=self.save('Changed',10000,'revision')
        r,pid=self.prepare('Fresh',10000)
        pristine=self.verify(b,30000)
        for key in ('catalog_revision','context_id','witness_id','check_id'):
            with self.subTest(key=key):
                oid=a['receipt'][key]
                self.assertNotEqual(oid,b['receipt'][key])
                with sqlite3.connect(self.db) as db:
                    original=db.execute('SELECT payload FROM objects WHERE id=?',(oid,)).fetchone()[0]
                    corrupt=original[:-1]+b'!'
                    self.assertEqual(len(original),len(corrupt))
                    db.execute('UPDATE objects SET payload=? WHERE id=?',(corrupt,oid))
                before=self.snapshot()
                self.assertEqual(self.s.preview(r)['preview_id'],pid)
                with self.assertRaises(CorruptStore): self.s.commit(r,pid)
                self.assertEqual(self.snapshot(),before)
                with sqlite3.connect(self.db) as db:
                    db.execute('UPDATE objects SET payload=? WHERE id=?',(original,oid))
                self.assertEqual(self.verify(b,30000),pristine)
        self.verify(self.s.commit(r,pid),40000)

    def test_size_oracle_on_all_modes_and_workspaces(self):
        # Independent full canonical serialization after each commit; all
        # envelopes, IDs and decimal digit transitions must count exactly.
        self.s.create('Long_Workspace_9')
        for name in ('Workshop','Long_Workspace_9'):
            work=0
            for n in range(13):
                story=('baseline','revision','conflict','conditional','invalid')[n%5]
                budget=(10000 if story!='invalid' else 1_000_000)
                # A revision requires a definite/conditional prior witness.
                result=self.save(f'Op{n}',budget,story,name)
                work+={'baseline':budget,'revision':2*budget,'conflict':budget,'conditional':budget,'invalid':0}[story]
                data=self.verify(result,work);rows=json.loads(data)['records']
                sizes=[archive_record_bytes(*(len(canonical(row[k])) for k in ('request','preview','receipt'))) for row in rows]
                self.assertEqual(sizes,[len(canonical(row)) for row in rows])
                self.assertEqual(archive_prefix_bytes(name,sum(sizes),len(sizes)),len(data))

if __name__=='__main__':unittest.main()
