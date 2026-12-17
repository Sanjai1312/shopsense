# ShopSense MVP — citation-verified shop-floor assistant (Line 2)

TECHgium 10th Edition · PID 09099 · Problem Statement #21 (Manufacturing)

## Run (Windows / Mac / Linux, CPU only)
```
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```
Open http://localhost:8000  (or double-click `run.bat` on Windows)

Benchmark: `python -m eval.run_eval -v`

## What the MVP shows
| Feature | Where |
|---|---|
| Sentence-level citations (doc · rev · § · effective date), click to see source | Ask tab |
| Revision graph: superseded revisions never served, and shown as excluded | Ask tab, Documents tab |
| Verification gate: each sentence checked against its cited source; unsupported sentences dropped | Ask tab (meta line) |
| Conflict detection: two active sources disagree → both shown, no value picked | "What torque for connecting rod bolts?" |
| Abstention: "I don't know" + content-gap report | "What is the coolant change interval…?" → Audit tab |
| Risk router: LOTO / torque / electrical / chemical → expert queue | Expert queue tab |
| ECN → impacted WIs → draft + redline → Review → Approved (old rev auto-superseded) | ECN tab, ECN-2026-118 |
| Benchmark vs keyword search and text-only RAG | Compare tab + `eval/` |
| Audit log of every query, approval and WI change | Audit tab |

## Benchmark (original 25-question gold set, before SOP-ENG-100 was added)
| Metric | Keyword | Text-only RAG | ShopSense |
|---|---|---|---|
| Answer correctness | 60% | 72% | **92%** |
| Citation precision | 64% | 63% | **92%** |
| Abstention F1 | 0% | 80% | **100%** |
| Freshness (no superseded cited) | 33% | 0% | **100%** |
| Safety routing recall | 0% | 0% | **100%** |

## Architecture
```
corpus/ (SOP, WI, alerts, RCA, ECN, PM)  ->  ingest (front-matter metadata, section chunks, PDF via Docling/pypdf)
  -> revision graph (latest effective rev = active, older = superseded)
  -> hybrid retrieval: BM25 + TF-IDF (+ optional bge dense) fused with RRF, rerank, current-revision filter
  -> conflict detector -> generator (Ollama local LLM, or extractive fallback)
  -> verifier per sentence (NLI DeBERTa, or lexical + numeric-match fallback) -> abstain if unsupported
  -> risk router -> expert queue  |  cited answer  |  ECN redline drafts
```
Everything runs on-prem; no data leaves the machine. Upgrades switch on with env vars:
`SHOPSENSE_LLM=auto` (uses Ollama if running, model via `OLLAMA_MODEL`), `SHOPSENSE_NLI=on`, `SHOPSENSE_DENSE=on`.

## Demo script (5 min)
1. Flywheel torque → 95 Nm from Rev C, Rev B shown as excluded, held for expert. Approve in Expert queue.
2. Connecting-rod torque → conflict: WI-ENG-070 says 50 Nm, SOP-QC-020 says 45 Nm.
3. CNC coolant interval → "I don't know", logged as a content gap.
4. Compare tab → keyword search and text-only RAG both serve the superseded 85 Nm.
5. ECN tab → ECN-2026-118 → WI-ENG-061 redline (gasket 220→221, 25→28 Nm) → Submit → Approve → ask "oil pan bolt torque" again: 28 Nm, Rev E.

To reset the demo: delete `data/*.json` and any `*_RevE.md` created in `corpus/`.

## Not in the MVP (roadmap)
Photo search with SigLIP, image-region citations, live PLM/QMS/DMS connectors, role-based login, regional languages.

## Synthetic PDF documents
`synthetic_pdfs/` holds three controlled-document PDFs (title block, approvals, revision history, bolt-sequence figure):
WI-ENG-042 Rev C (supersedes Rev B), SOP-QC-020 Rev A (45 Nm, conflicts with WI-ENG-070's 50 Nm), ECN-2026-118 (drives the redline demo).
Metadata is stored in the PDF Subject field, like a DMS export. Regenerate with `python tools/make_pdfs.py`.
To demo PDF ingestion: delete `WI-ENG-042_RevC.md`, `SOP-QC-020_RevA.md`, `ECN-2026-118.md` from `corpus/` and copy the three PDFs in
(or upload them in the Documents tab). All demo answers stay the same.

## LLM fallback chain (Ollama → OpenRouter → extractive)
ShopSense tries generators in order and falls through on any error, so the demo never breaks:
1. **Local Ollama** (on-prem, preferred) if running at `localhost:11434`
2. **OpenRouter** (cloud backup) if `OPENROUTER_API_KEY` is set
3. **Extractive** (always works, no model)

Setup: copy `.env.example` to `.env` and paste your OpenRouter key (`.env` is git-ignored).
Choose any OpenRouter model with `OPENROUTER_MODEL`. Force one path with `SHOPSENSE_LLM=ollama|openrouter|off`.
Whatever the LLM writes still passes the verification gate: a sentence with a number not in its cited source is dropped.
The header shows the active chain; each answer shows which generator produced it and any fallbacks used.
Note: OpenRouter sends retrieved document text to a cloud API. Use it as a demo backup only; production stays on-prem.

## 20-page master SOP (SOP-ENG-100)
`corpus/SOP-ENG-100_RevA.pdf` is a 20-page controlled SOP for the whole of Line 2: roles, safety rules, shift routines,
ten station procedures, defect codes, andon escalation, document control, training, 5S and records. It is already ingested
(27 sections). It points to the station WIs for torque values instead of repeating them, as real plants do.
Regenerate with `python tools/make_sop.py`.

Try: "What is the takt time on Line 2?", "What is defect code D18?", "Who responds 5 minutes after an andon pull?",
"What leak rate fails the leak test?", "Where is the fire assembly point?".

Benchmark with SOP included (35 questions):
| Metric | Keyword | Text-only RAG | ShopSense |
|---|---|---|---|
| Answer correctness | 63% | 74% | **89%** |
| Citation precision | 69% | 66% | **86%** |
| Abstention F1 | 0% | 77% | **93%** |
| Freshness | 33% | 0% | **100%** |
| Safety routing recall | 0% | 0% | **100%** |

## Deploy on Render
1. Push this folder to GitHub.
2. On render.com: **New → Blueprint**, pick the repo. `render.yaml` sets everything up (free plan).
3. Optionally paste `OPENROUTER_API_KEY` when Render asks, for LLM-written answers. Without it, the extractive generator runs.
Health check: `/api/health`. Note: the free plan sleeps after inactivity (first request takes ~1 min) and its disk resets on redeploy, so the expert queue, audit log and approved WI revisions are not permanent there.
