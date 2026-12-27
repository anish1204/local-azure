"""Dashboard data, resource catalog and global search across every local service."""
import json
from fastapi import APIRouter
from db.database import M
from backend.services import cosmos_engine as ce, eventhub_engine as eh, lakehouse_engine as lh, mongo_engine as me, resources as rs

router = APIRouter(prefix="/api", tags=["dashboard"])

RUN_COLS = ("id", "pipeline", "trigger", "status", "started", "ended", "log")

SERVICES = (
    ("rg", "Resource Groups", "Logical containers for every local resource", "rg"),
    ("blob", "Blob Storage", "Raw and curated object storage", "storage"),
    ("pipeline", "Data Factory", "Copy, SQL and notebook pipelines", "factory"),
    ("notebook", "Databricks", "SQL and Python notebooks over the lake", "databricks"),
    ("table", "SQL Lake", "DuckDB analytics tables", "sql"),
    ("cosmos", "Cosmos DB", "NoSQL document database with SQL queries", "cosmos"),
    ("mongo", "MongoDB", "Document collections with MongoDB-style queries", "mongo"),
    ("eventhub", "Event Hubs", "Streaming ingestion with namespaces, hubs and events", "eventhubs"),
    ("lakehouse", "Lakehouse", "Files, managed tables, shortcuts and a SQL endpoint", "lakehouse"),
    ("monitor", "Monitor", "Pipeline runs, status and logs", "monitor"),
)


def _runs(limit=100):
    return [dict(zip(RUN_COLS, r)) for r in M("select * from runs order by id desc limit ?", (limit,))]


@router.get("/overview")
def overview():
    groups = rs.all_groups()
    catalog = rs.catalog()
    runs = _runs()
    counts = {k: sum(1 for r in catalog if r["kind"] == k and not r.get("missing")) for k in rs.KINDS}
    counts["rg"] = len(groups)
    counts["cosmos"] = M("select count(*) from cosmos_items")[0][0]
    counts["mongo"] = M("select count(*) from mongo_documents")[0][0]
    counts["eventhub"] = M("select count(*) from eventhub_events")[0][0]
    counts["lakehouse"] = M("select count(*) from lakehouses")[0][0]
    counts["monitor"] = len(runs)
    succeeded = sum(1 for r in runs if r["status"] == "Succeeded")
    return {
        "services": [{"key": k, "name": n, "description": d, "count": counts[k], "view": v}
                     for k, n, d, v in SERVICES],
        "totals": {
            "groups": len(groups),
            "resources": len(catalog),
            "assigned": sum(1 for r in catalog if r["rg"] and not r.get("missing")),
            "unassigned": sum(1 for r in catalog if not r["rg"]),
            "runs": len(runs),
            "success_rate": round(100 * succeeded / len(runs), 1) if runs else 0,
        },
        "recent_runs": runs[:6],
        "groups": groups,
    }


@router.get("/catalog")
def catalog():
    return rs.catalog()


@router.get("/search")
def search(q: str = ""):
    term = q.strip().lower()
    if not term:
        return {"q": q, "total": 0, "results": []}
    results = []

    for group in rs.all_groups():
        haystack = " ".join([group["name"], group["location"], group["description"]]
                            + list(group["tags"].values())).lower()
        if term in haystack:
            results.append({"kind": "resource group", "name": group["name"],
                            "detail": f"{group['count']} resources · {group['location']}",
                            "view": "rg", "ref": group["name"]})

    for item in rs.catalog():
        if term in item["name"].lower() or term in item["kind"].lower():
            results.append({"kind": item["kind"], "name": item["name"],
                            "detail": ("in " + item["rg"]) if item["rg"] else "unassigned",
                            "view": item["view"], "ref": item["name"]})

    for name, spec in M("select name,spec from pipelines"):
        if term in spec.lower():
            results.append({"kind": "pipeline definition", "name": name, "detail": "specification match",
                            "view": "factory", "ref": name})

    for name, spec in M("select name,spec from notebooks"):
        if term in spec.lower():
            results.append({"kind": "notebook code", "name": name, "detail": "cell match",
                            "view": "databricks", "ref": name})

    for db, container in M("select db,name from cosmos_containers"):
        hits = [d for d in ce.list_items(db, container) if term in json.dumps(d).lower()]
        if hits:
            ref = db + "/" + container
            results.append({"kind": "cosmos items", "name": ref, "detail": str(len(hits)) + " matching items",
                            "view": "cosmos", "ref": ref})

    for db, collection in M("select db,name from mongo_collections"):
        hits = [d for d in me.all_documents(db, collection) if term in json.dumps(d).lower()]
        if hits:
            ref = db + "/" + collection
            results.append({"kind": "mongo documents", "name": ref, "detail": str(len(hits)) + " matching documents",
                            "view": "mongo", "ref": ref})

    for hit in lh.search(term):
        results.append({"kind": hit["detail"], "name": hit["name"],
                        "detail": "in " + hit["ref"], "view": hit["view"], "ref": hit["ref"]})

    for ns, hub in M("select ns,name from eventhubs"):
        if term in ns.lower() or term in hub.lower() or "eventhub".startswith(term):
            ref = ns + "/" + hub
            results.append({"kind": "event hub", "name": ref, "detail": "namespace " + ns,
                            "view": "eventhubs", "ref": ref})
    for eid, ns, hub, body in M("select id,ns,eventhub,body from eventhub_events order by enqueued_at desc limit 500"):
        if term in body.lower() or term in eid.lower():
            ref = ns + "/" + hub
            results.append({"kind": "event", "name": ref + " / " + eid[:8], "detail": "event body match",
                            "view": "eventhubs", "ref": ref})
            if len(results) >= 40:
                break

    for run in _runs(200):
        if term in run["pipeline"].lower() or term in run["status"].lower() or term in run["log"].lower():
            results.append({"kind": "run", "name": f"#{run['id']} {run['pipeline']}",
                            "detail": run["status"], "view": "monitor", "ref": str(run["id"])})

    return {"q": q, "total": len(results), "results": results[:40]}
