from fastapi import APIRouter, Body, HTTPException
from db.database import M, run_sql
from backend.services import resources as rs

router = APIRouter(prefix="/api", tags=["sql-and-monitor"])


@router.post("/sql")
def sql(body: dict = Body(...)):
    try:
        return run_sql(body["query"])
    except Exception as e:
        raise HTTPException(400, str(e))


@router.get("/tables")
def tables():
    return run_sql("select table_name from information_schema.tables where table_schema='main'")


@router.delete("/tables/{name}")
def drop_table(name: str):
    rs.delete("table", name)
    return {"ok": True}


@router.get("/runs")
def runs():
    cols = ["id", "pipeline", "trigger", "status", "started", "ended", "log"]
    return [dict(zip(cols, r)) for r in M("select * from runs order by id desc limit 30")]
