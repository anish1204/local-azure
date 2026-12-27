"""DB layer: SQLite = metadata (pipelines, notebooks, runs). DuckDB = data lake / 'Databricks' engine."""
import sqlite3, threading
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BLOB = DATA / "blob"
LAKEHOUSE = DATA / "lakehouse"
BLOB.mkdir(parents=True, exist_ok=True)
LAKEHOUSE.mkdir(parents=True, exist_ok=True)

L = threading.RLock()
meta = sqlite3.connect(DATA / "meta.db", check_same_thread=False)
meta.execute("PRAGMA foreign_keys=ON")
meta.executescript((Path(__file__).parent / "schema.sql").read_text())
if "locked" not in {r[1] for r in meta.execute("PRAGMA table_info(resource_groups)")}:
    meta.execute("alter table resource_groups add column locked integer not null default 0")
    meta.commit()
# ensure Event Hubs tables exist for existing databases
for stmt in [s.strip() for s in (Path(__file__).parent / "schema.sql").read_text().split(';') if 'eventhub' in s.lower() and s.strip()]:
    meta.execute(stmt)
meta.commit()
lake = duckdb.connect(str(DATA / "lake.duckdb"))


def M(sql, args=()):
    with L:
        r = meta.execute(sql, args).fetchall()
        meta.commit()
        return r


def run_sql(q, args=None):
    with L:
        r = lake.execute(q, args or [])
        if not r.description:
            return {"cols": [], "rows": []}
        cols = [d[0] for d in r.description]
        rows = [[v if isinstance(v, (int, float, str, type(None))) else str(v) for v in row]
                for row in r.fetchall()]
    return {"cols": cols, "rows": rows}


def run_df(q):
    with L:
        return lake.execute(q).df()
