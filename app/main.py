from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .engine import ShopSense, CORPUS, nli_model, llm_chain

app = FastAPI(title="ShopSense MVP", version="0.1")
ss = ShopSense()
STATIC = Path(__file__).resolve().parent.parent / "static"


class Ask(BaseModel):
    question: str
    mode: str = "shopsense"   # shopsense | rag | keyword


class Decision(BaseModel):
    decision: str             # approved | rejected
    reviewer: str = "QA expert"
    note: str = ""


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"docs": len(ss.index.docs), "chunks": len(ss.index.chunks),
            "llm": " → ".join(llm_chain() + ["extractive"]), "nli": bool(nli_model())}


@app.post("/api/ask")
def ask(q: Ask):
    if not q.question.strip():
        raise HTTPException(400, "Empty question")
    return ss.answer(q.question.strip(), mode=q.mode)


@app.get("/api/documents")
def documents():
    return [{"doc_id": d.doc_id, "title": d.title, "type": d.type, "revision": d.revision,
             "effective_date": d.effective_date, "status": d.status, "superseded_by": d.superseded_by}
            for d in sorted(ss.index.docs, key=lambda d: (d.doc_id, d.revision))]


@app.post("/api/documents/upload")
async def upload(file: UploadFile = File(...)):
    name = Path(file.filename).name
    if Path(name).suffix.lower() not in (".md", ".txt", ".pdf"):
        raise HTTPException(400, "Only .md, .txt or .pdf")
    (CORPUS / name).write_bytes(await file.read())
    ss.index.reload()
    ss.log("upload", file=name)
    return {"ok": True, "docs": len(ss.index.docs)}


@app.get("/api/queue")
def queue():
    return ss.queue.items


@app.post("/api/queue/{qid}")
def decide(qid: str, d: Decision):
    r = ss.decide(qid, d.decision, d.reviewer, d.note)
    if not r:
        raise HTTPException(404)
    return r


@app.post("/api/ecn/{ecn_id}/impact")
def ecn(ecn_id: str):
    return ss.ecn_impact(ecn_id)


@app.get("/api/drafts")
def drafts():
    return ss.drafts.items


@app.post("/api/drafts/{did}/{action}")
def draft_action(did: str, action: str):
    if action not in ("submit", "approve", "reject"):
        raise HTTPException(400)
    r = ss.advance_draft(did, action)
    if not r:
        raise HTTPException(404)
    return r


@app.get("/api/audit")
def audit():
    return ss.audit.items[:200]


@app.get("/api/gaps")
def gaps():
    return ss.gaps.items


app.mount("/static", StaticFiles(directory=STATIC), name="static")
