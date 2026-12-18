"""MongoDB REST surface (local simulator)."""
from fastapi import APIRouter, Body
from backend.services import mongo_engine as me

router = APIRouter(prefix="/api/mongo", tags=["mongodb"])


@router.get("/databases")
def databases():
    return me.list_databases()


@router.post("/databases")
def create_database(body: dict = Body(...)):
    return me.create_database(body.get("name", ""))


@router.delete("/databases/{db}")
def delete_database(db: str):
    return me.delete_database(db)


@router.get("/{db}/collections")
def collections(db: str):
    return me.list_collections(db)


@router.post("/{db}/collections")
def create_collection(db: str, body: dict = Body(...)):
    return me.create_collection(db, body.get("name", ""))


@router.delete("/{db}/collections/{collection}")
def delete_collection(db: str, collection: str):
    return me.delete_collection(db, collection)


@router.post("/{db}/{collection}/find")
def find(db: str, collection: str, body: dict = Body(default={})):
    return me.find(db, collection, body.get("filter"), body.get("projection"),
                   body.get("sort"), body.get("limit", 0), body.get("skip", 0))


@router.post("/{db}/{collection}/insert")
def insert(db: str, collection: str, body: dict = Body(...)):
    return me.insert(db, collection, body.get("documents", []))


@router.post("/{db}/{collection}/update")
def update(db: str, collection: str, body: dict = Body(...)):
    return me.update(db, collection, body.get("filter", {}), body.get("update", {}), bool(body.get("multi")))


@router.post("/{db}/{collection}/delete")
def delete(db: str, collection: str, body: dict = Body(default={})):
    return me.delete(db, collection, body.get("filter", {}), bool(body.get("many")))


@router.post("/{db}/{collection}/count")
def count(db: str, collection: str, body: dict = Body(default={})):
    return {"count": me.count(db, collection, body.get("filter", {}))}


@router.post("/{db}/{collection}/aggregate")
def aggregate(db: str, collection: str, body: dict = Body(...)):
    return me.aggregate(db, collection, body.get("pipeline", []))
