"""Evaluation harness.

Metrics
  routing   Hit@1, Hit@3, MRR of the correct STW among routed guidelines
  abstain   questions with expected=[] must be refused (no confident route)
  answer    'must_contain' facts present in the final answer text (dose-level exactness)
  grounded  share of answers passing the citation + number verifier
  latency   p50 / p95 retrieval latency (ms)

  python eval/run_eval.py --set fixture      # offline, against data/fixtures (CI)
  python eval/run_eval.py --set routing      # against the full ICMR corpus build
  python eval/run_eval.py --set abstention   # out-of-scope questions, full corpus build
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stwkg.qa.pipeline import QAPipeline  # noqa: E402


def run(path: Path, use_llm: bool) -> dict:
    qa = QAPipeline()
    rows, lat = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        res = qa.ask(item["q"], use_llm=use_llm)
        routed = [g["id"] for g in res["guidelines"]]
        confident = bool(res["evidence"])
        exp = item.get("expected", [])
        rank = next((i + 1 for i, g in enumerate(routed) if g in exp), None) if exp else None
        must = item.get("must_contain", [])
        ans_ok = all(m.lower() in res["answer"].lower() for m in must) if must else None
        lat.append(res["latency_ms"]["retrieval"])
        rows.append({"q": item["q"], "expected": exp, "routed": routed[:3], "rank": rank,
                     "abstained": not confident, "answer_ok": ans_ok,
                     "grounded": (res.get("verification") or {}).get("grounded"), "mode": res["mode"]})
    pos = [r for r in rows if r["expected"]]
    neg = [r for r in rows if not r["expected"]]
    ans = [r for r in rows if r["answer_ok"] is not None]
    rep = {
        "n": len(rows),
        "hit@1": round(sum(r["rank"] == 1 for r in pos) / max(1, len(pos)), 3) if pos else None,
        "hit@3": round(sum(bool(r["rank"]) and r["rank"] <= 3 for r in pos) / max(1, len(pos)), 3) if pos else None,
        "mrr": round(sum(1 / r["rank"] for r in pos if r["rank"]) / max(1, len(pos)), 3) if pos else None,
        "abstain_correct": f"{sum(r['abstained'] for r in neg)}/{len(neg)}",
        "answer_contains_fact": round(sum(r["answer_ok"] for r in ans) / max(1, len(ans)), 3) if ans else None,
        "grounded_rate": round(sum(bool(r["grounded"]) for r in pos) / max(1, len(pos)), 3) if pos else None,
        "latency_ms_p50": round(statistics.median(lat), 1),
        "latency_ms_p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 1),
        "failures": [r for r in rows if (r["expected"] and r["rank"] != 1) or (not r["expected"] and not r["abstained"])
                     or r["answer_ok"] is False],
    }
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["fixture", "routing", "abstention"], default="fixture")
    ap.add_argument("--llm", action="store_true")
    a = ap.parse_args()
    path = ROOT / "eval" / f"{a.set}_questions.jsonl"
    rep = run(path, a.llm)
    out = ROOT / "eval" / f"results_{a.set}.json"
    out.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "failures"}, indent=1))
    for f in rep["failures"]:
        print("FAIL:", f)
