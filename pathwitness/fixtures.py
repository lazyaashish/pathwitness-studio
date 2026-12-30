"""Fictional course names, no real institutions, student records or policies."""
from .model import catalog,revision,context,digest

def demo():
    raw={"format":"pathwitness-catalog-v1","name":"Fictional_Workshop","term_count":3,
         "courses":[{"id":k,"credits":3,"offered":o,"unknown":u,"prerequisites":p} for k,o,u,p in [
         ("Foundations",[1],[],[]),("Design",[2],[],[{"id":"foundation","any_of":["Foundations","Bridge"]}]),
         ("Bridge",[1,2],[],[]),("Studio",[3],[],[{"id":"design","any_of":["Design"]}]),
         ("Writing",[1,2,3],[],[]),("Analysis",[2,3],[],[]),("Fieldwork",[2],[3],[]) ]],
         "requirements":[{"id":"Practice","eligible":["Studio","Fieldwork"],"min_credits":3,"min_courses":1},
                         {"id":"Reflection","eligible":["Writing","Fieldwork"],"min_credits":3,"min_courses":1}],
         "mandatory":["Studio"],"min_total_credits":12}
    cat=catalog(raw)
    ctx=context({"format":"pathwitness-context-v1","catalog_revision":revision(cat),
        "completed":["Foundations"],"excluded":[],"term_caps":[3,6,6],
        "locked":[],"substitutions":[]},cat)
    plan={"format":"pathwitness-witness-v1","catalog_revision":revision(cat),"context_id":digest(ctx),
          "schedule":[{"course":"Design","term":2},{"course":"Studio","term":3},{"course":"Writing","term":1}],
          "allocations":[{"course":"Studio","requirement":"Practice"},{"course":"Writing","requirement":"Reflection"}]}
    return cat,ctx,plan
