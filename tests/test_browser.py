"""Opt-in native Chromium tests against isolated local synthetic applications."""
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import json
import os
import tempfile
import threading
import unittest
from pathwitness.archive import verify_archive
from pathwitness.__main__ import demo_request
from pathwitness.server import WorkshopServer
from pathwitness.store import Store


@unittest.skipUnless(os.environ.get("PW_BROWSER") == "1", "set PW_BROWSER=1 for real Chromium")
class BrowserJourneys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        try:
            binary = os.environ.get("PW_CHROMIUM")
            cls.browser = cls.pw.chromium.launch(headless=True, **({"executable_path":binary} if binary else {}))
        except Exception:
            cls.pw.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        try: cls.browser.close()
        finally: cls.pw.stop()

    def start(self, srv):
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        def stop():
            srv.shutdown(); srv.server_close(); worker.join(5)
        self.addCleanup(stop)
        return f"http://127.0.0.1:{srv.server_port}"

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"demo.db"
        self.store=Store.initialize(self.db);self.store.create("Workshop")
        self.base=self.start(WorkshopServer(self.store,"Workshop",0))
        self.context=self.browser.new_context(accept_downloads=True)
        self.addCleanup(self.context.close)
        self.errors=[]
        self.p=self.page()

    def page(self, url=None):
        p=self.context.new_page()
        p.on("pageerror",lambda error:self.errors.append(str(error)))
        p.goto(url or self.base)
        if url is None:self.status("Workshop ready.",p)
        return p

    def status(self,msg,p=None):
        (p or self.p).locator("#status").filter(has_text=msg).wait_for(timeout=10000)

    def click(self,id_,p=None):
        (p or self.p).locator("#"+id_).click()

    def preview(self,p=None):
        self.click("prepare",p);self.status("Preview ready. Nothing saved.",p)
        self.assertEqual((p or self.p).locator("#result").get_attribute("data-kind"),"preview")

    def save(self,p=None):
        self.click("save",p);self.status("Review saved. No academic action performed.",p)
        (p or self.p).locator("#prepare:enabled").wait_for()

    def focus(self,p,id_):
        self.assertEqual(p.evaluate("document.activeElement.id"),id_)

    def fit(self,p,width):
        p.set_viewport_size({"width":width,"height":900})
        actual=p.evaluate("document.documentElement.scrollWidth")
        if actual>width+1:
            diagnostics=p.evaluate("""w=>[...document.querySelectorAll('body *')].filter(e=>!e.closest('.table-scroll,pre'))
              .map(e=>({name:e.tagName,id:e.id,cls:String(e.className),right:e.getBoundingClientRect().right}))
              .filter(e=>e.right>w+1).sort((a,b)=>b.right-a.right).slice(0,12)""",width)
            self.fail(f"document width {actual} exceeds viewport {width}: {diagnostics}")

    def assert_restored(self,p):
        p.locator("#prepare").wait_for()
        self.assertTrue(p.locator("#prepare").is_enabled())

    def test_keyboard_preview_selection_invalidation_and_saved_receipt(self):
        p=self.p
        p.keyboard.press("Tab")
        self.assertEqual(p.evaluate("document.activeElement.textContent"),"Skip to review")
        p.keyboard.press("Enter");self.focus(p,"main")
        self.preview();self.focus(p,"prepare")
        self.assertEqual(self.store.head("Workshop")["generation"],0)
        self.assertIn("feasible",p.locator(".verdict").get_attribute("class"))
        p.locator("#budget").select_option("1")
        self.assertTrue(p.locator("#save").is_disabled())
        self.assertEqual(p.locator(".verdict").count(),0)
        self.assertIn("Selection changed",p.locator("#result").inner_text())
        self.preview();self.assertIn("unknown",p.locator(".verdict").get_attribute("class"))
        self.save();self.focus(p,"prepare")
        self.assertEqual(p.locator("#result").get_attribute("data-kind"),"saved")
        self.assertEqual(self.store.head("Workshop")["generation"],1)
        self.assertTrue(p.locator("#save").is_disabled())
        p.locator("#story").select_option("invalid")
        self.assertEqual(p.locator(".verdict").count(),0)
        self.assertTrue(p.locator("#save").is_disabled())
        self.assertFalse(self.errors)

    def test_portable_prefix_capacity_is_not_ambiguous_save(self):
        for i in range(2):
            r=demo_request(self.store,"Workshop","High"+str(i),"baseline",1_000_000)
            self.store.commit(r,self.store.preview(r)["preview_id"])
        p=self.p;self.click("refresh");self.status("Workspace refreshed. Preview again.")
        self.assertEqual(p.locator("#generation").inner_text(),"2")
        self.preview();self.click("save");self.status("Verified prefix replay budget would be exceeded")
        p.locator("#prepare:enabled").wait_for()
        self.assertEqual(p.locator("#result").get_attribute("data-kind"),"unsaved")
        self.assertIn("Not saved — workspace capacity limit",p.locator("#result").inner_text())
        self.assertTrue(p.locator("#save").is_disabled());self.focus(p,"prepare")
        self.assertEqual(p.locator("#generation").inner_text(),"2")
        rid=self.store.head("Workshop")["head"]
        with p.expect_download() as download:
            p.locator("a[href='/api/export?id="+rid+"']").click()
        self.assertEqual(verify_archive(Path(download.value.path()).read_bytes(),rid)["records"],2)
        p.locator("#story").select_option("invalid");self.preview();self.save()
        self.assertEqual(self.store.head("Workshop")["generation"],3)
        self.assertFalse(self.errors)
    def test_two_tabs_reject_stale_save_and_explicit_repreview(self):
        p=self.p;self.preview()
        other=self.page();other.locator("#story").select_option("conditional");self.preview(other);self.save(other)
        self.click("save");self.status("Review conflicts with saved state")
        p.locator("#prepare:enabled").wait_for()
        self.assertEqual(p.locator("#result").get_attribute("data-kind"),"stale")
        self.assertIn("Stale preview — not current evidence",p.locator("#result").inner_text())
        self.assertTrue(p.locator("#save").is_disabled())
        self.assertEqual(self.store.head("Workshop")["generation"],1)
        self.assertEqual(p.locator("#generation").inner_text(),"1")
        self.preview();self.assertNotIn("Stale preview",p.locator("#result").inner_text())
        self.save();self.assertEqual(self.store.head("Workshop")["generation"],2)
        self.assertFalse(self.errors)

    def test_commit_response_loss_recovers_same_receipt(self):
        p=self.p;self.preview()
        requests=[]
        def drop_after_commit(route):
            requests.append(route.request.post_data)
            response=route.fetch()
            self.assertEqual(response.status,200)
            route.abort()
        p.route("**/api/commit",drop_after_commit)
        self.click("save");self.status("Save outcome unconfirmed")
        p.locator("#save:enabled").wait_for()
        self.assertEqual(self.store.head("Workshop")["generation"],1)
        original=self.store.head("Workshop")["head"]
        p.unroute("**/api/commit",drop_after_commit)
        def inspect_retry(route):
            requests.append(route.request.post_data);route.continue_()
        p.route("**/api/commit",inspect_retry)
        self.click("save");self.status("Original receipt recovered; no duplicate.")
        p.locator("#prepare:enabled").wait_for()
        self.assertEqual(len(requests),2);self.assertEqual(requests[0],requests[1])
        self.assertEqual(self.store.head("Workshop")["head"],original)
        self.assertEqual(self.store.head("Workshop")["generation"],1)
        self.assertFalse(self.errors)

    def test_user_moving_focus_during_preview_is_respected_and_layout_fits(self):
        p=self.p
        def hold(route):
            p.locator(".skip").focus()
            route.continue_()
        p.route("**/api/preview",hold)
        self.preview();self.assertEqual(p.evaluate("document.activeElement.textContent"),"Skip to review")
        p.unroute("**/api/preview",hold)
        self.save()
        for w in (320,390,768,1280):self.fit(p,w)
        p.locator("#story").select_option("revision")
        self.preview()
        p.get_by_text("Catalog changes and migration",exact=True).click()
        for w in (320,390,768,1280):self.fit(p,w)
        self.assertFalse(self.errors)

    def test_history_pagination_exact_download_and_refresh(self):
        p=self.p
        for i in range(10):
            req=demo_request(self.store,"Workshop","Fixture"+str(i),"baseline",10000)
            r=self.store.preview(req);self.store.commit(req,r["preview_id"])
        self.click("refresh");self.status("Workspace refreshed.")
        self.assertEqual(p.locator("#history button").count(),8)
        self.click("more");p.locator("#history button").nth(9).wait_for()
        p.locator("#newest:enabled").wait_for()
        self.assertEqual(p.locator("#history button").count(),10)
        self.assertTrue(p.locator("#more").is_hidden());self.focus(p,"newest")
        last=p.locator("#history button").last;rid=last.get_attribute("id").removeprefix("receipt-")
        last.click();self.status("Viewing an immutable review.")
        p.locator("#prepare:enabled").wait_for()
        self.focus(p,"receipt-"+rid)
        self.assertIn(rid,p.locator("#result").inner_text())
        self.assertTrue(p.locator("#save").is_disabled())
        with p.expect_download() as h:p.locator("#history a").last.click()
        raw=Path(h.value.path()).read_bytes()
        self.assertEqual(verify_archive(raw,rid)["head"],rid)
        self.assertEqual(json.loads(raw)["records"][0]["receipt_id"],rid)
        self.assertEqual(self.store.head("Workshop")["generation"],10)
        self.assertFalse(self.errors)

    def test_static_all_transitions_and_exact_archives(self):
        root=Path(__file__).resolve().parents[1]/"demo"
        data=json.loads((root/"data.mjs").read_text().split("export const demo=",1)[1].strip().removesuffix(";"))
        manifest=json.loads((root/"manifest.json").read_text())
        base=self.start(HTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root))))
        p=self.page(base)
        p.locator("#scene option").first.wait_for(state="attached",timeout=10000)
        p.keyboard.press("Tab");self.assertEqual(p.evaluate("document.activeElement.textContent"),"Skip to review")
        p.keyboard.press("Enter");self.focus(p,"main")
        seen_packs=set();edges=states=0
        for sid,scene in data["scenes"].items():
            p.locator("#scene").select_option(sid);key=scene["start"]
            while True:
                state=scene["states"][key];states+=1
                self.assertEqual(p.locator("#generation").inner_text(),str(state["head"]["generation"]))
                self.assertEqual(p.locator("#status").inner_text(),state["message"])
                if state["preview"]:self.assertIn(" "+state["preview"]["status"],p.locator(".verdict").get_attribute("class"))
                if state["action"] in ("stale-rejected","intervening-commit"):
                    self.assertIn("not current evidence",p.locator("#result").inner_text())
                self.fit(p,320)
                for i,r in enumerate(state["history"]):
                    if r["path"] in seen_packs:continue
                    with p.expect_download() as h:p.locator("#history a").nth(i).click()
                    raw=Path(h.value.path()).read_bytes();self.assertEqual(raw,(root/r["path"]).read_bytes())
                    self.assertEqual(verify_archive(raw,r["id"])["head"],r["id"]);seen_packs.add(r["path"])
                if not state["next"]:break
                step=state["next"][0];p.get_by_role("button",name=step["label"],exact=True).click()
                self.focus(p,"status");key=step["to"];edges+=1
            for w in (390,768,1280):self.fit(p,w)
            self.click("reset",p);self.assertEqual(p.locator("#generation").inner_text(),"0")
        self.assertEqual((states,edges,len(seen_packs)),(manifest["states"],manifest["transitions"],manifest["packs"]))
        self.assertFalse(self.errors)
