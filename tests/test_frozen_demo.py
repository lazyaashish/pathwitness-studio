import hashlib
import json
from pathlib import Path
import unittest
from tools.freeze_demo import generate,ROOT
from pathwitness.archive import verify_archive

class FrozenDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files,cls.manifest=generate()
    def test_exact_regeneration(self):
        for name,data in self.files.items():
            self.assertEqual((ROOT/"demo"/name).read_bytes(),data,name)
        self.assertEqual({p.relative_to(ROOT/"demo").as_posix() for p in (ROOT/"demo/packs").glob("*.json")},{k for k in self.files if k.startswith("packs/")})
    def test_manifest_and_all_anchored_archives(self):
        for name,entry in self.manifest["files"].items():
            raw=self.files[name]
            self.assertEqual(entry,{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()})
            if name.startswith("packs/"):
                a=json.loads(raw)
                verified=verify_archive(raw,a["head"])
                self.assertEqual(verified["head"],a["head"])
                self.assertEqual(len(a["records"]),int(name.rsplit("-",1)[1].split(".")[0]))
    def test_static_server_assets_and_download(self):
        import http.server
        import threading
        import urllib.request
        from functools import partial
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(ROOT/"demo"))) as s:
            worker=threading.Thread(target=s.serve_forever,daemon=True);worker.start()
            try:
                base=f"http://127.0.0.1:{s.server_port}/"
                for name in ("index.html","replay.mjs","steps.mjs","data.mjs","render.mjs","view.mjs","style.css","manifest.json","packs/revision-2.json"):
                    with urllib.request.urlopen(base+name,timeout=5) as r:
                        self.assertEqual(r.status,200)
                        self.assertEqual(r.read(),(ROOT/"demo"/name).read_bytes())
                with urllib.request.urlopen(base+"packs/revision-2.json",timeout=5) as r:
                    raw=r.read();p=json.loads(raw);self.assertEqual(verify_archive(raw,p["head"])["head"],p["head"])
            finally:
                s.shutdown();worker.join(5)
