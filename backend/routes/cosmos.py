"""Cosmos DB for NoSQL REST surface (local simulator)."""
from fastapi import APIRouter, Body
from backend.services import cosmos_engine as ce

router = APIRouter(prefix="/api/cosmos", tags=["cosmos-db"])


@router.get("/databases")
def databases():
    return ce.list_databases()


@router.post("/databases")
def create_database(body: dict = Body(...)):
    return ce.create_database(body.get("name", ""))


@router.delete("/databases/{db}")
def delete_database(db: str):
    return ce.delete_database(db)


@router.get("/{db}/containers")
def containers(db: str):
    return ce.list_containers(db)


@router.post("/{db}/containers")
def create_container(db: str, body: dict = Body(...)):
    return ce.create_container(db, body.get("name", ""), body.get("partitionKey", "/id"))


@router.delete("/{db}/containers/{container}")
def delete_container(db: str, container: str):
    return ce.delete_container(db, container)


@router.get("/{db}/{container}/items")
def items(db: str, container: str):
    return ce.list_items(db, container)


@router.post("/{db}/{container}/items")
def create_item(db: str, container: str, body: dict = Body(...)):
    return ce.upsert_item(db, container, body)


@router.get("/{db}/{container}/items/{item_id}")
def get_item(db: str, container: str, item_id: str):
    return ce.get_item(db, container, item_id)


@router.put("/{db}/{container}/items/{item_id}")
def replace_item(db: str, container: str, item_id: str, body: dict = Body(...)):
    doc = dict(body)
    doc["id"] = item_id
    return ce.upsert_item(db, container, doc)


@router.delete("/{db}/{container}/items/{item_id}")
def delete_item(db: str, container: str, item_id: str):
    return ce.delete_item(db, container, item_id)


@router.post("/{db}/{container}/query")
def query(db: str, container: str, body: dict = Body(...)):
    return ce.query(db, container, body.get("query", ""))
