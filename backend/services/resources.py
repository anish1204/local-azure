"""Resource Group service: maps real LocalAzure resources into logical groups."""
import json, time
from db.database import BLOB, M, run_sql
from backend.services.storage import bpath

KINDS = ("blob", "pipeline", "notebook", "table", "cosmos", "mongo", "lakehouse", "eventhub")
VIEW = {"blob": "storage", "pipeline": "factory", "notebook": "databricks", "table": "sql",
        "cosmos": "cosmos", "mongo": "mongo", "lakehouse": "lakehouse", "eventhub": "eventhubs"}


def valid_kind(kind):
    if kind not in KINDS:
        raise ValueError("kind must be one of " + ", ".join(KINDS))
    return kind


def all_names(kind):
    valid_kind(kind)
    if kind == "blob":
        return sorted(p.relative_to(BLOB).as_posix() for p in BLOB.rglob("*") if p.is_file())
    if kind == "pipeline":
        return [r[0] for r in M("select name from pipelines order by name")]
    if kind == "notebook":
        return [r[0] for r in M("select name from notebooks order by name")]
    if kind == "cosmos":
        from backend.services.cosmos_engine import container_names
        return container_names()
    if kind == "mongo":
        from backend.services.mongo_engine import collection_names
        return collection_names()
    if kind == "lakehouse":
        from backend.services.lakehouse_engine import names
        return names()
    if kind == "eventhub":
        from backend.services.eventhub_engine import eventhub_names
        return eventhub_names()
    return [r[0] for r in run_sql(
        "select table_name from information_schema.tables where table_schema='main' order by table_name")["rows"]]


def exists(kind, name):
    return name in all_names(kind)


def group_exists(name):
    return bool(M("select 1 from resource_groups where name=?", (name,)))


def require_group(name):
    if not group_exists(name):
        raise LookupError("resource group not found")


def group_row(name):
    r = M("select name,location,description,tags,created_at,locked from resource_groups where name=?", (name,))
    if not r:
        raise LookupError("resource group not found")
    return r[0]


def describe_group(row):
    name, location, description, tags, created, locked = row
    res = M("select kind,name,created_at from resources where rg=? order by kind,name", (name,))
    return {
        "name": name, "location": location, "description": description,
        "tags": json.loads(tags), "created_at": created, "locked": bool(locked),
        "count": len(res),
        "by_kind": {k: sum(1 for r in res if r[0] == k) for k in KINDS},
        "resources": [{"kind": k, "name": n, "created_at": c, "view": VIEW[k]} for k, n, c in res],
    }


def all_groups():
    return [describe_group(r) for r in
            M("select name,location,description,tags,created_at,locked from resource_groups order by name")]


def require_unlocked(name):
    if group_row(name)[5]:
        raise ValueError("resource group is locked — unlock it first")


def catalog():
    assigned = {(k, n): rg for rg, k, n in M("select rg,kind,name from resources")}
    out = []
    for kind in KINDS:
        for name in all_names(kind):
            out.append({"kind": kind, "name": name, "rg": assigned.get((kind, name)), "view": VIEW[kind]})
    for (kind, name), rg in assigned.items():
        if not exists(kind, name):
            out.append({"kind": kind, "name": name, "rg": rg, "view": VIEW[kind], "missing": True})
    return sorted(out, key=lambda r: (r["kind"], r["name"]))


def assign(rg, kind, name):
    require_group(rg)
    valid_kind(kind)
    name = str(name)
    if not name:
        raise ValueError("resource name is required")
    if not exists(kind, name):
        raise ValueError(f"{kind} resource '{name}' does not exist")
    current = M("select rg from resources where kind=? and name=?", (kind, name))
    if current:
        if current[0][0] == rg:
            return {"ok": True, "moved": False, "rg": rg, "kind": kind, "name": name}
        M("update resources set rg=? where kind=? and name=?", (rg, kind, name))
        return {"ok": True, "moved": True, "rg": rg, "kind": kind, "name": name}
    M("insert into resources(rg,kind,name,created_at) values(?,?,?,?)", (rg, kind, name, time.time()))
    return {"ok": True, "moved": False, "rg": rg, "kind": kind, "name": name}


def unassign(kind, name):
    M("delete from resources where kind=? and name=?", (kind, name))


def unassign_group(rg):
    M("delete from resources where rg=?", (rg,))


def delete(kind, name):
    valid_kind(kind)
    if kind == "blob":
        bpath(name).unlink(missing_ok=True)
    elif kind == "pipeline":
        M("delete from pipelines where name=?", (name,))
    elif kind == "notebook":
        M("delete from notebooks where name=?", (name,))
    elif kind == "table":
        if not name.isidentifier():
            raise ValueError("bad table name")
        run_sql(f'drop table if exists "{name}"')
    elif kind == "cosmos":
        from backend.services.cosmos_engine import delete_container
        db, container = name.split("/", 1)
        delete_container(db, container)
        unassign(kind, name)
        return
    elif kind == "lakehouse":
        from backend.services.lakehouse_engine import remove
        remove(name)
        unassign(kind, name)
        return
    elif kind == "eventhub":
        from backend.services.eventhub_engine import delete_eventhub
        ns, hub = name.split("/", 1)
        delete_eventhub(ns, hub)
        unassign(kind, name)
        return
    else:
        from backend.services.mongo_engine import delete_collection
        db, collection = name.split("/", 1)
        delete_collection(db, collection)
        unassign(kind, name)
        return
    unassign(kind, name)


def discover(rg, kinds=None):
    require_group(rg)
    kinds = kinds or list(KINDS)
    if not isinstance(kinds, list):
        raise ValueError("kinds must be a list")
    added = []
    for kind in kinds:
        valid_kind(kind)
        for name in all_names(kind):
            if M("select 1 from resources where kind=? and name=?", (kind, name)):
                continue
            M("insert into resources(rg,kind,name,created_at) values(?,?,?,?)", (rg, kind, name, time.time()))
            added.append({"kind": kind, "name": name})
    return {"added": added}
