"""Portable full-prefix evidence format, read-only independent replay.

Canonical JSON avoids executable documents, extraction paths and ZIP bombs.
Every included revision is replayed from the explicit request. An optional
externally known receipt hash establishes identity of the final prefix, not
who approved it. No restore/import into active workspaces.
"""
from __future__ import annotations
import json
from .model import canonical,digest,keys,ident,sha,ContractError
from .store import normalize_request,compute_preview,MAX_HISTORY,MAX_OBJECT_BYTES,StoreError
from .checker import check

MAX_ARCHIVE_BYTES=16*1024*1024
MAX_REPLAY_BUDGET=2_000_000

class ArchiveError(ValueError):pass
class ArchiveLimit(ArchiveError):pass

def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ArchiveError("duplicate JSON key")
        out[k]=v
    return out

def _parse(data):
    if type(data) is not bytes or not 0<len(data)<=MAX_ARCHIVE_BYTES:
        raise ArchiveLimit("archive size exceeds supported bound")
    try:
        obj=json.loads(data.decode("ascii"),object_pairs_hook=_pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ArchiveError("nonfinite JSON")))
        if canonical(obj)!=data:raise ArchiveError("archive not canonical")
        return obj
    except (ValueError,UnicodeError,RecursionError,TypeError) as exc:
        if isinstance(exc,ArchiveError):raise
        raise ArchiveError("invalid archive JSON") from exc

def _receipt_for(r,p,gen,parent):
    w=p["selected_witness"];c=p["selected_check"]
    return {"format":"pathwitness-receipt-v1","workspace":r["workspace"],
            "generation":gen,"parent":parent,"operation_id":r["operation_id"],
            "request_id":digest(r),"preview_id":digest(p),
            "catalog_revision":digest(r["catalog"]),"context_id":digest(r["context"]),
            "witness_id":digest(w) if w is not None else None,
            "check_id":digest(c) if c is not None else None,
            "mode":r["mode"],"status":p["status"]}

def verify_archive(data,expected_head=None):
    obj=_parse(data)
    try:
        keys(obj,{"format","workspace","head","records"})
        if obj["format"]!="pathwitness-prefix-v1":raise ArchiveError("unsupported archive format")
        name=ident(obj["workspace"]);head=sha(obj["head"])
        if expected_head is not None and sha(expected_head)!=head:
            raise ArchiveError("archive head does not match independently supplied anchor")
        records=obj["records"]
        if type(records) is not list or not 1<=len(records)<=MAX_HISTORY:
            raise ArchiveLimit("unsupported prefix length")
        # Validate all requests, declared work and sizes before replay. Never
        # trust a claimed actual node count supplied by an untrusted archive.
        work=0
        requests=[]
        for item in records:
            keys(item,{"receipt_id","receipt","request","preview"})
            sha(item["receipt_id"])
            r=normalize_request(item["request"])
            if canonical(r)!=canonical(item["request"]):raise ArchiveError("request is not normalized")
            if len(canonical(item["preview"]))>MAX_OBJECT_BYTES:raise ArchiveLimit("oversized preview")
            work+=0 if r["mode"]=="check" else r["node_budget"]*(2 if r["mode"]=="compare" else 1)
            if work>MAX_REPLAY_BUDGET:raise ArchiveLimit("declared total replay budget exceeds supported bound")
            requests.append(r)
        parent=None;prior=None;seen=set();statuses=[]
        for generation,(item,r) in enumerate(zip(records,requests),1):
            if (r["workspace"],r["expected_generation"],r["expected_head"])!=(name,generation-1,parent):
                raise ArchiveError("broken workspace or prefix parent")
            if r["operation_id"] in seen:raise ArchiveError("duplicate operation ID")
            seen.add(r["operation_id"])
            # First check identities and canonical payloads, then actual semantic
            # replay. Re-hashing forged outputs alone cannot validate them.
            p=item["preview"]
            receipt=_receipt_for(r,p,generation,parent)
            if canonical(receipt)!=canonical(item["receipt"]) or digest(receipt)!=item["receipt_id"]:
                raise ArchiveError("receipt or object hash mismatch")
            fresh=compute_preview(r,prior)
            if canonical(fresh)!=canonical(p):raise ArchiveError("semantic replay differs from stored preview")
            if p["selected_witness"] is not None and canonical(check(r["catalog"],r["context"],p["selected_witness"]))!=canonical(p["selected_check"]):
                raise ArchiveError("independent witness verification failed")
            parent=item["receipt_id"];prior=item
            statuses.append({"generation":generation,"receipt_id":parent,"mode":r["mode"],"status":p["status"]})
        if parent!=head:raise ArchiveError("prefix head mismatch")
        return {"format":"pathwitness-verification-v1","status":"verified","workspace":name,
                "head":head,"records":len(records),"declared_replay_budget":work,
                "anchor":"matched-external-head" if expected_head is not None else "self-consistent-unanchored",
                "reviews":statuses,
                "limits":"Checks deterministic fictional evidence and hash links, not authenticity or real academic eligibility."}
    except (ContractError,StoreError,KeyError,TypeError,RecursionError) as exc:
        raise ArchiveError("archive violates review contract") from exc

def export_prefix(store,name,receipt_id):
    name=ident(name);rid=sha(receipt_id)
    chain=[];size=0
    while rid is not None:
        if len(chain)>=MAX_HISTORY:raise ArchiveLimit("prefix too long")
        row=store.get_receipt(name,rid)
        size+=len(canonical(row))
        if size>MAX_ARCHIVE_BYTES:raise ArchiveLimit("prefix too large")
        chain.append(row);rid=row["receipt"]["parent"]
    obj={"format":"pathwitness-prefix-v1","workspace":name,"head":receipt_id,"records":list(reversed(chain))}
    data=canonical(obj)
    # Refuse to deliver corrupt or unverifiable history. No database import.
    verify_archive(data,receipt_id)
    return data
