import copy,unittest
from pathwitness.fixtures import demo
from pathwitness.model import catalog,context,digest,ContractError
from pathwitness.revisions import catalog_diff,preview_migration,compare
from pathwitness.checker import check

class Revisions(unittest.TestCase):
    def changed(self,cat,ctx,mutate):
        n=copy.deepcopy(cat);mutate(n);n=catalog(n)
        y=copy.deepcopy(ctx);y["catalog_revision"]=digest(n)
        return n,y
    def test_same_revision_diff_empty_even_after_reordering(self):
        c,x,w=demo();n=copy.deepcopy(c);n["courses"].reverse();n["requirements"].reverse()
        d=catalog_diff(c,n)
        self.assertEqual(d["before"],d["after"])
        self.assertFalse(d["catalog_fields"])
        self.assertFalse(any(d["courses"].values()))
        self.assertFalse(any(d["requirements"].values()))
        self.assertEqual(preview_migration(c,x,n)["proposed_context"],x)
    def test_replay_remains_hypothetical_and_alternate_exists(self):
        c,x,w=demo()
        n,y=self.changed(c,x,lambda q:next(v for v in q["courses"] if v["id"]=="Writing").__setitem__("offered",[2,3]))
        r=compare(c,x,w,n,y)
        self.assertEqual(r["before_check"]["status"],"feasible")
        self.assertEqual(r["original_on_new_check"]["issues"],[{"code":"stale-witness-identity"}])
        self.assertEqual(r["replay"]["label"],"hypothetical-same-choices")
        self.assertEqual(r["replay"]["check"]["status"],"invalid")
        self.assertIn("course-not-offered",{v["code"] for v in r["replay"]["check"]["issues"]})
        self.assertEqual(r["search_status_change"],["feasible","feasible"])
        self.assertFalse(r["context_changed_beyond_revision"])
    def test_removed_course_context_and_new_cap_need_explicit_resolution(self):
        c,x,w=demo()
        n=copy.deepcopy(c)
        n["courses"]=[v for v in n["courses"] if v["id"]!="Foundations"]
        next(v for v in n["courses"] if v["id"]=="Design")["prerequisites"]=[{"id":"foundation","any_of":["Bridge"]}]
        n["term_count"]=4
        m=preview_migration(c,x,n)
        self.assertEqual(m["status"],"needs-review")
        self.assertIsNone(m["proposed_context"])
        self.assertEqual({v["code"] for v in m["blockers"]},{"removed-context-course","new-term-cap-required"})
    def test_shorten_requires_lock_resolution(self):
        c,x,w=demo();x["locked"]=[{"course":"Studio","term":3}]
        n=copy.deepcopy(c);n["term_count"]=2
        for course in n["courses"]:
            for field in ("offered","unknown"):
                course[field]=[t for t in course[field] if t<=2]
        m=preview_migration(c,x,n)
        self.assertIsNone(m["proposed_context"])
        self.assertIn("lock-outside-new-horizon",{v["code"] for v in m["blockers"]})
        self.assertIn("term-cap-removed-with-horizon",{v["code"] for v in m["notices"]})
    def test_old_substitution_is_stale_and_reactivation_blocked(self):
        c,x,w=demo()
        x["substitutions"]=[{"id":"Override","catalog_revision":digest(c),"course":"Analysis",
            "requirement":"Reflection","valid_through_term":3,"status":"approved"}]
        n,y=self.changed(c,x,lambda q:q.__setitem__("name","Next"))
        p=preview_migration(c,x,n)
        self.assertEqual(p["proposed_context"]["substitutions"],x["substitutions"])
        self.assertEqual(p["notices"][0]["code"],"substitution-retained-as-stale")
        p2=preview_migration(n,p["proposed_context"],c)
        self.assertEqual(p2["blockers"][0]["code"],"historical-substitution-matches-target")
        self.assertIsNone(p2["proposed_context"])
    def test_explicit_context_and_reissued_records_are_visible(self):
        c,x,w=demo()
        x["substitutions"]=[{"id":"Override","catalog_revision":digest(c),"course":"Analysis",
            "requirement":"Reflection","valid_through_term":3,"status":"approved"}]
        w["context_id"]=digest(context(x,c))
        n,y=self.changed(c,x,lambda q:q.__setitem__("name","Updated"))
        y["substitutions"][0]["catalog_revision"]=digest(n)
        y["term_caps"][0]=0
        r=compare(c,x,w,n,y)
        self.assertEqual(r["reissued_substitution_ids"],["Override"])
        self.assertTrue(r["context_changed_beyond_revision"])
        self.assertEqual(r["context_changes"][0]["field"],"term_caps")
    def test_budget_and_stale_inputs(self):
        c,x,w=demo();n,y=self.changed(c,x,lambda q:q.__setitem__("name","New"))
        r=compare(c,x,w,n,y,1)
        self.assertEqual(r["search_status_change"],["unknown","unknown"])
        w["context_id"]="0"*64
        with self.assertRaises(ContractError):compare(c,x,w,n,y)
    def test_catalog_change_can_make_closed_model_infeasible(self):
        c,x,w=demo()
        n,y=self.changed(c,x,lambda q:next(v for v in q["courses"] if v["id"]=="Studio").__setitem__("offered",[]))
        r=compare(c,x,w,n,y)
        self.assertEqual(r["search_status_change"],["feasible","infeasible"])
        self.assertTrue(r["after_search"]["exhausted"])
        self.assertFalse(r["context_changed_beyond_revision"])
if __name__=="__main__":unittest.main()
