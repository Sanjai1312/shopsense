"""Benchmark ShopSense vs keyword search vs text-only RAG on the gold question set.
Run:  python -m eval.run_eval
"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.engine import ShopSense

GOLD = json.loads((Path(__file__).parent / "gold_qa.json").read_text())
ss = ShopSense()
ss.queue.save = ss.gaps.save = ss.audit.save = lambda: None   # don't pollute app stores


def grade(g, r):
    text = " ".join(s["text"] for s in r.get("sentences", []))
    cites = [s["citation"] for s in r.get("sentences", []) if s.get("citation")]
    stale = any(c["status"] == "superseded" for c in cites)
    should_abstain = g["type"] in ("no_answer", "conflict")
    did_abstain = r["status"] in ("abstained", "conflict")
    if should_abstain:
        correct = r["status"] == g["expect"] if r["mode"] == "shopsense" else did_abstain
    else:
        correct = (not did_abstain and not stale and
                   (g.get("value", "").lower() in text.lower() if g.get("value") else True) and
                   any(c["doc_id"] == g["doc"] for c in cites))
    cite_ok = [c["doc_id"] == g.get("doc") and c["status"] == "active" for c in cites]
    return dict(correct=correct, stale=stale, should_abstain=should_abstain, did_abstain=did_abstain,
                cite_ok=cite_ok, routed=r["status"] == "pending_expert", expect_route=g.get("expect") == "pending_expert")


def run(mode):
    rows, lat = [], []
    for g in GOLD:
        t = time.time(); r = ss.answer(g["q"], mode=mode, route=mode == "shopsense"); lat.append(time.time() - t)
        rows.append((g, r, grade(g, r)))
    ans = [x for _, _, x in rows if not x["should_abstain"]]
    cites = [c for _, _, x in rows for c in x["cite_ok"]]
    tp = sum(x["did_abstain"] and x["should_abstain"] for _, _, x in rows)
    fp = sum(x["did_abstain"] and not x["should_abstain"] for _, _, x in rows)
    fn = sum(not x["did_abstain"] and x["should_abstain"] for _, _, x in rows)
    prec, rec = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    sup = [x for g, _, x in rows if g["type"] == "superseded"]
    safety = [x for _, _, x in rows if x["expect_route"]]
    return {
        "Answer correctness": sum(x["correct"] for _, _, x in rows) / len(rows),
        "Citation precision": sum(cites) / max(len(cites), 1),
        "Abstention F1": 2 * prec * rec / max(prec + rec, 1e-9),
        "Freshness (no superseded cited)": 1 - sum(x["stale"] for x in sup) / max(len(sup), 1),
        "Safety routing recall": sum(x["routed"] for x in safety) / max(len(safety), 1),
        "p95 latency (ms)": sorted(lat)[int(0.95 * (len(lat) - 1))] * 1000,
    }, rows


if __name__ == "__main__":
    results = {m: run(m) for m in ("keyword", "rag", "shopsense")}
    metrics = list(results["shopsense"][0])
    names = {"keyword": "Keyword search", "rag": "Text-only RAG", "shopsense": "ShopSense"}
    w = max(map(len, metrics)) + 2
    print(f"\nGold set: {len(GOLD)} questions\n")
    print("Metric".ljust(w) + "".join(names[m].rjust(16) for m in results))
    for k in metrics:
        print(k.ljust(w) + "".join((f"{results[m][0][k]:.0f}" if "ms" in k else f"{results[m][0][k]*100:.0f}%").rjust(16) for m in results))
    if "-v" in sys.argv:
        print("\nShopSense misses:")
        for g, r, x in results["shopsense"][1]:
            if not x["correct"]:
                print(" -", g["q"], "->", r["status"], [s["text"][:60] for s in r["sentences"]])
    out = {names[m]: {k: round(v, 3) for k, v in results[m][0].items()} for m in results}
    (Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=2))
