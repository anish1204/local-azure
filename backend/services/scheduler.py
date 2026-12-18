"""Schedule trigger: a pipeline with {"everySeconds": N} runs automatically."""
import json, threading, time
from db.database import M
from backend.services.pipeline_engine import run_pipeline


def _loop():
    last = {}
    while True:
        time.sleep(1)
        for n, s in M("select name,spec from pipelines"):
            iv = json.loads(s).get("everySeconds")
            if iv and time.time() - last.setdefault(n, time.time()) >= iv:
                last[n] = time.time()
                try:
                    run_pipeline(n, "schedule")
                except Exception:
                    pass


def start():
    threading.Thread(target=_loop, daemon=True).start()
