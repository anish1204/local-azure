"""Local Lakehouse service: Files, managed tables, shortcuts and a SQL analytics endpoint."""
import re, shutil, time
from db.database import LAKEHOUSE, L, M, lake, run_sql

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


def _name(value):
    value = str(value or "").strip()
    if not NAME.match(value):
        raise ValueError("name must start with a letter and contain only letters, numbers, - or _")
    return value


def _ident(value):
    return '"' + _name(value).replace('"', '""') + '"'


def _schema(name):
    return _ident(name)


def _root(name):
    return LAKEHOUSE.resolve() / _name(name)


def fpath(name, rel=""):
    root = (_root(name) / "Files").resolve()
    target = (root / str(rel or "")).resolve()
    if target != root and root not in target.parents:
        raise ValueError("path must stay inside the lakehouse Files area")
    return target


def require(name):
    name = _name(name)
    if not M("select 1 from lakehouses where name=?", (name,)):
        raise LookupError("lakehouse not found")
    return name


def detail(name):
    name = require(name)
    row = M("select name,description,location,created_at from lakehouses where name=?", (name,))[0]
    files = sum(1 for p in fpath(name).rglob("*") if p.is_file())
    tables = M("select count(*) from lakehouse_tables where lakehouse=?", (name,))[0][0]
    shortcuts = M("select count(*) from lakehouse_shortcuts where lakehouse=?", (name,))[0][0]
    return {"name": row[0], "description": row[1], "location": row[2], "created_at": row[3],
            "files": files, "tables": tables, "shortcuts": shortcuts}


def list_lakehouses():
    return [detail(r[0]) for r in M("select name from lakehouses order by name")]


def create(name, description="", location="local"):
    name = _name(name)
    if M("select 1 from lakehouses where name=?", (name,)):
        raise ValueError("lakehouse already exists")
    root = _root(name)
    (root / "Files").mkdir(parents=True, exist_ok=True)
    (root / "Tables").mkdir(parents=True, exist_ok=True)
    try:
        run_sql(f"create schema if not exists {_schema(name)}")
        M("insert into lakehouses(name,description,location,created_at) values(?,?,?,?)",
          (name, str(description or ""), str(location or "local"), time.time()))
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return detail(name)


def remove(name):
    name = require(name)
    run_sql(f"drop schema if exists {_schema(name)} cascade")
    shutil.rmtree(_root(name), ignore_errors=True)
    M("delete from lakehouses where name=?", (name,))
    return {"ok": True}


def files(name, prefix=""):
    name = require(name)
    base = fpath(name, prefix)
    if not base.is_dir():
        raise ValueError("path is not a folder")
    out = []
    for p in sorted(base.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
        rel = p.relative_to(fpath(name)).as_posix()
        if p.is_dir():
            out.append({"path": rel, "name": p.name, "type": "folder", "size": 0,
                        "modified": p.stat().st_mtime})
        elif p.is_file():
            out.append({"path": rel, "name": p.name, "type": "file", "size": p.stat().st_size,
                        "modified": p.stat().st_mtime})
    return out


def new_folder(name, path):
    name = require(name)
    target = fpath(name, path)
    if target.is_file():
        raise ValueError("a file with that name already exists")
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": str(path)}


def save_file(name, path, data):
    name = require(name)
    target = fpath(name, path)
    if target.is_dir():
        raise ValueError("path is a folder")
    if not target.parent.is_dir():
        target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as out:
        shutil.copyfileobj(data, out)
    return {"ok": True, "path": str(path), "size": target.stat().st_size}


def download_file(name, path):
    name = require(name)
    target = fpath(name, path)
    if not target.is_file():
        raise LookupError("file not found")
    return target


def delete_file(name, path):
    name = require(name)
    target = fpath(name, path)
    if target.is_dir():
        if any(target.iterdir()):
            raise ValueError("folder is not empty")
        target.rmdir()
    else:
        target.unlink(missing_ok=True)
    return {"ok": True}


def tables(name):
    name = require(name)
    rows = M("select name,source_file,created_at from lakehouse_tables where lakehouse=? order by name", (name,))
    out = []
    for table, source, created in rows:
        try:
            count = run_sql(f"select count(*) from {_schema(name)}.{_ident(table)}")["rows"][0][0]
        except Exception:
            count = 0
        out.append({"name": table, "source_file": source, "created_at": created, "rows": count})
    return out


def table_schema(name, table):
    name = require(name)
    r = run_sql(f"describe {_schema(name)}.{_ident(table)}")
    return [dict(zip(r["cols"], row)) for row in r["rows"]]


def preview(name, table, limit=50):
    name = require(name)
    limit = max(1, min(int(limit), 1000))
    return run_sql(f"select * from {_schema(name)}.{_ident(table)} limit {limit}")


def _reader(path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return "read_csv_auto"
    if suffix in (".json", ".jsonl", ".ndjson"):
        return "read_json_auto"
    if suffix == ".parquet":
        return "read_parquet"
    raise ValueError("supported files are .csv, .json, .jsonl and .parquet")


def load_table(name, table, source_file):
    name = require(name)
    table = _name(table)
    source = fpath(name, source_file)
    if not source.is_file():
        raise LookupError("source file not found")
    literal = str(source).replace("'", "''")
    run_sql(f"create or replace table {_schema(name)}.{_ident(table)} as "
            f"select * from {_reader(source)}('{literal}')")
    M("insert into lakehouse_tables(lakehouse,name,source_file,created_at) values(?,?,?,?) "
      "on conflict(lakehouse,name) do update set source_file=excluded.source_file, created_at=excluded.created_at",
      (name, table, str(source_file), time.time()))
    return {"ok": True, "name": table, "source_file": str(source_file)}


def drop_table(name, table):
    name = require(name)
    run_sql(f"drop table if exists {_schema(name)}.{_ident(table)}")
    M("delete from lakehouse_tables where lakehouse=? and name=?", (name, table))
    return {"ok": True}


def query(name, sql):
    name = require(name)
    with L:
        try:
            lake.execute(f"use {_schema(name)}")
            result = lake.execute(str(sql or ""))
            if not result.description:
                return {"cols": [], "rows": []}
            cols = [d[0] for d in result.description]
            rows = [[v if isinstance(v, (int, float, str, type(None))) else str(v) for v in row]
                    for row in result.fetchall()]
            return {"cols": cols, "rows": rows}
        except ValueError:
            raise
        except Exception as e:
            raise ValueError("SQL error: " + str(e))
        finally:
            lake.execute("use main")


def shortcuts(name):
    name = require(name)
    return [dict(zip(("name", "target", "created_at"), r)) for r in
            M("select name,target,created_at from lakehouse_shortcuts where lakehouse=? order by name", (name,))]


def add_shortcut(name, shortcut, target):
    name = require(name)
    shortcut = _name(shortcut)
    target = str(target or "").strip()
    if not target:
        raise ValueError("shortcut target is required")
    M("insert into lakehouse_shortcuts(lakehouse,name,target,created_at) values(?,?,?,?)",
      (name, shortcut, target, time.time()))
    return {"ok": True, "name": shortcut, "target": target}


def drop_shortcut(name, shortcut):
    name = require(name)
    M("delete from lakehouse_shortcuts where lakehouse=? and name=?", (name, shortcut))
    return {"ok": True}


def names():
    return [r[0] for r in M("select name from lakehouses order by name")]


def search(term):
    out = []
    for lakehouse in list_lakehouses():
        name = lakehouse["name"]
        hay = " ".join([name, lakehouse["description"], lakehouse["location"]]).lower()
        if term in hay:
            out.append({"name": name, "detail": "lakehouse overview", "view": "lakehouse", "ref": name})
            continue
        for table in tables(name):
            if term in table["name"].lower() or term in (table["source_file"] or "").lower():
                out.append({"name": name + "/" + table["name"], "detail": "lakehouse table",
                            "view": "lakehouse", "ref": name})
                break
        for sc in shortcuts(name):
            if term in sc["name"].lower() or term in sc["target"].lower():
                out.append({"name": name + "/" + sc["name"], "detail": "lakehouse shortcut",
                            "view": "lakehouse", "ref": name})
                break
        for p in fpath(name).rglob("*"):
            if p.is_file() and term in p.relative_to(fpath(name)).as_posix().lower():
                out.append({"name": name + "/" + p.relative_to(fpath(name)).as_posix(),
                            "detail": "lakehouse file", "view": "lakehouse", "ref": name})
                break
    return out
