"""Local Cosmos DB for NoSQL: databases, containers, items and a SQL-like query API."""
import json, re, time, uuid
from db.database import M

QUERY = re.compile(
    r"^\s*select\s+(?P<project>.+?)\s+from\s+c\b"
    r"(?:\s+where\s+(?P<where>.+?))?"
    r"(?:\s+order\s+by\s+(?P<order>.+?))?"
    r"(?:\s+limit\s+(?P<limit>\d+))?"
    r"(?:\s+offset\s+(?P<offset>\d+))?\s*$", re.I | re.S)


def list_databases():
    return [{"name": n, "created_at": c,
             "containers": M("select count(*) from cosmos_containers where db=?", (n,))[0][0]}
            for n, c in M("select name,created_at from cosmos_databases order by name")]


def require_db(db):
    if not M("select 1 from cosmos_databases where name=?", (db,)):
        raise LookupError("cosmos database not found")


def create_database(name):
    name = str(name).strip()
    if not name:
        raise ValueError("database name is required")
    if M("select 1 from cosmos_databases where name=?", (name,)):
        raise ValueError("cosmos database already exists")
    M("insert into cosmos_databases values(?,?)", (name, time.time()))
    return {"name": name, "ok": True}


def delete_database(name):
    require_db(name)
    for (container,) in M("select name from cosmos_containers where db=?", (name,)):
        M("delete from resources where kind='cosmos' and name=?", (name + "/" + container,))
    M("delete from cosmos_databases where name=?", (name,))
    return {"ok": True}


def list_containers(db):
    require_db(db)
    return [{"name": n, "partitionKey": pk, "created_at": c,
             "items": M("select count(*) from cosmos_items where db=? and container=?", (db, n))[0][0]}
            for n, pk, c in M("select name,partition_key,created_at from cosmos_containers where db=? order by name", (db,))]


def container_names():
    return [d + "/" + n for d, n in M("select db,name from cosmos_containers order by db,name")]


def require_container(db, container):
    r = M("select partition_key from cosmos_containers where db=? and name=?", (db, container))
    if not r:
        raise LookupError("cosmos container not found")
    return r[0][0]


def create_container(db, name, partition_key="/id"):
    require_db(db)
    name = str(name).strip()
    if not name:
        raise ValueError("container name is required")
    partition_key = str(partition_key or "/id").strip()
    if not partition_key.startswith("/"):
        partition_key = "/" + partition_key
    if M("select 1 from cosmos_containers where db=? and name=?", (db, name)):
        raise ValueError("cosmos container already exists")
    M("insert into cosmos_containers values(?,?,?,?)", (db, name, partition_key, time.time()))
    return {"name": name, "partitionKey": partition_key, "db": db, "ok": True}


def delete_container(db, container):
    require_container(db, container)
    M("delete from cosmos_items where db=? and container=?", (db, container))
    M("delete from cosmos_containers where db=? and name=?", (db, container))
    M("delete from resources where kind='cosmos' and name=?", (db + "/" + container,))
    return {"ok": True}


def pk_value(doc, partition_key):
    value = doc
    for part in partition_key.strip("/").split("/"):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def list_items(db, container):
    require_container(db, container)
    return [json.loads(doc) for (doc,) in
            M("select doc from cosmos_items where db=? and container=? order by created_at", (db, container))]


def upsert_item(db, container, doc):
    partition_key = require_container(db, container)
    if not isinstance(doc, dict):
        raise ValueError("item must be a JSON object")
    doc = dict(doc)
    doc["id"] = str(doc.get("id") or uuid.uuid4().hex)
    pk = pk_value(doc, partition_key)
    if pk is None:
        raise ValueError("item is missing partition key " + partition_key)
    M("insert into cosmos_items(id,db,container,pk,doc,created_at) values(?,?,?,?,?,?) "
      "on conflict(db,container,id) do update set doc=excluded.doc, pk=excluded.pk",
      (doc["id"], db, container, json.dumps(pk), json.dumps(doc), time.time()))
    return doc


def get_item(db, container, item_id):
    require_container(db, container)
    r = M("select doc from cosmos_items where db=? and container=? and id=?", (db, container, item_id))
    if not r:
        raise LookupError("item not found")
    return json.loads(r[0][0])


def delete_item(db, container, item_id):
    M("delete from cosmos_items where db=? and container=? and id=?", (db, container, item_id))
    return {"ok": True}


def _python(expr):
    expr = expr.strip()
    expr = re.sub(r"\bc\.([A-Za-z_]\w*)\b", r'c.get("\1")', expr)
    expr = re.sub(r"\bc\['([^']+)'\]", r'c.get("\1")', expr)
    expr = re.sub(r'\bc\["([^"]+)"\]', r'c.get("\1")', expr)
    expr = re.sub(r"(?<![<>=!])=(?!=)", "==", expr)
    expr = re.sub(r"\bAND\b", "and", expr, flags=re.I)
    expr = re.sub(r"\bOR\b", "or", expr, flags=re.I)
    expr = re.sub(r"\bNOT\b", "not", expr, flags=re.I)
    expr = re.sub(r"\btrue\b", "True", expr, flags=re.I)
    expr = re.sub(r"\bfalse\b", "False", expr, flags=re.I)
    expr = re.sub(r"\bnull\b", "None", expr, flags=re.I)
    return expr


def _eval(expr, doc):
    try:
        return eval(expr, {"__builtins__": {}}, {"c": doc})
    except Exception as e:
        raise ValueError("invalid Cosmos expression: " + str(e))


def query(db, container, statement):
    docs = list_items(db, container)
    m = QUERY.match(statement or "")
    if not m:
        raise ValueError("unsupported Cosmos SQL — use SELECT ... FROM c [WHERE ...] [ORDER BY ...] [LIMIT n]")
    project = m.group("project").strip()
    where, order = m.group("where"), m.group("order")
    limit = int(m.group("limit")) if m.group("limit") else None
    offset = int(m.group("offset")) if m.group("offset") else 0

    scanned = len(docs)
    if where:
        expr = _python(where)
        docs = [d for d in docs if _eval(expr, d)]

    compact = re.sub(r"\s+", "", project).lower()
    if compact in ("count(*)", "count(1)", "value count(*)"):
        return {"cols": ["count"], "rows": [[len(docs)]], "count": len(docs),
                "scanned": scanned, "ru": round(1 + scanned * 0.5, 1)}

    if project.lower().startswith("value "):
        expr = _python(project[6:])
        cols, rows = ["value"], [[_eval(expr, d)] for d in docs]
    elif project == "*":
        cols = sorted({key for d in docs for key in d}) or ["id"]
        rows = [[d.get(key) for key in cols] for d in docs]
    else:
        fields = []
        for part in project.split(","):
            piece = re.split(r"\s+as\s+", part.strip(), flags=re.I)
            expr = _python(piece[0])
            if len(piece) == 2:
                alias = piece[1].strip()
            else:
                found = re.search(r"c\.([A-Za-z_]\w*)", piece[0])
                alias = found.group(1) if found else "value"
            fields.append((expr, alias))
        cols = [alias for _, alias in fields]
        rows = [[_eval(expr, d) for expr, _ in fields] for d in docs]

    if order:
        match = re.match(r"(.+?)(?:\s+(asc|desc))?$", order.strip(), re.I)
        expr = _python(match.group(1))
        reverse = (match.group(2) or "").lower() == "desc"
        pairs = sorted(zip(docs, rows),
                       key=lambda p: (0, _eval(expr, p[0])) if isinstance(_eval(expr, p[0]), (int, float, str)) else (1, str(_eval(expr, p[0]))),
                       reverse=reverse)
        rows = [row for _, row in pairs]

    rows = rows[offset:]
    if limit is not None:
        rows = rows[:limit]
    return {"cols": cols, "rows": rows, "count": len(rows), "scanned": scanned,
            "ru": round(1 + scanned * 0.5, 1)}
