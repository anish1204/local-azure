"""HTTP routes for the local Lakehouse service."""
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from backend.services import lakehouse_engine as lh, resources as rs

router = APIRouter(prefix="/api/lakehouse", tags=["lakehouse"])


@router.get("")
def list_all():
    return lh.list_lakehouses()


@router.post("")
def create(payload: dict):
    body = dict(payload)
    rg = body.pop("rg", None)
    item = lh.create(**body)
    if rg:
        rs.assign(rg, "lakehouse", item["name"])
    return item


@router.get("/{name}")
def detail(name: str):
    return lh.detail(name)


@router.delete("/{name}")
def remove(name: str):
    result = lh.remove(name)
    rs.unassign("lakehouse", name)
    return result


@router.get("/{name}/files")
def files(name: str, path: str = ""):
    return lh.files(name, path)


@router.post("/{name}/files/upload")
def upload(name: str, path: str, file: UploadFile = File(...)):
    return lh.save_file(name, path, file.file)


@router.post("/{name}/files/folder")
def folder(name: str, payload: dict):
    return lh.new_folder(name, payload.get("path", ""))


@router.delete("/{name}/files")
def delete_file(name: str, path: str):
    return lh.delete_file(name, path)


@router.get("/{name}/files/download")
def download(name: str, path: str):
    target = lh.download_file(name, path)
    if not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, filename=target.name)


@router.get("/{name}/tables")
def tables(name: str):
    return lh.tables(name)


@router.post("/{name}/tables")
def load_table(name: str, payload: dict):
    return lh.load_table(name, payload.get("name", ""), payload.get("sourceFile", ""))


@router.get("/{name}/tables/{table}/schema")
def table_schema(name: str, table: str):
    return lh.table_schema(name, table)


@router.get("/{name}/tables/{table}/preview")
def preview(name: str, table: str, limit: int = 50):
    return lh.preview(name, table, limit)


@router.delete("/{name}/tables/{table}")
def drop_table(name: str, table: str):
    return lh.drop_table(name, table)


@router.post("/{name}/query")
def query(name: str, payload: dict):
    return lh.query(name, payload.get("query", ""))


@router.get("/{name}/shortcuts")
def shortcuts(name: str):
    return lh.shortcuts(name)


@router.post("/{name}/shortcuts")
def add_shortcut(name: str, payload: dict):
    return lh.add_shortcut(name, payload.get("name", ""), payload.get("target", ""))


@router.delete("/{name}/shortcuts/{shortcut}")
def drop_shortcut(name: str, shortcut: str):
    return lh.drop_shortcut(name, shortcut)
