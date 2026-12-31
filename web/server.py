"""Class Brain web page:  python web/server.py   ->  open http://localhost:8000"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classbrain as cb
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

app = FastAPI()

@app.get("/")
def page(): return HTMLResponse((Path(__file__).parent / "index.html").read_text(encoding="utf-8"))

@app.get("/files")
def files():
    chunks = json.load(open(cb.STORE / "chunks.json", encoding="utf-8"))
    out = {}
    for c in chunks:
        f = c["source"].split(",")[0] if c["type"] != "message" else "WhatsApp class group"
        out[f] = out.get(f, 0) + 1
    return {"files": [{"name": k, "chunks": v} for k, v in out.items()], "total": len(chunks), "today": cb.TODAY.isoformat(), "demo": cb.DEMO}

@app.get("/ask")
def ask(q: str): return cb.brain(q)

if __name__ == "__main__":
    if not (cb.STORE / "vectors.npy").exists(): sys.exit("Run  python classbrain.py build  first.")
    print("Class Brain is running: open http://localhost:8000  (Ctrl+C to stop)")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
