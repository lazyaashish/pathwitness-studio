"""Local immutable evidence workspace with transactional CAS and exact retry.

No actual enrollment, academic decisions, real records or remote credentials.
A commit saves a review, not approval of a schedule. Hashes detect accidental
corruption; they are not authentic signatures or protection from a DB owner.
"""
from __future__ import annotations
import contextlib
import json
import sqlite3
from pathlib import Path
from .model import (catalog,context,witness,canonical,digest,keys,ident,sha,integer,
                    ContractError,MAX_BYTES)
from .checker import check
from .solver import solve,MAX_BUDGET
from .diagnostics import explain
from .revisions import compare

APP_ID = 0x50575431
SCHEMA_VERSION = 1
MAX_OBJECT_BYTES = 2*1024*1024
MAX_TOTAL_BYTES = 64*1024*1024
MAX_WORKSPACES = 32
MAX_HISTORY = 256
MAX_PAGE = 20
# Portable-prefix limits are shared by admission and the independent verifier.
MAX_ARCHIVE_BYTES = 16*1024*1024
MAX_REPLAY_BUDGET = 2_000_000


def declared_replay_budget(r):
    """Cost of normalized request; compare can perform two bounded searches."""
    if r["mode"] == "check":
        return 0
    return r["node_budget"] * (2 if r["mode"] == "compare" else 1)


def archive_record_bytes(request_bytes, preview_bytes, receipt_bytes):
    # Canonical JSON uses no padding; replace the three null placeholders
    # (4 bytes each). SHA-256 receipt IDs always occupy the same 64 bytes.
    envelope = {"receipt_id":"0"*64,"receipt":None,"request":None,"preview":None}
    return len(canonical(envelope))-12+request_bytes+preview_bytes+receipt_bytes


def archive_prefix_bytes(name, record_bytes, count):
    # Brackets are present in the empty envelope. Add one separator per
    # non-first record. Workspace IDs are canonicalized exactly as on export.
    envelope = {"format":"pathwitness-prefix-v1","workspace":name,
                "head":"0"*64,"records":[]}
    return len(canonical(envelope))+record_bytes+max(0,count-1)

class StoreError(ValueError): pass
class StaleHead(StoreError): pass
class OperationConflict(StoreError): pass
class CorruptStore(StoreError): pass
class CapacityError(StoreError): pass

SCHEMA = (
    """CREATE TABLE objects(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload BLOB NOT NULL,
        size INTEGER NOT NULL CHECK(size>0 AND size<=2097152),
        CHECK(length(payload)=size)) WITHOUT ROWID""",
    """CREATE TABLE workspaces(
        name TEXT PRIMARY KEY, generation INTEGER NOT NULL CHECK(generation>=0),
        head TEXT REFERENCES objects(id),
        CHECK((generation=0 AND head IS NULL) OR (generation>0 AND head IS NOT NULL))) WITHOUT ROWID""",
    """CREATE TABLE receipts(
        workspace TEXT NOT NULL REFERENCES workspaces(name),
        generation INTEGER NOT NULL CHECK(generation>0),
        operation_id TEXT NOT NULL,
        request_id TEXT NOT NULL REFERENCES objects(id),
        preview_id TEXT NOT NULL REFERENCES objects(id),
        receipt_id TEXT NOT NULL UNIQUE REFERENCES objects(id),
        PRIMARY KEY(workspace,generation), UNIQUE(workspace,operation_id)) WITHOUT ROWID""",
)

def normalize_request(raw):
    keys(raw,{"format","workspace","operation_id","expected_generation","expected_head",
              "catalog","context","mode","node_budget","witness"})
    if raw["format"]!="pathwitness-commit-v1":raise ContractError("unknown review request format")
    c=catalog(raw["catalog"]);x=context(raw["context"],c)
    g=integer(raw["expected_generation"],0,MAX_HISTORY)
    parent=raw["expected_head"]
    if g==0 and parent is not None:raise ContractError("initial head must be null")
    if g:parent=sha(parent)
    mode=raw["mode"]
    if type(mode) is not str or mode not in ("solve","check","diagnose","compare"):
        raise ContractError("unknown review mode")
    w=raw["witness"]
    if mode=="check":
        w=witness(w,c,x)
    elif w is not None:raise ContractError("only check mode takes an explicit witness")
    r={"format":"pathwitness-commit-v1","workspace":ident(raw["workspace"]),
       "operation_id":ident(raw["operation_id"]),"expected_generation":g,"expected_head":parent,
       "catalog":c,"context":x,"mode":mode,"node_budget":integer(raw["node_budget"],1,MAX_BUDGET),"witness":w}
    if len(canonical(r))>MAX_BYTES:raise ContractError("review request exceeds bound")
    return r

def compute_preview(r,prior=None):
    """Deterministic calculation over normalized request and prior evidence."""
    c,x=r["catalog"],r["context"];n=r["node_budget"];mode=r["mode"]
    chosen=None;chosen_check=None
    if mode=="check":
        report=check(c,x,r["witness"]);status=report["status"]
        # Invalid checks are valuable artifacts, but a rejected witness
        # must not become the selected plan in subsequent comparisons.
        if status in ("feasible","unknown"):
            chosen=r["witness"];chosen_check=report
    elif mode=="solve":
        report=solve(c,x,n);status=report["status"]
        chosen,chosen_check=report["witness"],report["check"]
    elif mode=="diagnose":
        report=explain(c,x,n);baseline=report["baseline"];status=baseline["status"]
        chosen,chosen_check=baseline["witness"],baseline["check"]
    else:
        if prior is None:raise ContractError("compare requires earlier review")
        oldw=prior["preview"]["selected_witness"]
        if oldw is None:raise ContractError("compare requires a prior checked possible witness")
        old=prior["request"]
        report=compare(old["catalog"],old["context"],oldw,c,x,n)
        current=report["after_search"];status=current["status"]
        chosen,chosen_check=current["witness"],current["check"]
    out={"format":"pathwitness-preview-v1","request_id":digest(r),"catalog_revision":digest(c),
         "context_id":digest(x),"mode":mode,"status":status,"report":report,
         "selected_witness":chosen,"selected_check":chosen_check}
    if len(canonical(out))>MAX_OBJECT_BYTES:raise CapacityError("review output too large")
    return out

class Store:
    def __init__(self,path):
        self.path=Path(path)
        if not self.path.is_file():raise StoreError("initialize a PathWitness workspace file first")
        with self._db() as db:self._verify_schema(db)

    @classmethod
    def initialize(cls,path):
        path=Path(path)
        # Existing databases may be opened if they are already ours. Never
        # overwrite an unrelated DB, even if user_version happens to be zero.
        path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(str(path),timeout=10,isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            app=db.execute("PRAGMA application_id").fetchone()[0]
            ver=db.execute("PRAGMA user_version").fetchone()[0]
            tables=db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
            if app==APP_ID and ver==SCHEMA_VERSION:
                db.commit()
            elif app or ver or tables:
                raise StoreError("not an empty or supported PathWitness database")
            else:
                for sql in SCHEMA:db.execute(sql)
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                db.commit()
        except BaseException:
            db.rollback();raise
        finally:db.close()
        return cls(path)

    @contextlib.contextmanager
    def _db(self):
        db=sqlite3.connect(str(self.path),timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:yield db
        finally:db.close()

    def _verify_schema(self,db):
        if db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID or db.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise StoreError("unsupported database format")
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables!={"objects","workspaces","receipts"}:raise CorruptStore("unexpected schema")

    @contextlib.contextmanager
    def _transaction(self,db,write=False):
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            db.commit()
        except BaseException:
            db.rollback();raise

    def create(self,name):
        name=ident(name)
        with self._db() as db,self._transaction(db,True):
            if not db.execute("SELECT 1 FROM workspaces WHERE name=?",(name,)).fetchone():
                if db.execute("SELECT count(*) FROM workspaces").fetchone()[0]>=MAX_WORKSPACES:
                    raise CapacityError("workspace limit")
                db.execute("INSERT INTO workspaces VALUES(?,0,NULL)",(name,))
            return self._head(db,name)

    def _get(self,db,oid,kind):
        row=db.execute("SELECT kind,payload,size FROM objects WHERE id=?",(sha(oid),)).fetchone()
        if row is None or row["kind"]!=kind or type(row["payload"]) is not bytes or len(row["payload"])!=row["size"] or not 0<row["size"]<=MAX_OBJECT_BYTES:
            raise CorruptStore("missing or invalid "+kind)
        try:
            val=json.loads(row["payload"].decode("ascii"))
            if canonical(val)!=row["payload"] or digest(val)!=oid:raise CorruptStore("object digest mismatch")
        except (ValueError,UnicodeError,TypeError,RecursionError) as e:
            raise CorruptStore("invalid immutable object") from e
        return val

    def _put(self,db,kind,value):
        payload=canonical(value)
        if not 0<len(payload)<=MAX_OBJECT_BYTES:raise CapacityError("object size limit")
        oid=digest(value)
        row=db.execute("SELECT kind,payload FROM objects WHERE id=?",(oid,)).fetchone()
        if row:
            if row["kind"]!=kind or row["payload"]!=payload:raise CorruptStore("object identity collision")
        else:
            total=db.execute("SELECT coalesce(sum(size),0) FROM objects").fetchone()[0]
            if total+len(payload)>MAX_TOTAL_BYTES:raise CapacityError("workspace database payload limit")
            db.execute("INSERT INTO objects VALUES(?,?,?,?)",(oid,kind,payload,len(payload)))
        return oid

    def _head(self,db,name):
        row=db.execute("SELECT generation,head FROM workspaces WHERE name=?",(name,)).fetchone()
        if row is None:raise StoreError("workspace does not exist")
        # Validate head is the actual latest indexed receipt (including zero).
        latest=db.execute("SELECT generation,receipt_id FROM receipts WHERE workspace=? ORDER BY generation DESC LIMIT 1",(name,)).fetchone()
        if (row["generation"],row["head"]) != ((latest[0],latest[1]) if latest else (0,None)):
            raise CorruptStore("head and receipt index disagree")
        return {"workspace":name,"generation":row["generation"],"head":row["head"]}

    def head(self,name):
        with self._db() as db,self._transaction(db):
            return self._head(db,ident(name))

    def _row_receipt(self,db,row,full=False):
        r=self._get(db,row["receipt_id"],"receipt")
        if type(r) is not dict or r.get("format")!="pathwitness-receipt-v1":
            raise CorruptStore("invalid receipt object")
        if (r.get("workspace"),r.get("generation"),r.get("operation_id"),r.get("request_id"),r.get("preview_id")) != (
            row["workspace"],row["generation"],row["operation_id"],row["request_id"],row["preview_id"]):
            raise CorruptStore("receipt index mismatch")
        prev=db.execute("SELECT receipt_id FROM receipts WHERE workspace=? AND generation=?",
                        (row["workspace"],row["generation"]-1)).fetchone()
        if r.get("parent")!=(prev[0] if prev else None) or ((prev is None)!=(row["generation"]==1)):
            raise CorruptStore("receipt parent mismatch")
        if not full:return {"receipt_id":row["receipt_id"],"receipt":r}
        request=self._get(db,r["request_id"],"request")
        preview=self._get(db,r["preview_id"],"preview")
        c=self._get(db,r["catalog_revision"],"catalog")
        x=self._get(db,r["context_id"],"context")
        try:
            if canonical(normalize_request(request))!=canonical(request) or canonical(request["catalog"])!=canonical(c) or canonical(request["context"])!=canonical(x):
                raise CorruptStore("receipt input mismatch")
            if (request["expected_generation"]+1,request["expected_head"],request["workspace"],request["operation_id"])!=(r["generation"],r["parent"],r["workspace"],r["operation_id"]):
                raise CorruptStore("receipt request index mismatch")
            if preview["request_id"]!=r["request_id"] or preview["catalog_revision"]!=r["catalog_revision"] or preview["context_id"]!=r["context_id"] or preview["mode"]!=r["mode"] or preview["status"]!=r["status"]:
                raise CorruptStore("receipt preview mismatch")
            w=preview["selected_witness"]
            if w is not None:
                if canonical(self._get(db,r["witness_id"],"witness"))!=canonical(w) or canonical(check(c,x,w))!=canonical(preview["selected_check"]):
                    raise CorruptStore("selected witness does not verify")
                if canonical(self._get(db,r["check_id"],"check"))!=canonical(preview["selected_check"]):
                    raise CorruptStore("stored check mismatch")
            elif r["witness_id"] is not None or r["check_id"] is not None or preview["selected_check"] is not None:
                raise CorruptStore("unexpected selected witness")
        except (KeyError,TypeError,ContractError) as e:
            raise CorruptStore("invalid receipt evidence") from e
        return {"receipt_id":row["receipt_id"],"receipt":r,"request":request,"preview":preview}

    def get_receipt(self,name,receipt_id):
        name=ident(name);receipt_id=sha(receipt_id)
        with self._db() as db,self._transaction(db):
            row=db.execute("SELECT * FROM receipts WHERE workspace=? AND receipt_id=?",(name,receipt_id)).fetchone()
            if row is None:raise StoreError("receipt not found in workspace")
            return self._row_receipt(db,row,True)

    def history(self,name,anchor=None,before=None,limit=MAX_PAGE):
        name=ident(name);limit=integer(limit,1,MAX_PAGE)
        with self._db() as db,self._transaction(db):
            h=self._head(db,name)
            anchor=h["generation"] if anchor is None else integer(anchor,0,h["generation"])
            before=anchor+1 if before is None else integer(before,1,anchor+1)
            rows=db.execute("SELECT * FROM receipts WHERE workspace=? AND generation<=? AND generation<? ORDER BY generation DESC LIMIT ?",
                            (name,anchor,before,limit+1)).fetchall()
            return {"workspace":name,"anchor":anchor,"current_head":h,
                    "items":[self._row_receipt(db,r) for r in rows[:limit]],
                    "next_before":rows[limit-1]["generation"] if len(rows)>limit else None}

    def _require_head(self,db,r):
        h=self._head(db,r["workspace"])
        if (h["generation"],h["head"])!=(r["expected_generation"],r["expected_head"]):
            raise StaleHead("workspace advanced; preview against its current head")
        if h["head"]:
            row=db.execute("SELECT * FROM receipts WHERE receipt_id=?",(h["head"],)).fetchone()
            self._row_receipt(db,row,True)
        return h

    def _prepare(self,r):
        with self._db() as db,self._transaction(db):
            h=self._require_head(db,r)
            prior=None
            if r["mode"]=="compare":
                if not h["head"]:raise ContractError("compare requires earlier review")
                row=db.execute("SELECT * FROM receipts WHERE receipt_id=?",(h["head"],)).fetchone()
                prior=self._row_receipt(db,row,True)
        return compute_preview(r,prior)

    def preview(self,raw_request):
        r=normalize_request(raw_request);p=self._prepare(r)
        return {"preview_id":digest(p),"preview":p}

    def _retry(self,db,r,pid):
        row=db.execute("SELECT * FROM receipts WHERE workspace=? AND operation_id=?",
                       (r["workspace"],r["operation_id"])).fetchone()
        if row is None:return None
        if (row["request_id"],row["preview_id"])!=(digest(r),pid):
            raise OperationConflict("operation ID already used for different review")
        return {"replayed":True,**self._row_receipt(db,row,True)}

    def _require_portable_prefix(self, db, r, p, receipt):
        """Admit new receipts only if their full prefix fits the export contract.

        Run inside the same write transaction as the head CAS, after the
        prospective immutable objects are prepared but before receipt insertion.
        Use exact canonical lengths, no historical preview replay, and never
        charge for an exact retry (handled before this step). Legacy prefixes
        outside the bound remain readable/retryable but cannot grow.
        """
        name = r["workspace"]
        count = 1
        work = declared_replay_budget(r)
        size = archive_record_bytes(len(canonical(r)),len(canonical(p)),len(canonical(receipt)))
        rows = db.execute("""SELECT q.generation,q.request_id,
            a.kind AS request_kind,a.payload AS request_payload,a.size AS request_size,
            b.kind AS preview_kind,b.size AS preview_size,length(b.payload) AS preview_length,
            c.kind AS receipt_kind,c.size AS receipt_size,length(c.payload) AS receipt_length
            FROM receipts q JOIN objects a ON a.id=q.request_id
            JOIN objects b ON b.id=q.preview_id JOIN objects c ON c.id=q.receipt_id
            WHERE q.workspace=? ORDER BY q.generation""",(name,))
        for row in rows:
            # Validate indexed lengths and each prior budget's immutable source.
            if (row["generation"]!=count or row["request_kind"]!="request" or
                row["preview_kind"]!="preview" or row["receipt_kind"]!="receipt" or
                type(row["request_payload"]) is not bytes or len(row["request_payload"])!=row["request_size"] or
                row["preview_size"]!=row["preview_length"] or row["receipt_size"]!=row["receipt_length"]):
                raise CorruptStore("invalid portable prefix index")
            try:
                prior=json.loads(row["request_payload"].decode("ascii"))
                if (canonical(prior)!=row["request_payload"] or digest(prior)!=row["request_id"] or
                    prior["mode"] not in ("solve","check","diagnose","compare")):
                    raise CorruptStore("invalid portable prefix request")
                integer(prior["node_budget"],1,MAX_BUDGET)
            except (KeyError,ValueError,TypeError,UnicodeError,RecursionError) as e:
                raise CorruptStore("invalid portable prefix request") from e
            count+=1
            work+=declared_replay_budget(prior)
            size+=archive_record_bytes(row["request_size"],row["preview_size"],row["receipt_size"])
        if count!=r["expected_generation"]+1:
            raise CorruptStore("portable prefix generation mismatch")
        if work>MAX_REPLAY_BUDGET:
            raise CapacityError("Verified prefix replay budget would be exceeded; use a smaller search budget or a new workspace. Nothing saved.")
        if archive_prefix_bytes(name,size,count)>MAX_ARCHIVE_BYTES:
            raise CapacityError("Verified prefix byte limit would be exceeded; use a new workspace. Nothing saved.")

    def _before_commit(self):
        """Test hook; no external callbacks in service."""

    def _after_commit(self):
        """Test hook for loss of acknowledgement after durable commit."""

    def commit(self,raw_request,preview_id):
        r=normalize_request(raw_request);pid=sha(preview_id)
        with self._db() as db,self._transaction(db):
            retry=self._retry(db,r,pid)
            if retry:return retry
        try:p=self._prepare(r)
        except StaleHead:
            # Concurrent exact request may have committed just before prepare.
            with self._db() as db,self._transaction(db):
                retry=self._retry(db,r,pid)
                if retry:return retry
            raise
        if digest(p)!=pid:raise OperationConflict("preview differs from deterministic recomputation")
        with self._db() as db,self._transaction(db,True):
            retry=self._retry(db,r,pid)
            if retry:return retry
            h=self._require_head(db,r)
            if h["generation"]>=MAX_HISTORY:raise CapacityError("workspace history limit")
            w=p["selected_witness"]
            c=p["selected_check"]
            if w is not None and canonical(check(r["catalog"],r["context"],w))!=canonical(c):
                raise CorruptStore("independent checker disagreement")
            receipt={"format":"pathwitness-receipt-v1","workspace":r["workspace"],
                     "generation":h["generation"]+1,"parent":h["head"],"operation_id":r["operation_id"],
                     "request_id":self._put(db,"request",r),"preview_id":self._put(db,"preview",p),
                     "catalog_revision":self._put(db,"catalog",r["catalog"]),
                     "context_id":self._put(db,"context",r["context"]),
                     "witness_id":self._put(db,"witness",w) if w is not None else None,
                     "check_id":self._put(db,"check",c) if c is not None else None,
                     "mode":r["mode"],"status":p["status"]}
            rid=self._put(db,"receipt",receipt)
            self._require_portable_prefix(db,r,p,receipt)
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?)",
                       (r["workspace"],receipt["generation"],r["operation_id"],receipt["request_id"],pid,rid))
            changed=db.execute("UPDATE workspaces SET generation=?,head=? WHERE name=? AND generation=? AND head IS ?",
                               (receipt["generation"],rid,r["workspace"],h["generation"],h["head"])).rowcount
            if changed!=1:raise StaleHead("workspace advanced")
            self._before_commit()
        self._after_commit()
        return {"replayed":False,"receipt_id":rid,"receipt":receipt,"request":r,"preview":p}
