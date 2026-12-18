"""Data Factory-style engine: activities (copy / sql / notebook) run in order, runs are logged."""
import json, shutil, time
from db.database import L, M, lake, run_sql
from backend.services.notebook_engine import run_notebook
from backend.services.storage import bpath


def act_copy(a):
    s, k = a["source"], a["sink"]
    if k.startswith("table:"):
        t = k[6:]
        if not t.isidentifier():
            raise ValueError("bad table name")
        with L:
            lake.execute(f"create or replace table {t} as select * from read_csv_auto('{bpath(s)}')")
        return f"loaded {s} -> table {t}"
    d = bpath(k)
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(bpath(s), d)
    return f"copied {s} -> {k}"


ACTIVITIES = {
    "copy": act_copy,
    "sql": lambda a: f"{len(run_sql(a['query'])['rows'])} rows returned",
    "notebook": lambda a: run_notebook(a["notebook"]),
}


def run_pipeline(name, trigger="manual"):
    r = M("select spec from pipelines where name=?", (name,))
    if not r:
        raise LookupError("pipeline not found")
    t0, log, status = time.time(), [], "Succeeded"
    for a in json.loads(r[0][0])["activities"]:
        try:
            log.append(f"OK   {a['name']}: {ACTIVITIES[a['type']](a)}")
        except Exception as e:
            log.append(f"FAIL {a['name']}: {e}")
            status = "Failed"
            break
    M("insert into runs(pipeline,trigger,status,started,ended,log) values(?,?,?,?,?,?)",
      (name, trigger, status, t0, time.time(), "\n".join(log)))
    return {"status": status, "log": log}
