"""Loopback-only local fictional review workshop; no authentication or remote access."""
import argparse
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import re
import sqlite3
from .model import canonical, decode, keys, ident, integer, sha, ContractError, MAX_BYTES
from .store import Store, StoreError, StaleHead, OperationConflict, CapacityError, CorruptStore
from .archive import export_prefix, ArchiveError
from .__main__ import demo_request

ASSETS = {"/":("index.html","text/html; charset=utf-8"),
          "/style.css":("style.css","text/css; charset=utf-8"),
          "/app.mjs":("app.mjs","text/javascript; charset=utf-8"),
          "/view.mjs":("view.mjs","text/javascript; charset=utf-8"),
          "/render.mjs":("render.mjs","text/javascript; charset=utf-8")}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
STORIES={"baseline","revision","invalid","conflict","conditional"}

def query(url, allowed, required=()):
    # Python 3.10 rejects an empty query under strict_parsing; no query is valid.
    # Keep strict parsing for nonempty queries, including malformed fields.
    q=parse_qs(url.query,keep_blank_values=True,strict_parsing=True,max_num_fields=5) if url.query else {}
    if set(q)-set(allowed) or set(required)-set(q) or any(len(v)!=1 for v in q.values()):
        raise ContractError("unexpected, missing or repeated query parameters")
    return {k:v[0] for k,v in q.items()}

def number(value,lo,hi):
    if not re.fullmatch(r"[0-9]{1,7}",value):raise ContractError("invalid integer query")
    return integer(int(value),lo,hi)

class WorkshopServer(HTTPServer):
    allow_reuse_address=True
    def __init__(self,store,workspace,port):
        self.store=store
        self.workspace=ident(workspace)
        store.head(workspace)
        super().__init__(("127.0.0.1",port),Handler)
        self.authority=f"127.0.0.1:{self.server_port}"
        self.origin="http://"+self.authority
    def get_request(self):
        conn,addr=super().get_request()
        conn.settimeout(3)
        return conn,addr

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    server_version="PathWitness"
    sys_version=""
    def log_message(self,*args):pass
    def respond(self,status,body,content_type="application/json; charset=utf-8",download=False):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Content-Security-Policy",CSP)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cache-Control","no-store")
        self.send_header("Connection","close")
        if download:self.send_header("Content-Disposition",'attachment; filename="pathwitness-evidence.json"')
        self.end_headers()
        self.wfile.write(body)
    def json(self,status,value):self.respond(status,canonical(value))
    def send_error(self,code,message=None,explain=None):
        self.json(code,{"error":"HTTPError","message":message or "Unsupported HTTP request"})
    def one(self,key):
        v=self.headers.get_all(key,[])
        if len(v)>1:raise ContractError("repeated "+key+" header")
        return v[0] if v else None
    def guard(self,mutation):
        # Absolute targets and attacker-supplied Host must never route to local workspace.
        if self.one("Host")!=self.server.authority:raise PermissionError("unexpected Host")
        origin=self.one("Origin")
        if origin is not None and origin!=self.server.origin:raise PermissionError("unexpected Origin")
        if mutation and origin!=self.server.origin:raise PermissionError("same-origin mutation required")
        if self.one("Transfer-Encoding") is not None:raise ContractError("transfer encoding not supported")
        if self.one("Expect") is not None:raise ContractError("Expect not supported")
        length=self.one("Content-Length")
        if not mutation and length not in (None,"0"):raise ContractError("GET body not supported")
        if len(self.path)>2048 or not self.path.startswith("/") or self.path.startswith("//"):
            raise ContractError("invalid request target")
        u=urlsplit(self.path)
        if u.scheme or u.netloc or u.fragment:raise ContractError("invalid request target")
        return u
    def body(self):
        if self.one("Content-Type")!="application/json":raise ContractError("application/json required")
        length=self.one("Content-Length")
        if length is None:raise ContractError("Content-Length required")
        n=number(length,1,MAX_BYTES)
        # Timeout is per socket read, not a comprehensive denial-of-service defense.
        raw=self.rfile.read(n)
        if len(raw)!=n:raise ContractError("incomplete request body")
        return decode(raw)
    def dispatch(self,mutation=False):
        u=self.guard(mutation);s=self.server.store;name=self.server.workspace
        if not mutation:
            if u.path in ASSETS:
                query(u,())
                file,mime=ASSETS[u.path]
                self.respond(200,(Path(__file__).parent/"web"/file).read_bytes(),mime);return
            if u.path=="/api/head":
                query(u,());self.json(200,s.head(name));return
            if u.path=="/api/history":
                q=query(u,("anchor","before","limit"))
                a=number(q["anchor"],0,256) if "anchor" in q else None
                b=number(q["before"],1,257) if "before" in q else None
                l=number(q.get("limit","8"),1,20)
                self.json(200,s.history(name,a,b,l));return
            if u.path=="/api/demo-request":
                q=query(u,("story","operation","budget"),("story","operation"))
                if q["story"] not in STORIES:raise ContractError("unknown story")
                self.json(200,demo_request(s,name,ident(q["operation"]),q["story"],number(q.get("budget","10000"),1,1000000)));return
            if u.path in ("/api/receipt","/api/export"):
                q=query(u,("id",),("id",));rid=sha(q["id"])
                if u.path.endswith("export"):self.respond(200,export_prefix(s,name,rid),download=True)
                else:self.json(200,s.get_receipt(name,rid))
                return
        elif u.path in ("/api/preview","/api/commit"):
            query(u,())
            obj=self.body()
            keys(obj,{"request"} if u.path.endswith("preview") else {"request","preview_id"})
            if type(obj["request"]) is not dict or obj["request"].get("workspace")!=name:
                raise PermissionError("request is outside configured workshop")
            if u.path.endswith("preview"):self.json(200,s.preview(obj["request"]))
            else:self.json(200,s.commit(obj["request"],obj["preview_id"]))
            return
        self.json(404,{"error":"NotFound","message":"Unknown workshop route"})
    def run_request(self,mutation=False):
        try:self.dispatch(mutation)
        except PermissionError as e:self.json(403,{"error":"Forbidden","message":str(e)})
        except (StaleHead,OperationConflict) as e:self.json(409,{"error":type(e).__name__,"message":str(e)})
        except CapacityError as e:self.json(413,{"error":type(e).__name__,"message":str(e)})
        except (ContractError,ArchiveError,StoreError,ValueError) as e:
            if isinstance(e,CorruptStore):self.json(500,{"error":"CorruptStore","message":"Stored evidence failed verification"})
            else:self.json(400,{"error":type(e).__name__,"message":str(e)})
        except (TimeoutError,BrokenPipeError,ConnectionResetError):self.close_connection=True
        except (OSError,sqlite3.Error):self.json(500,{"error":"LocalError","message":"Local workshop storage or asset error"})
    def do_GET(self):self.run_request()
    def do_POST(self):self.run_request(True)

def main(argv=None):
    p=argparse.ArgumentParser(description="Local fictional planning workshop")
    p.add_argument("database");p.add_argument("workspace")
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args(argv)
    with WorkshopServer(Store(a.database),a.workspace,a.port) as server:
        print(server.origin,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=="__main__":main()
