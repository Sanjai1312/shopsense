"""ShopSense core engine.

Pipeline: ingest -> revision graph -> hybrid retrieve (BM25 + TF-IDF/dense, RRF)
-> current-revision filter -> generate (Ollama LLM or extractive fallback)
-> verify each sentence (NLI model or lexical+numeric fallback)
-> conflict detection -> abstain -> risk routing.
"""
from __future__ import annotations

import difflib
import json
import math
import os
import re
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# load .env (KEY=VALUE lines) without extra dependencies
_env = ROOT / ".env"
if _env.exists():
    for _l in _env.read_text().splitlines():
        if "=" in _l and not _l.strip().startswith("#"):
            _k, _v = _l.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
CORPUS = Path(os.environ.get("SHOPSENSE_CORPUS", ROOT / "corpus"))
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1:8b")
USE_LLM = os.environ.get("SHOPSENSE_LLM", "auto")      # auto | ollama | openrouter | off
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "meta-llama/llama-3.1-8b-instruct")
OPENROUTER_URL = os.environ.get("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")
USE_NLI = os.environ.get("SHOPSENSE_NLI", "off")       # on | off (needs transformers)
USE_DENSE = os.environ.get("SHOPSENSE_DENSE", "off")   # on | off (needs sentence-transformers)

STOP = set("""a an the of to in on for and or is are was were be been it its this that these those with by at
from as into what which who how when where why do does did should must can i we you my our your me
there any all each per vs than then if not no yes please tell give show about value values line""".split())

RISK_RULES = {
    "LOTO / energy isolation": ["loto", "lockout", "tagout", "lock out", "isolator", "zero energy", "energy"],
    "Torque / fastening": ["torque", "nm", "tighten", "tightening", "angle turn"],
    "Electrical": ["electrical", "voltage", "live", "panel", "wiring"],
    "Chemical": ["chemical", "loctite", "threadlocker", "sealant", "solvent", "eyes", "spill"],
}


# ---------------------------------------------------------------- data model
@dataclass
class Doc:
    doc_id: str
    title: str
    type: str
    revision: str
    effective_date: str
    path: str
    meta: dict
    status: str = "active"
    superseded_by: str | None = None
    body: str = ""


@dataclass
class Chunk:
    cid: str
    doc_id: str
    revision: str
    effective_date: str
    section: str
    text: str
    status: str
    title: str
    doc_type: str


def stem(t: str) -> str:
    if t[0].isdigit() or "-" in t:
        return t
    for suf in ("ations", "ation", "ing", "ed", "es", "s", "e"):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: -len(suf)]
    return t


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower()) if t not in STOP]


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip()) if s.strip()]


# ---------------------------------------------------------------- ingestion
def parse_file(path: Path) -> Doc:
    if path.suffix.lower() == ".pdf":
        try:
            from docling.document_converter import DocumentConverter  # optional
            raw = DocumentConverter().convert(str(path)).document.export_to_markdown()
        except Exception:
            from pypdf import PdfReader
            raw = "\n".join(p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(path)).pages)
    else:
        raw = path.read_text(encoding="utf-8")
    meta, body = {}, raw
    if path.suffix.lower() == ".pdf":
        try:  # DMS-style metadata stored as JSON in the PDF Subject field
            from pypdf import PdfReader
            meta = json.loads(PdfReader(str(path)).metadata.get("/Subject") or "{}")
        except Exception:
            meta = {}
        body = pdf_text_to_markdown(raw)
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    return Doc(
        doc_id=meta.get("doc_id", path.stem), title=meta.get("title", path.stem),
        type=meta.get("type", "Document"), revision=meta.get("revision", "A"),
        effective_date=meta.get("effective_date", "1970-01-01"), path=str(path),
        meta=meta, body=body,
    )


HEADING = re.compile(r"^\d+(\.\d+)*\s+[A-Z][A-Za-z /&()\-]{2,60}$")


def pdf_text_to_markdown(raw: str) -> str:
    """Layout-mode PDF text -> markdown-ish text: numbered titles become headings,
    table rows become 'key: col: value; col: value.' sentences, bullets become sentences."""
    src = [l.replace("\x7f", "").replace("\u2022", "").strip() for l in raw.splitlines()]
    src = [l for l in src if l and not (l.startswith(("Page ", "CONTROLLED COPY", "SUPERSEDES")) or "Printed copies" in l
                                         or re.search(r"·\s+Rev [A-Z]\s{2,}", l))]
    out, header = [], None
    for i, ln in enumerate(src):
        cells = [c.strip() for c in re.split(r"\s{3,}", ln) if c.strip()]
        if ln == "Revision history" or (HEADING.match(ln) and not re.search(r"\d+\s*Nm", ln)):
            out.append("## " + ln); header = None
        elif len(cells) >= 2:                      # table row
            if header is None:
                header = cells
                continue
            pairs = "; ".join(f"{h}: {v}" for h, v in zip(header[1:], cells[1:]))
            out.append(f"{header[0]} {cells[0]}: {pairs}.")
        else:
            header = None
            nxt = src[i + 1] if i + 1 < len(src) else ""
            if len(ln) < 40 and not re.search(r"[.!?:;,]$", ln) and nxt[:1].isupper():
                ln += "."                           # short label line, e.g. "Main steps"
            out.append(ln)
    return "\n".join(out)


def chunk_doc(d: Doc) -> list[Chunk]:
    out, section, buf = [], "0 General", []

    def flush():
        txt = " ".join(" ".join(buf).split())
        if txt:
            out.append(Chunk(f"{d.doc_id}@{d.revision}#{section.split()[0]}", d.doc_id, d.revision,
                             d.effective_date, section, txt, d.status, d.title, d.type))

    for line in d.body.splitlines():
        h = re.match(r"^#{1,4}\s+(.*)", line)
        if h:
            flush(); buf = []; section = h.group(1).strip()
        else:
            buf.append(line)
    flush()
    if d.path.lower().endswith(".pdf"):  # title block, signatures and history are metadata, not content
        out = [c for c in out if c.section not in ("0 General", "Revision history")]
    return out


def build_revision_graph(docs: list[Doc]) -> dict:
    """Group by doc_id; the latest effective date is active, older revisions are superseded."""
    groups = defaultdict(list)
    for d in docs:
        groups[d.doc_id].append(d)
    graph = {}
    for doc_id, revs in groups.items():
        revs.sort(key=lambda d: (d.effective_date, d.revision))
        for i, d in enumerate(revs):
            if d.meta.get("status") == "draft":
                d.status = "draft"
            elif i < len(revs) - 1:
                d.status = "superseded"
                d.superseded_by = f"{doc_id} Rev {revs[i + 1].revision}"
            else:
                d.status = "active"
        graph[doc_id] = [{"revision": d.revision, "effective_date": d.effective_date,
                          "status": d.status, "superseded_by": d.superseded_by} for d in revs]
    return graph


# ---------------------------------------------------------------- retrieval
class BM25:
    def __init__(self, docs: list[list[str]], k1=1.5, b=0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.avgdl = sum(map(len, docs)) / max(len(docs), 1)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, q: list[str]) -> list[float]:
        res = []
        for tf, d in zip(self.tf, self.docs):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            res.append(s)
        return res


class Index:
    def __init__(self):
        self.reload()

    def reload(self):
        files = sorted(p for p in CORPUS.glob("*") if p.suffix.lower() in (".md", ".txt", ".pdf"))
        self.docs = [parse_file(p) for p in files]
        self.graph = build_revision_graph(self.docs)
        self.chunks: list[Chunk] = [c for d in self.docs for c in chunk_doc(d)]
        texts = [f"{c.title} {c.section} {c.text}" for c in self.chunks]
        self.tok = [tokenize(t) for t in texts]
        self.bm25 = BM25(self.tok)
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words=list(STOP))
        self.mat = self.tfidf.fit_transform(texts)
        self.dense = None
        if USE_DENSE == "on":
            try:
                from sentence_transformers import SentenceTransformer
                self.enc = SentenceTransformer("BAAI/bge-small-en-v1.5")
                self.dense = self.enc.encode(texts, normalize_embeddings=True)
            except Exception as e:
                print("[shopsense] dense disabled:", e)
        self.loaded_at = time.time()

    def search(self, query: str, k=8, current_only=True) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        rankings = []
        bm = self.bm25.scores(q)
        rankings.append(sorted(range(len(bm)), key=lambda i: -bm[i]))
        from sklearn.metrics.pairwise import linear_kernel
        tf = linear_kernel(self.tfidf.transform([query]), self.mat).ravel()
        rankings.append(sorted(range(len(tf)), key=lambda i: -tf[i]))
        if self.dense is not None:
            qv = self.enc.encode([query], normalize_embeddings=True)[0]
            ds = self.dense @ qv
            rankings.append(sorted(range(len(ds)), key=lambda i: -ds[i]))
        # Reciprocal rank fusion
        fused = defaultdict(float)
        for r in rankings:
            for rank, i in enumerate(r):
                fused[i] += 1 / (60 + rank)
        order = sorted(fused, key=lambda i: -fused[i])
        out = []
        for i in order:
            c = self.chunks[i]
            if current_only and c.status != "active":
                continue
            if bm[i] <= 0 and tf[i] <= 0:
                continue
            out.append((c, round(fused[i] * 1000, 2), bm[i], float(tf[i])))
        # light rerank: favour chunks covering more query terms (stand-in for a cross-encoder)
        qs = set(q)
        why = bool(re.search(r"\b(why|cause|root|alert|issue|ecn|change|happened|leak)", query.lower()))
        def prior(c):  # authoritative-source priority: WIs/SOPs answer "what/how", reports answer "why"
            return 1.0 if why or c.doc_type in ("Work Instruction", "SOP", "Maintenance Procedure") else 0.75
        out.sort(key=lambda x: -(x[1] * (0.5 + coverage(qs, x[0])) * prior(x[0])))
        return [(c, s) for c, s, _, _ in out[:k]]


def coverage(qs: set[str], c: Chunk) -> float:
    if not qs:
        return 0.0
    ct = set(tokenize(f"{c.title} {c.section} {c.text}"))
    return len(qs & ct) / len(qs)


# ---------------------------------------------------------------- verification
_nli = None


def nli_model():
    global _nli
    if _nli is None and USE_NLI == "on":
        try:
            from transformers import pipeline
            _nli = pipeline("text-classification", model="cross-encoder/nli-deberta-v3-small", top_k=None)
        except Exception as e:
            print("[shopsense] NLI disabled:", e)
            _nli = False
    return _nli or None


def support_score(sentence: str, evidence: str) -> float:
    """Probability that evidence entails sentence. NLI if available, else lexical + numeric check."""
    m = nli_model()
    if m:
        res = m({"text": evidence, "text_pair": sentence})
        res = res[0] if isinstance(res[0], list) else res
        return float(next((r["score"] for r in res if r["label"].lower().startswith("entail")), 0.0))
    s_num = numbers(sentence)
    if s_num - numbers(evidence):          # any number not present in the source => unsupported
        return 0.0
    st = set(tokenize(sentence))
    if not st:
        return 0.0
    return len(st & set(tokenize(evidence))) / len(st)


# ---------------------------------------------------------------- generation
_ollama_cache = {"t": 0.0, "ok": False}


def ollama_available() -> bool:
    if USE_LLM not in ("auto", "ollama"):
        return False
    if time.time() - _ollama_cache["t"] < 15:          # don't probe on every question
        return _ollama_cache["ok"]
    try:
        import urllib.request
        urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=0.5)
        ok = True
    except Exception:
        ok = False
    _ollama_cache.update(t=time.time(), ok=ok)
    return ok


def openrouter_available() -> bool:
    return USE_LLM in ("auto", "openrouter") and bool(OPENROUTER_KEY)


def llm_chain() -> list[str]:
    """Order of generators to try: local Ollama -> OpenRouter -> extractive."""
    chain = []
    if ollama_available():
        chain.append("ollama")
    if openrouter_available():
        chain.append("openrouter")
    return chain


def build_prompt(question: str, ctx: list[Chunk]) -> str:
    sources = "\n".join(f"[{i+1}] ({c.doc_id} Rev {c.revision} §{c.section}) {c.text}" for i, c in enumerate(ctx))
    return (
        "You are ShopSense, a careful shop-floor assistant. Answer ONLY from the sources. "
        "Write 1-3 short sentences. End EVERY sentence with its source number like [1]. "
        "Copy numbers and units exactly as written in the source. "
        "If the sources do not answer the question, reply exactly: INSUFFICIENT_EVIDENCE\n\n"
        f"Sources:\n{sources}\n\nQuestion: {question}\nAnswer:"
    )


def call_ollama(prompt: str) -> str:
    import urllib.request
    body = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(OLLAMA_URL + "/api/generate", body, {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())["response"].strip()


def call_openrouter(prompt: str) -> str:
    import urllib.request
    body = json.dumps({"model": OPENROUTER_MODEL, "temperature": 0, "max_tokens": 300,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(OPENROUTER_URL, body, {
        "Content-Type": "application/json", "Authorization": f"Bearer {OPENROUTER_KEY}",
        "HTTP-Referer": "http://localhost:8000", "X-Title": "ShopSense MVP"})
    data = json.loads(urllib.request.urlopen(req, timeout=60).read())
    return data["choices"][0]["message"]["content"].strip()


def parse_llm(text: str, ctx: list[Chunk]) -> list[dict]:
    if "INSUFFICIENT_EVIDENCE" in text:
        return []
    out = []
    for s in split_sentences(text):
        refs = [int(x) - 1 for x in re.findall(r"\[(\d+)\]", s) if 0 < int(x) <= len(ctx)]
        clean = re.sub(r"\s*\[\d+\]", "", s).strip()
        if clean:
            out.append({"text": clean, "chunk": ctx[refs[0]] if refs else None})
    return out


def generate_llm(question: str, ctx: list[Chunk], provider: str) -> list[dict]:
    prompt = build_prompt(question, ctx)
    text = call_ollama(prompt) if provider == "ollama" else call_openrouter(prompt)
    return parse_llm(text, ctx)


def generate_extractive(question: str, ctx: list[Chunk]) -> list[dict]:
    """Deterministic fallback: pick the most relevant source sentences and cite them."""
    qs = set(tokenize(question))
    cands = []
    for rank, c in enumerate(ctx[:3]):
        sec = set(tokenize(c.section))
        for s in split_sentences(c.text):
            st = set(tokenize(s)) | sec
            ov = len(qs & st)
            if ov:
                cands.append((ov / (len(qs) ** 0.5) - 0.15 * rank, s, c))
    cands.sort(key=lambda x: -x[0])
    if not cands:
        return []
    best = cands[0][0]
    picked = [x for x in cands if x[0] >= best * 0.8][:2]
    out = [{"text": s, "chunk": c} for _, s, c in picked]
    # if the best sentence states no value, add the next sentence of the same section when it does
    s0, c0 = picked[0][1], picked[0][2]
    if not numbers(s0):
        sents = split_sentences(c0.text)
        i = sents.index(s0)
        if i + 1 < len(sents) and numbers(sents[i + 1]):
            out.insert(1, {"text": sents[i + 1], "chunk": c0})
    return out[:2]


# ---------------------------------------------------------------- conflicts & risk
def unit_values(text: str) -> set[str]:
    return set(re.findall(r"(\d+(?:\.\d+)?)\s*(?:nm|n·m|n\.m)\b", text.lower()))


def detect_conflict(question: str, hits: list[tuple[Chunk, float]]) -> list[Chunk] | None:
    if not hits:
        return None
    top = hits[0][0]
    tv = unit_values(top.text)
    if not tv:
        return None
    qs = set(tokenize(question)) - set(tokenize("torque nm bolt bolts tighten tightening value"))
    top_subject = qs & set(tokenize(top.text + " " + top.section))
    for c, s in hits[1:4]:
        if c.doc_id == top.doc_id or s < hits[0][1] * 0.6:
            continue
        cv = unit_values(c.text)
        subj = qs & set(tokenize(c.text + " " + c.section))
        if cv and not (cv & tv) and top_subject and subj == top_subject:
            return [top, c]
    return None


def classify_risk(question: str, answer: str = "") -> str | None:
    t = f" {question.lower()} {answer.lower()} "
    for cat, kws in RISK_RULES.items():
        if any(re.search(rf"\b{re.escape(k)}\b", t) for k in kws):
            return cat
    return None


# ---------------------------------------------------------------- stores
class JsonStore:
    def __init__(self, name):
        self.path = DATA / f"{name}.json"
        self.items = json.loads(self.path.read_text()) if self.path.exists() else []

    def save(self):
        self.path.write_text(json.dumps(self.items, indent=2))

    def add(self, item):
        self.items.insert(0, item); self.save(); return item

    def get(self, iid):
        return next((x for x in self.items if x["id"] == iid), None)


def cite(c: Chunk) -> dict:
    return {"doc_id": c.doc_id, "revision": c.revision, "section": c.section,
            "effective_date": c.effective_date, "title": c.title, "type": c.doc_type,
            "excerpt": c.text, "status": c.status}


# ---------------------------------------------------------------- main pipeline
class ShopSense:
    SUPPORT_T = 0.6
    COVER_T = 0.5

    def __init__(self):
        self.index = Index()
        self.queue = JsonStore("expert_queue")
        self.audit = JsonStore("audit_log")
        self.gaps = JsonStore("content_gaps")
        self.drafts = JsonStore("wi_drafts")

    def log(self, event, **kw):
        self.audit.add({"id": uuid.uuid4().hex[:8], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event, **kw})

    def answer(self, question: str, mode: str = "shopsense", route=True) -> dict:
        t0 = time.time()
        if mode == "keyword":                       # baseline 1: top keyword hit, no filter
            q = tokenize(question)
            sc = self.index.bm25.scores(q)
            i = max(range(len(sc)), key=lambda j: sc[j])
            c = self.index.chunks[i]
            return {"mode": mode, "status": "answered", "sentences": [{"text": c.text, "citation": cite(c), "support": None}]}

        current_only = mode == "shopsense"
        hits = self.index.search(question, k=6, current_only=current_only)
        superseded = []
        if current_only:
            all_hits = self.index.search(question, k=6, current_only=False)
            active_ids = {c.doc_id for c, _ in hits[:3]}
            superseded = [cite(c) for c, _ in all_hits[:4] if c.status == "superseded" and c.doc_id in active_ids]
        ctx = [c for c, _ in hits[:4]]
        qs = set(tokenize(question))
        res = {"mode": mode, "question": question, "sentences": [], "dropped": [], "conflict": None,
               "superseded_excluded": superseded, "risk": None, "engine": {}}

        if not ctx or coverage(qs, ctx[0]) < self.COVER_T:
            return self._abstain(res, "No current document covers this question.", t0, mode)

        if mode == "shopsense":
            conf = detect_conflict(question, hits)
            if conf:
                res["status"] = "conflict"
                res["conflict"] = [cite(c) for c in conf]
                res["message"] = "Sources disagree. ShopSense will not pick a value. Escalated to document owners."
                if route:
                    self._enqueue(res, question, "Conflicting sources")
                return self._finish(res, t0)

        res["engine"] = {"generator": "extractive", "verifier": "nli-deberta" if nli_model() else "lexical+numeric"}
        draft, errors = None, []
        for provider in (llm_chain() if mode == "shopsense" else []):   # Ollama -> OpenRouter -> extractive
            try:
                draft = generate_llm(question, ctx, provider)
                res["engine"]["generator"] = f"ollama:{OLLAMA_MODEL}" if provider == "ollama" else f"openrouter:{OPENROUTER_MODEL}"
                break
            except Exception as e:
                errors.append(f"{provider}: {str(e)[:80]}")
        if draft is None:
            draft = generate_extractive(question, ctx)
        if errors:
            res["engine"]["fallbacks"] = errors

        for s in draft:
            c = s["chunk"]
            if mode != "shopsense":                 # baseline 2: plain RAG, no verification
                if c:
                    res["sentences"].append({"text": s["text"], "citation": cite(c), "support": None})
                continue
            score = support_score(s["text"], c.text) if c else 0.0
            item = {"text": s["text"], "citation": cite(c) if c else None, "support": round(score, 2)}
            (res["sentences"] if score >= self.SUPPORT_T else res["dropped"]).append(item)

        if not res["sentences"]:
            return self._abstain(res, "Evidence was too weak to support an answer.", t0, mode)

        res["status"] = "answered"
        res["confidence"] = round(sum(s["support"] or 0 for s in res["sentences"]) / len(res["sentences"]) * coverage(qs, ctx[0]), 2) if mode == "shopsense" else None
        if mode == "shopsense" and route:
            risk = classify_risk(question)
            if risk:
                res["risk"] = risk
                res["status"] = "pending_expert"
                res["message"] = f"Safety-critical ({risk}). Held for expert approval before release."
                self._enqueue(res, question, risk)
        return self._finish(res, t0)

    def _abstain(self, res, why, t0, mode):
        res["status"] = "abstained"
        res["message"] = f"I don't know. {why}"
        if mode == "shopsense":
            self.gaps.add({"id": uuid.uuid4().hex[:8], "ts": time.strftime("%Y-%m-%d %H:%M"), "question": res.get("question"), "reason": why})
        return self._finish(res, t0)

    def _finish(self, res, t0):
        res["latency_ms"] = int((time.time() - t0) * 1000)
        if res["mode"] == "shopsense":
            self.log("query", question=res.get("question"), status=res["status"])
        return res

    def _enqueue(self, res, question, reason):
        item = {"id": uuid.uuid4().hex[:8], "ts": time.strftime("%Y-%m-%d %H:%M"), "question": question,
                "reason": reason, "status": "pending", "answer": {k: res[k] for k in ("sentences", "conflict") if res.get(k)}}
        self.queue.add(item)
        res["queue_id"] = item["id"]

    def decide(self, qid, decision, reviewer="expert", note=""):
        item = self.queue.get(qid)
        if not item:
            return None
        item.update(status=decision, reviewer=reviewer, note=note, decided_at=time.strftime("%Y-%m-%d %H:%M"))
        self.queue.save()
        self.log(f"expert_{decision}", queue_id=qid, reviewer=reviewer)
        return item

    # ------------------------------------------------------------ ECN -> WI draft
    def ecn_impact(self, ecn_id: str) -> dict:
        ecn = next((d for d in self.index.docs if d.doc_id == ecn_id), None)
        if not ecn:
            return {"error": f"{ecn_id} not found"}
        changes = [tuple(x.strip() for x in m.split("=>")) for m in re.findall(r"CHANGE:\s*(.+)", ecn.body)]
        drafts = []
        for d in self.index.docs:
            if d.status != "active" or d.type != "Work Instruction":
                continue
            new = d.body
            applied = [(o, n) for o, n in changes if o.lower() in new.lower()]
            if not applied:
                continue
            for o, n in applied:
                new = re.sub(re.escape(o), n, new, flags=re.I)
            next_rev = chr(ord(d.revision) + 1)
            diff = list(difflib.unified_diff(d.body.splitlines(), new.splitlines(),
                                             f"{d.doc_id} Rev {d.revision}", f"{d.doc_id} Rev {next_rev} (draft)", lineterm=""))
            draft = {"id": uuid.uuid4().hex[:8], "ecn": ecn_id, "doc_id": d.doc_id, "from_rev": d.revision,
                     "to_rev": next_rev, "changes": applied, "diff": diff, "new_body": new, "meta": d.meta,
                     "status": "Draft", "history": [{"ts": time.strftime("%Y-%m-%d %H:%M"), "status": "Draft"}]}
            self.drafts.add(draft)
            drafts.append(draft)
        self.log("ecn_impact", ecn=ecn_id, drafts=[x["doc_id"] for x in drafts])
        return {"ecn": ecn_id, "changes": changes, "drafts": drafts}

    def advance_draft(self, did: str, action: str, reviewer="engineer") -> dict | None:
        d = self.drafts.get(did)
        if not d:
            return None
        flow = {"submit": ("Draft", "Review"), "approve": ("Review", "Approved"), "reject": ("Review", "Rejected")}
        frm, to = flow[action]
        if d["status"] != frm:
            return {"error": f"Cannot {action} from {d['status']}"}
        d["status"] = to
        d["history"].append({"ts": time.strftime("%Y-%m-%d %H:%M"), "status": to, "by": reviewer})
        if to == "Approved":            # publish new revision -> old one becomes superseded automatically
            meta = dict(d["meta"], revision=d["to_rev"], effective_date=time.strftime("%Y-%m-%d"),
                        change_reason=d["ecn"])
            fm = "\n".join(f"{k}: {v}" for k, v in meta.items())
            (CORPUS / f"{d['doc_id']}_Rev{d['to_rev']}.md").write_text(f"---\n{fm}\n---\n{d['new_body']}")
            self.index.reload()
        self.drafts.save()
        self.log(f"wi_{to.lower()}", draft=did, doc=d["doc_id"], by=reviewer)
        return d
