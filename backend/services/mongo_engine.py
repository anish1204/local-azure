"""Local MongoDB simulator: databases, collections, documents and a subset of the MongoDB query language."""
import json, re, time, uuid
from db.database import M


def list_databases():
    return [{"name": n, "created_at": c,
             "collections": M("select count(*) from mongo_collections where db=?", (n,))[0][0]}
            for n, c in M("select name,created_at from mongo_databases order by name")]


def require_db(db):
    if not M("select 1 from mongo_databases where name=?", (db,)):
        raise LookupError("mongo database not found")


def create_database(name):
    name = str(name).strip()
    if not name:
        raise ValueError("database name is required")
    if M("select 1 from mongo_databases where name=?", (name,)):
        raise ValueError("mongo database already exists")
    M("insert into mongo_databases values(?,?)", (name, time.time()))
    return {"name": name, "ok": True}


def delete_database(name):
    require_db(name)
    for (collection,) in M("select name from mongo_collections where db=?", (name,)):
        M("delete from resources where kind='mongo' and name=?", (name + "/" + collection,))
    M("delete from mongo_databases where name=?", (name,))
    return {"ok": True}


def list_collections(db):
    require_db(db)
    return [{"name": n, "created_at": c,
             "documents": M("select count(*) from mongo_documents where db=? and collection=?", (db, n))[0][0]}
            for n, c in M("select name,created_at from mongo_collections where db=? order by name", (db,))]


def collection_names():
    return [d + "/" + n for d, n in M("select db,name from mongo_collections order by db,name")]


def require_collection(db, collection):
    if not M("select 1 from mongo_collections where db=? and name=?", (db, collection)):
        raise LookupError("mongo collection not found")


def create_collection(db, name):
    require_db(db)
    name = str(name).strip()
    if not name:
        raise ValueError("collection name is required")
    if M("select 1 from mongo_collections where db=? and name=?", (db, name)):
        raise ValueError("mongo collection already exists")
    M("insert into mongo_collections values(?,?,?)", (db, name, time.time()))
    return {"name": name, "db": db, "ok": True}


def delete_collection(db, collection):
    require_collection(db, collection)
    M("delete from mongo_documents where db=? and collection=?", (db, collection))
    M("delete from mongo_collections where db=? and name=?", (db, collection))
    M("delete from resources where kind='mongo' and name=?", (db + "/" + collection,))
    return {"ok": True}


def all_documents(db, collection):
    require_collection(db, collection)
    return [json.loads(doc) for (doc,) in M(
        "select doc from mongo_documents where db=? and collection=? order by created_at", (db, collection))]


def get_field(doc, key):
    key = str(key)
    if key.startswith("$"):
        key = key[1:]
    value = doc
    for part in key.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part.isdigit():
            index = int(part)
            value = value[index] if index < len(value) else None
        else:
            return None
    return value


def set_field(doc, key, value):
    parts = str(key).split(".")
    target = doc
    for part in parts[:-1]:
        child = target.get(part)
        if not isinstance(child, dict):
            child = {}
            target[part] = child
        target = child
    target[parts[-1]] = value


def unset_field(doc, key):
    parts = str(key).split(".")
    target = doc
    for part in parts[:-1]:
        target = target.get(part) if isinstance(target, dict) else None
        if not isinstance(target, dict):
            return
    if isinstance(target, dict):
        target.pop(parts[-1], None)


def _compare(actual, op, expected):
    if op == "$eq":
        return actual == expected
    if op == "$ne":
        return actual != expected
    if op == "$gt":
        return actual is not None and expected is not None and actual > expected
    if op == "$gte":
        return actual is not None and expected is not None and actual >= expected
    if op == "$lt":
        return actual is not None and expected is not None and actual < expected
    if op == "$lte":
        return actual is not None and expected is not None and actual <= expected
    if op == "$in":
        return actual in expected if isinstance(expected, list) else actual == expected
    if op == "$nin":
        return actual not in expected if isinstance(expected, list) else actual != expected
    if op == "$exists":
        return (actual is not None) == bool(expected)
    if op == "$regex":
        return re.search(str(expected), str(actual or ""), re.I) is not None
    if op == "$size":
        return isinstance(actual, list) and len(actual) == expected
    if op == "$all":
        return isinstance(actual, list) and all(x in actual for x in expected)
    if op == "$type":
        return type(actual).__name__ == str(expected)
    if op == "$elemMatch":
        return isinstance(actual, list) and any(match(item, expected) for item in actual if isinstance(item, dict))
    return False


def match(doc, flt):
    if not isinstance(flt, dict):
        return False
    for key, condition in flt.items():
        if key == "$and":
            if not all(match(doc, item) for item in condition):
                return False
        elif key == "$or":
            if not any(match(doc, item) for item in condition):
                return False
        elif key == "$nor":
            if any(match(doc, item) for item in condition):
                return False
        elif key == "$not":
            if match(doc, condition):
                return False
        elif key.startswith("$"):
            continue
        else:
            actual = get_field(doc, key)
            candidates = actual if isinstance(actual, list) else [actual]
            if isinstance(condition, dict) and any(k.startswith("$") for k in condition):
                for op, expected in condition.items():
                    if op.startswith("$") and not any(_compare(x, op, expected) for x in candidates):
                        return False
            elif not any(x == condition for x in candidates):
                return False
    return True


def find(db, collection, flt=None, projection=None, sort=None, limit=0, skip=0):
    docs = [d for d in all_documents(db, collection) if match(d, flt or {})]
    if sort:
        for field, direction in reversed(list(sort.items())):
            docs.sort(key=lambda d: (0, get_field(d, field)) if isinstance(get_field(d, field), (int, float, str)) else (1, str(get_field(d, field))),
                      reverse=int(direction) < 0)
    docs = docs[int(skip):]
    if int(limit) > 0:
        docs = docs[:int(limit)]
    if projection:
        docs = [project(d, projection) for d in docs]
    return docs


def project(doc, spec):
    include = [k for k, v in spec.items() if v and k != "_id"]
    exclude = [k for k, v in spec.items() if not v and k != "_id"]
    if include:
        out = {k: get_field(doc, k) for k in include}
    else:
        out = json.loads(json.dumps(doc))
        for key in exclude:
            unset_field(out, key)
    if "_id" in spec and spec["_id"] in (None, 0, False):
        out.pop("_id", None)
    return out


def count(db, collection, flt=None):
    return len(find(db, collection, flt))


def insert(db, collection, documents):
    require_collection(db, collection)
    if isinstance(documents, dict):
        documents = [documents]
    if not isinstance(documents, list) or not documents:
        raise ValueError("documents must be a non-empty array or object")
    inserted = []
    for raw in documents:
        if not isinstance(raw, dict):
            raise ValueError("each document must be an object")
        doc = json.loads(json.dumps(raw))
        doc["_id"] = str(doc.get("_id") or uuid.uuid4().hex)
        if M("select 1 from mongo_documents where db=? and collection=? and id=?",
             (db, collection, doc["_id"])):
            raise ValueError("duplicate _id " + doc["_id"])
        M("insert into mongo_documents values(?,?,?,?,?)",
          (doc["_id"], db, collection, json.dumps(doc), time.time()))
        inserted.append(doc["_id"])
    return {"insertedIds": inserted, "insertedCount": len(inserted)}


def apply_update(doc, update):
    out = json.loads(json.dumps(doc))
    if not isinstance(update, dict):
        raise ValueError("update must be an object")
    operators = [k for k in update if k.startswith("$")]
    if not operators:
        out = dict(update)
        out["_id"] = doc["_id"]
        return out
    for op, fields in update.items():
        if not isinstance(fields, dict):
            raise ValueError(op + " needs an object")
        for key, value in fields.items():
            if op == "$set":
                set_field(out, key, value)
            elif op == "$unset":
                unset_field(out, key)
            elif op == "$inc":
                set_field(out, key, (get_field(out, key) or 0) + value)
            elif op == "$push":
                current = get_field(out, key)
                if not isinstance(current, list):
                    current = [] if current is None else [current]
                current.append(value)
                set_field(out, key, current)
            elif op == "$pull":
                current = get_field(out, key)
                if isinstance(current, list):
                    set_field(out, key, [x for x in current if x != value])
            elif op == "$mul":
                set_field(out, key, (get_field(out, key) or 0) * value)
            else:
                raise ValueError("unsupported update operator " + op)
    return out


def update(db, collection, flt, change, many=False):
    matched = find(db, collection, flt)
    targets = matched if many else matched[:1]
    modified = 0
    for doc in targets:
        new_doc = apply_update(doc, change)
        M("update mongo_documents set doc=? where db=? and collection=? and id=?",
          (json.dumps(new_doc), db, collection, doc["_id"]))
        modified += 1
    return {"matchedCount": len(matched), "modifiedCount": modified, "upsertedId": None}


def delete(db, collection, flt=None, many=False):
    matched = find(db, collection, flt)
    targets = matched if many else matched[:1]
    for doc in targets:
        M("delete from mongo_documents where db=? and collection=? and id=?",
          (db, collection, doc["_id"]))
    return {"deletedCount": len(targets)}


def aggregate(db, collection, pipeline):
    docs = all_documents(db, collection)
    if not isinstance(pipeline, list):
        raise ValueError("pipeline must be an array")
    for stage in pipeline:
        if not isinstance(stage, dict) or len(stage) != 1:
            raise ValueError("each stage must have exactly one operator")
        name, value = next(iter(stage.items()))
        if name == "$match":
            docs = [d for d in docs if match(d, value)]
        elif name == "$project":
            docs = [project(d, value) for d in docs]
        elif name == "$sort":
            for field, direction in reversed(list(value.items())):
                docs.sort(key=lambda d: (0, get_field(d, field)) if isinstance(get_field(d, field), (int, float, str)) else (1, str(get_field(d, field))),
                          reverse=int(direction) < 0)
        elif name == "$limit":
            docs = docs[:int(value)]
        elif name == "$skip":
            docs = docs[int(value):]
        elif name == "$count":
            docs = [{str(value): len(docs)}]
        elif name == "$group":
            groups = {}
            for doc in docs:
                key_field = value.get("_id")
                if key_field is None:
                    key = None
                elif isinstance(key_field, str):
                    key = get_field(doc, key_field)
                else:
                    key = tuple(get_field(doc, v) for v in key_field.values())
                groups.setdefault(key, []).append(doc)
            result = []
            for key, members in groups.items():
                row = {"_id": key}
                for field, expression in value.items():
                    if field == "_id":
                        continue
                    if expression == 1 or expression == {"$sum": 1}:
                        row[field] = len(members)
                    elif isinstance(expression, dict) and "$sum" in expression:
                        row[field] = sum((get_field(m, expression["$sum"]) or 0) for m in members)
                    elif isinstance(expression, dict) and "$avg" in expression:
                        values = [get_field(m, expression["$avg"]) or 0 for m in members]
                        row[field] = round(sum(values) / len(values), 2) if values else 0
                    elif isinstance(expression, dict) and "$max" in expression:
                        row[field] = max((get_field(m, expression["$max"]) for m in members), default=None)
                    elif isinstance(expression, dict) and "$min" in expression:
                        row[field] = min((get_field(m, expression["$min"]) for m in members), default=None)
                result.append(row)
            docs = result
        else:
            raise ValueError("unsupported aggregation stage " + name)
    return docs
