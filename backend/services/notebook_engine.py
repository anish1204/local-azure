"""Databricks-style notebooks: SQL + Python cells running on DuckDB."""
import contextlib, io, json
from db.database import BLOB, M, run_df, run_sql


def run_notebook(name):
    r = M("select spec from notebooks where name=?", (name,))
    if not r:
        raise LookupError(f"notebook '{name}' not found")
    g = {"sql": run_sql, "df": run_df, "BLOB": str(BLOB)}
    out = []
    for i, c in enumerate(json.loads(r[0][0])["cells"], 1):
        if c["type"] == "sql":
            res = run_sql(c["code"])
            out.append(f"[cell {i} sql] {len(res['rows'])} rows")
        else:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(c["code"], g)
            out.append(f"[cell {i} python]\n{buf.getvalue().rstrip()}")
    return "\n".join(out)
