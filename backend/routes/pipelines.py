import json
from fastapi import APIRouter, Body, HTTPException
from db.database import M
from backend.services import resources as rs
from backend.services.pipeline_engine import run_pipeline

router = APIRouter(prefix="/api/pipelines", tags=["data-factory"])


@router.get("")
def list_pipelines():
    return [{"name": n, "spec": json.loads(s)} for n, s in M("select * from pipelines")]


@router.put("/{name}")
def save_pipeline(name: str, spec: dict = Body(...), rg: str | None = None):
    if not isinstance(spec.get("activities"), list):
        raise HTTPException(400, "spec needs an 'activities' list")
    M("insert or replace into pipelines values(?,?)", (name, json.dumps(spec)))
    if rg:
        rs.assign(rg, "pipeline", name)
    return {"ok": True}


@router.post("/{name}/run")
def run(name: str):
    return run_pipeline(name)


@router.delete("/{name}")
def delete_pipeline(name: str):
    rs.delete("pipeline", name)
    return {"ok": True}
