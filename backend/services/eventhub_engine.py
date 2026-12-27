"""Local Azure Event Hubs simulator: namespaces, event hubs, consumer groups, and events."""
import json, time, uuid
from db.database import M


def list_namespaces():
    return [{"name": n, "created_at": c,
             "eventhubs": M("select count(*) from eventhubs where ns=?", (n,))[0][0]}
            for n, c in M("select name,created_at from eventhub_namespaces order by name")]


def require_namespace(ns):
    if not M("select 1 from eventhub_namespaces where name=?", (ns,)):
        raise LookupError("event hub namespace not found")


def create_namespace(name):
    name = str(name).strip()
    if not name:
        raise ValueError("namespace name is required")
    if M("select 1 from eventhub_namespaces where name=?", (name,)):
        raise ValueError("event hub namespace already exists")
    M("insert into eventhub_namespaces values(?,?)", (name, time.time()))
    return {"name": name, "ok": True}


def delete_namespace(name):
    require_namespace(name)
    for (hub,) in M("select name from eventhubs where ns=?", (name,)):
        M("delete from resources where kind='eventhub' and name=?", (name + "/" + hub,))
    M("delete from eventhub_namespaces where name=?", (name,))
    return {"ok": True}


def list_eventhubs(ns):
    require_namespace(ns)
    out = []
    for name, partitions, created in M(
            "select name,partition_count,created_at from eventhubs where ns=? order by name", (ns,)):
        out.append({
            "name": name, "partitionCount": partitions, "created_at": created,
            "consumerGroups": M("select count(*) from eventhub_consumer_groups where ns=? and eventhub=?", (ns, name))[0][0],
            "events": M("select count(*) from eventhub_events where ns=? and eventhub=?", (ns, name))[0][0],
        })
    return out


def eventhub_names():
    return [ns + "/" + n for ns, n in M("select ns,name from eventhubs order by ns,name")]


def require_eventhub(ns, hub):
    r = M("select partition_count from eventhubs where ns=? and name=?", (ns, hub))
    if not r:
        raise LookupError("event hub not found")
    return r[0][0]


def create_eventhub(ns, name, partition_count=2):
    require_namespace(ns)
    name = str(name).strip()
    if not name:
        raise ValueError("event hub name is required")
    try:
        partition_count = int(partition_count)
    except (TypeError, ValueError):
        raise ValueError("partition_count must be a number")
    if partition_count < 1 or partition_count > 32:
        raise ValueError("partition_count must be between 1 and 32")
    if M("select 1 from eventhubs where ns=? and name=?", (ns, name)):
        raise ValueError("event hub already exists")
    M("insert into eventhubs values(?,?,?,?)", (ns, name, partition_count, time.time()))
    M("insert into eventhub_consumer_groups values(?,?,?,?)", (ns, name, "$Default", time.time()))
    return {"name": name, "ns": ns, "partitionCount": partition_count, "ok": True}


def delete_eventhub(ns, hub):
    require_eventhub(ns, hub)
    M("delete from eventhub_events where ns=? and eventhub=?", (ns, hub))
    M("delete from eventhub_consumer_groups where ns=? and eventhub=?", (ns, hub))
    M("delete from eventhubs where ns=? and name=?", (ns, hub))
    M("delete from resources where kind='eventhub' and name=?", (ns + "/" + hub,))
    return {"ok": True}


def list_consumer_groups(ns, hub):
    require_eventhub(ns, hub)
    return [{"name": n, "created_at": c} for n, c in M(
        "select name,created_at from eventhub_consumer_groups where ns=? and eventhub=? order by name", (ns, hub))]


def create_consumer_group(ns, hub, name):
    require_eventhub(ns, hub)
    name = str(name).strip()
    if not name:
        raise ValueError("consumer group name is required")
    if M("select 1 from eventhub_consumer_groups where ns=? and eventhub=? and name=?", (ns, hub, name)):
        raise ValueError("consumer group already exists")
    M("insert into eventhub_consumer_groups values(?,?,?,?)", (ns, hub, name, time.time()))
    return {"name": name, "ok": True}


def delete_consumer_group(ns, hub, name):
    if name == "$Default":
        raise ValueError("$Default consumer group cannot be deleted")
    M("delete from eventhub_consumer_groups where ns=? and eventhub=? and name=?", (ns, hub, name))
    return {"ok": True}


def _partition_for(key, partition_count):
    if key is None or key == "":
        return int(uuid.uuid4().int % partition_count)
    return sum(ord(ch) for ch in str(key)) % partition_count


def send_events(ns, hub, events, partition_key=None):
    partition_count = require_eventhub(ns, hub)
    if isinstance(events, dict):
        events = [events]
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty object or array")
    accepted = []
    for raw in events:
        if not isinstance(raw, dict):
            raise ValueError("each event must be an object")
        body = raw.get("body", raw)
        props = raw.get("properties", {})
        if not isinstance(props, dict):
            raise ValueError("properties must be an object")
        key = raw.get("partitionKey", partition_key)
        partition_id = _partition_for(key, partition_count)
        seq_row = M("select coalesce(max(sequence_number), -1) from eventhub_events where ns=? and eventhub=? and partition_id=?",
                    (ns, hub, partition_id))[0][0]
        seq = seq_row + 1
        offset = str(seq)
        event_id = str(uuid.uuid4())
        enqueued = time.time()
        M("insert into eventhub_events values(?,?,?,?,?,?,?,?,?,?)",
          (event_id, ns, hub, partition_id, json.dumps(body), json.dumps(props), offset, enqueued, seq, json.dumps(key)))
        accepted.append({"eventId": event_id, "partitionId": partition_id, "sequenceNumber": seq,
                         "offset": offset, "enqueuedTime": enqueued})
    return {"ok": True, "accepted": len(accepted), "events": accepted}


def list_events(ns, hub, partition_id=None, limit=50):
    require_eventhub(ns, hub)
    limit = max(1, min(int(limit or 50), 500))
    if partition_id is None or partition_id == "":
        rows = M("select id,partition_id,body,properties,offset,enqueued_at,sequence_number,partition_key "
                 "from eventhub_events where ns=? and eventhub=? order by enqueued_at desc limit ?",
                 (ns, hub, limit))
    else:
        pid = int(partition_id)
        rows = M("select id,partition_id,body,properties,offset,enqueued_at,sequence_number,partition_key "
                 "from eventhub_events where ns=? and eventhub=? and partition_id=? order by sequence_number desc limit ?",
                 (ns, hub, pid, limit))
    out = []
    for eid, pid, body, props, offset, enq, seq, pk in rows:
        out.append({"eventId": eid, "partitionId": pid, "body": json.loads(body),
                    "properties": json.loads(props), "offset": offset, "enqueuedTime": enq,
                    "sequenceNumber": seq, "partitionKey": json.loads(pk)})
    return out


def receive_events(ns, hub, consumer_group="$Default", partition_id=None, max_events=10):
    require_eventhub(ns, hub)
    if not M("select 1 from eventhub_consumer_groups where ns=? and eventhub=? and name=?", (ns, hub, consumer_group)):
        raise LookupError("consumer group not found")
    # Simple stateless receive: return latest N events (simulator-friendly)
    max_events = max(1, min(int(max_events or 10), 200))
    return {"consumerGroup": consumer_group,
            "events": list(list_events(ns, hub, partition_id=partition_id, limit=max_events))[::-1]}


def stats(ns, hub):
    partition_count = require_eventhub(ns, hub)
    total = M("select count(*) from eventhub_events where ns=? and eventhub=?", (ns, hub))[0][0]
    parts = []
    for pid in range(partition_count):
        count = M("select count(*) from eventhub_events where ns=? and eventhub=? and partition_id=?", (ns, hub, pid))[0][0]
        last = M("select max(enqueued_at) from eventhub_events where ns=? and eventhub=? and partition_id=?", (ns, hub, pid))[0][0]
        parts.append({"partitionId": pid, "eventCount": count, "lastEnqueuedTime": last})
    return {"name": hub, "ns": ns, "partitionCount": partition_count, "totalEvents": total, "partitions": parts}
