"""Backend entry: wires routes, serves the frontend, starts scheduler."""
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from db.seed import seed
from backend.routes import blob, cosmos, dashboard, eventhubs, lakehouse, mongodb, notebooks, pipelines, resourcegroups, sql
from backend.services import scheduler

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="LocalAzure")
for r in (dashboard, resourcegroups, blob, pipelines, notebooks, sql, cosmos, mongodb, eventhubs, lakehouse):
    app.include_router(r.router)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.exception_handler(ValueError)
async def _bad(_: Request, e: ValueError):
    return JSONResponse({"detail": str(e)}, 400)


@app.exception_handler(LookupError)
async def _missing(_: Request, e: LookupError):
    return JSONResponse({"detail": str(e)}, 404)


@app.on_event("startup")
def startup():
    seed()
    scheduler.start()


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")
