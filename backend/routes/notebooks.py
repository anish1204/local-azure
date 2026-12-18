import json
from fastapi import APIRouter, Body, HTTPException
from db.database import M
from backend.services import resources as rs
from backend.services.notebook_engine import run_notebook

router = APIRouter(prefix="/api/notebooks", tags=["databricks"])


@router.get("")
def list_notebooks():
    return [{"name": n, "spec": json.loads(s)} for n, s in M("select * from notebooks")]


@router.put("/{name}")
def save_notebook(name: str, spec: dict = Body(...), rg: str | None = None):
    if not isinstance(spec.get("cells"), list):
        raise HTTPException(400, "spec needs a 'cells' list")
    M("insert or replace into notebooks values(?,?)", (name, json.dumps(spec)))
    if rg:
        rs.assign(rg, "notebook", name)
    return {"ok": True}


@router.post("/{name}/run")
def run(name: str):
    try:
        return {"output": run_notebook(name)}
    except LookupError:
        raise
    except Exception as e:
        raise HTTPException(400, f"{type(e).__name__}: {e}")


@router.delete("/{name}")
def delete_notebook(name: str):
    rs.delete("notebook", name)
    return {"ok": True}
