# ShopSense

**A revision-aware, citation-verified knowledge assistant for the shop floor.**

**Live demo:** [shopsense-h4ht.onrender.com](https://shopsense-h4ht.onrender.com) · API docs: [/docs](https://shopsense-h4ht.onrender.com/docs)  
<sub>Hosted on Render's free plan: the first visit after a quiet period can take about a minute while the server wakes up.</sub>

ShopSense answers operators' questions only from the plant's own controlled documents (SOPs, work instructions, quality alerts, RCA reports, maintenance procedures and engineering change notices). Every sentence it gives is cited, superseded revisions are never served, and when the evidence is missing or the documents disagree it says so instead of guessing.

> TECHgium 10th Edition · PID 09099 · Problem Statement #21 (Manufacturing)
> Team: Padmavathi M · Sanjai M · Chanthru V · Roshini S — Saveetha Engineering College, Kanchipuram

```
Q: What is the tightening torque for the flywheel bolts on Line 2?

A: Tighten the flywheel bolts to 95 Nm in a star pattern, then apply a final 30 degree angle turn.
   [WI-ENG-042 · Rev C · §4.2 · eff. 2026-03-12]
   Excluded: WI-ENG-042 Rev B (85 Nm) — superseded, not used.
   Status: held for expert approval (torque is safety-critical).
```

---

## Contents
- [Why ShopSense](#why-shopsense)
- [Features](#features)
- [Results](#results)
- [Quick start](#quick-start)
- [Deploy on Render](#deploy-on-render)
- [Configuration](#configuration)
- [How it works](#how-it-works)
- [Demo script](#demo-script)
- [API](#api)
- [Project structure](#project-structure)
- [Adding your own documents](#adding-your-own-documents)
- [Evaluation](#evaluation)
- [Limitations and roadmap](#limitations-and-roadmap)

---

## Why ShopSense

On a production line, the answer an operator needs is spread across PLM, QMS and DMS, and the cost of a wrong answer is a defect or an injury. A generic chatbot or plain RAG system has four failure modes that matter here:

| Problem | Plain RAG | ShopSense |
|---|---|---|
| Superseded revision matches the question | Serves it | Filters it out and shows it as excluded |
| Two active documents disagree | Picks one silently | Shows both side by side, escalates |
| No document covers the question | Answers anyway | Says "I don't know" and logs a content gap |
| Safety-critical topic (LOTO, torque, chemical) | Answers directly | Holds the answer for expert approval |

## Features

- **Sentence-level citations**: document ID, revision, section and effective date on every sentence; click to see the source text.
- **Revision graph**: revisions of a document are ordered by effective date; only the active one can be cited.
- **Verification gate**: each sentence is checked against its cited source; any number not present in the source gets the sentence dropped.
- **Conflict detection**: unit values (e.g. N·m) that disagree across active documents are shown, not resolved by guesswork.
- **Abstention**: weak or missing evidence produces "I don't know" plus a content-gap report.
- **Expert queue**: LOTO, torque, electrical and chemical questions wait for approval.
- **ECN → work instruction**: an ECN finds every affected active WI, drafts the next revision with a redline diff, and moves it Draft → Review → Approved; the old revision is superseded automatically.
- **PDF ingestion**: layout-aware parsing; tables become readable sentences; DMS metadata is read from the PDF.
- **LLM fallback chain**: local Ollama → OpenRouter → extractive. The demo never breaks, and the verifier still checks whatever an LLM writes.
- **Audit log** of every query, approval and document change.
- **Benchmark harness** comparing ShopSense with keyword search and text-only RAG.

## Results

35 questions (18 factual, 3 superseded-revision traps, 2 conflict traps, 6 unanswerable, 6 safety-critical) over a 13-document synthetic corpus including a 20-page SOP:

| Metric | Keyword search | Text-only RAG | **ShopSense** |
|---|---|---|---|
| Answer correctness | 63% | 74% | **89%** |
| Citation precision | 69% | 66% | **86%** |
| Abstention F1 | 0.00 | 0.77 | **0.93** |
| Freshness (no superseded revision cited) | 33% | 0% | **100%** |
| Safety-routing recall | 0% | 0% | **100%** |
| p95 latency (CPU) | <1 ms | 3 ms | 6 ms |

Text-only RAG cited the superseded revision on every revision trap. These are results on a small synthetic set written by the team; treat the comparison between systems, not the absolute numbers, as the finding.

## Quick start

Requirements: Python 3.10+. No GPU, no internet connection and no API key needed.

```bash
git clone https://github.com/Sanjai1312/shopsense.git
cd shopsense
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000. On Windows you can double-click `run.bat`. Interactive API docs are at http://localhost:8000/docs.

## Deploy on Render

`render.yaml` defines the whole service.

1. On [render.com](https://render.com): **New → Blueprint**, connect GitHub and pick this repository.
2. Optionally enter `OPENROUTER_API_KEY` for LLM-written answers; leave it empty to use the extractive generator.
3. Click **Apply**. The app is live at `https://<service>.onrender.com` after the build.

Free-plan notes: the service sleeps after ~15 minutes idle (the first request then takes about a minute), and the disk resets on each deploy, so the expert queue, audit log and approved WI revisions are not permanent. Documents in `corpus/` are always present.

## Configuration

Set as environment variables or in a `.env` file (copy `.env.example`; `.env` is git-ignored).

| Variable | Default | Purpose |
|---|---|---|
| `SHOPSENSE_LLM` | `auto` | `auto`, `ollama`, `openrouter` or `off` |
| `OLLAMA_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / `llama3.1:8b` | Local LLM |
| `OPENROUTER_API_KEY` | — | Enables the OpenRouter backup |
| `OPENROUTER_MODEL` | `meta-llama/llama-3.1-8b-instruct` | Any OpenRouter model ID |
| `SHOPSENSE_NLI` | `off` | `on` uses a DeBERTa NLI verifier (`pip install transformers torch`) |
| `SHOPSENSE_DENSE` | `off` | `on` adds bge dense retrieval (`pip install sentence-transformers`) |
| `SHOPSENSE_CORPUS` | `./corpus` | Folder of documents to index |

The header bar of the app shows which generator chain and verifier are active.

> OpenRouter sends retrieved document text to a cloud API. Use it as a demo backup; keep production on the local model.

## How it works

```
corpus/ (.md .txt .pdf)
   │  parse · section chunks · table rows → sentences · metadata
   ▼
revision graph ── latest effective revision = active, older = superseded
   │
   ▼
hybrid retrieval ── BM25 + TF-IDF (+ dense) → reciprocal rank fusion
   │                → source-priority rerank → active revisions only
   ▼
conflict detector ── disagreeing unit values across documents? → show both, escalate
   │
   ▼
generator ── Ollama → OpenRouter → extractive
   │
   ▼
verifier ── per sentence: NLI or lexical + numeric match → drop unsupported
   │        nothing left / low coverage → abstain + content gap
   ▼
risk router ── LOTO / torque / electrical / chemical → expert queue
   │
   ▼
cited answer · audit log
```

Change control: `ECN → impacted WIs (revision graph) → draft + redline → review → approved → old revision superseded`.

## Demo script

1. **Revision trap**: "What is the tightening torque for the flywheel bolts on Line 2?" gives 95 Nm from Rev C, shows Rev B as excluded and holds it for an expert. Approve it in **Expert queue**.
2. **Conflict**: "What torque for connecting rod bolts?" shows WI-ENG-070 (50 Nm) and SOP-QC-020 (45 Nm) side by side.
3. **Abstention**: "What is the coolant change interval for the CNC machine?" gives "I don't know" and logs it under **Audit & gaps**.
4. **Baselines**: the **Compare** tab runs one question on all three systems; both baselines serve the superseded 85 Nm.
5. **Change control**: in **ECN → Work instruction**, run `ECN-2026-118`, submit and approve the WI-ENG-061 draft, then ask "What is the oil pan bolt torque?" and get 28 Nm from the new Rev E.
6. **Large document**: "What is defect code D18?" and "Who responds 5 minutes after an andon pull?" are answered from the 20-page SOP.

Reset the demo: delete `data/*.json` and any `*_RevE.md` that the ECN approval created in `corpus/`.

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Document and chunk counts, active LLM chain |
| POST | `/api/ask` | `{"question": "...", "mode": "shopsense" \| "rag" \| "keyword"}` |
| GET | `/api/documents` | Corpus with revision status |
| POST | `/api/documents/upload` | Upload `.md`, `.txt` or `.pdf` (re-indexes) |
| GET | `/api/queue` | Expert approval queue |
| POST | `/api/queue/{id}` | `{"decision": "approved" \| "rejected"}` |
| POST | `/api/ecn/{ecn_id}/impact` | Find impacted WIs and create drafts |
| GET | `/api/drafts` | WI drafts with diffs |
| POST | `/api/drafts/{id}/{submit\|approve\|reject}` | Move a draft through review |
| GET | `/api/audit`, `/api/gaps` | Audit log, content gaps |

```bash
curl -X POST localhost:8000/api/ask -H "Content-Type: application/json" \
     -d '{"question": "What is the takt time on Line 2?"}'
```

## Project structure

```
app/engine.py        ingestion, revision graph, retrieval, generation, verification, ECN workflow
app/main.py          FastAPI routes
static/index.html    web UI (Ask, Compare, Expert queue, ECN, Documents, Audit)
corpus/              13 synthetic controlled documents (Markdown + PDF, incl. 20-page SOP)
eval/                gold_qa.json, run_eval.py, results.json
tools/               PDF generators for the synthetic documents and the SOP
synthetic_pdfs/      generated controlled-document PDFs
render.yaml          Render Blueprint
```

## Adding your own documents

Upload in the **Documents** tab, or drop files into `corpus/`.

Markdown files take front matter:

```markdown
---
doc_id: WI-ENG-042
title: Flywheel Installation
type: Work Instruction        # Work Instruction | SOP | Quality Alert | RCA Report | ECN | Maintenance Procedure
revision: C
effective_date: 2026-03-12
---
## 4.2 Flywheel bolt torque
Tighten the flywheel bolts to 95 Nm ...
```

PDFs: numbered section titles ("4.2 Flywheel bolt torque") become sections. Put the metadata as JSON in the PDF's Subject field, as `tools/make_pdfs.py` does. A new revision of an existing `doc_id` automatically supersedes the old one. ECN change lines use `CHANGE: old text => new text`.

## Evaluation

```bash
python -m eval.run_eval -v
```

Runs every question in `eval/gold_qa.json` against keyword search, text-only RAG and ShopSense, prints the metrics table, lists ShopSense's misses and writes `eval/results.json`.

## Limitations and roadmap

- The corpus and questions are synthetic and small; the next step is real plant documents and a gold set written by plant SMEs.
- The default lexical verifier is conservative with paraphrases; the optional NLI verifier and dense retrieval address this.
- Conflict detection covers numeric values with units.
- Roadmap: photo queries and image-region citations (SigLIP), live PLM/QMS/DMS connectors, role-based login, regional-language questions, shop-floor pilot.

All plant names, people and documents in `corpus/` are fictional.
