"""Azure Event Hubs REST surface (local simulator)."""
from fastapi import APIRouter, Body
from backend.services import eventhub_engine as eh

router = APIRouter(prefix="/api/eventhubs", tags=["event-hubs"])


@router.get("/namespaces")
def namespaces():
    return eh.list_namespaces()


@router.post("/namespaces")
def create_namespace(body: dict = Body(...)):
    return eh.create_namespace(body.get("name", ""))


@router.delete("/namespaces/{ns}")
def delete_namespace(ns: str):
    return eh.delete_namespace(ns)


@router.get("/{ns}/hubs")
def hubs(ns: str):
    return eh.list_eventhubs(ns)


@router.post("/{ns}/hubs")
def create_hub(ns: str, body: dict = Body(...)):
    return eh.create_eventhub(ns, body.get("name", ""), body.get("partitionCount", 2))


@router.delete("/{ns}/hubs/{hub}")
def delete_hub(ns: str, hub: str):
    return eh.delete_eventhub(ns, hub)


@router.get("/{ns}/{hub}/consumer-groups")
def consumer_groups(ns: str, hub: str):
    return eh.list_consumer_groups(ns, hub)


@router.post("/{ns}/{hub}/consumer-groups")
def create_consumer_group(ns: str, hub: str, body: dict = Body(...)):
    return eh.create_consumer_group(ns, hub, body.get("name", ""))


@router.delete("/{ns}/{hub}/consumer-groups/{group}")
def delete_consumer_group(ns: str, hub: str, group: str):
    return eh.delete_consumer_group(ns, hub, group)


@router.post("/{ns}/{hub}/send")
def send(ns: str, hub: str, body: dict = Body(...)):
    return eh.send_events(ns, hub, body.get("events", body.get("event", [])), body.get("partitionKey"))


@router.get("/{ns}/{hub}/events")
def events(ns: str, hub: str, partitionId: str = "", limit: int = 50):
    pid = partitionId if partitionId != "" else None
    return eh.list_events(ns, hub, partition_id=pid, limit=limit)


@router.post("/{ns}/{hub}/receive")
def receive(ns: str, hub: str, body: dict = Body(default={})):
    return eh.receive_events(ns, hub, body.get("consumerGroup", "$Default"),
                             body.get("partitionId"), body.get("maxEvents", 10))


@router.get("/{ns}/{hub}/stats")
def stats(ns: str, hub: str):
    return eh.stats(ns, hub)
