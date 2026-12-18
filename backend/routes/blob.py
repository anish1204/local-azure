import shutil
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from db.database import BLOB
from backend.services import resources as rs
from backend.services.storage import bpath

router = APIRouter(prefix="/api/blob", tags=["storage"])


@router.get("")
def list_files():
    return [{"path": p.relative_to(BLOB).as_posix(), "size": p.stat().st_size}
            for p in sorted(BLOB.rglob("*")) if p.is_file()]


@router.post("")
def upload(path: str, rg: str | None = None, file: UploadFile = File(...)):
    d = bpath(path)
    d.parent.mkdir(parents=True, exist_ok=True)
    with open(d, "wb") as o:
        shutil.copyfileobj(file.file, o)
    if rg:
        rs.assign(rg, "blob", path)
    return {"ok": True}


@router.get("/download")
def download(path: str):
    f = bpath(path)
    if not f.is_file():
        raise HTTPException(404)
    return FileResponse(f)


@router.delete("")
def delete(path: str):
    bpath(path).unlink(missing_ok=True)
    rs.unassign("blob", path)
    return {"ok": True}
