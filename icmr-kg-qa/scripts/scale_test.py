"""Synthetic LOAD test (not a content claim): replicate the fixture STWs N times under new ids to
reach real-corpus scale (~10k statements), then measure build time, index time and query latency."""
import copy
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stwkg.build import parse_markdown_dir  # noqa: E402
from stwkg.graph.builder import GraphBuilder  # noqa: E402
from stwkg.graph.store import LocalGraphStore  # noqa: E402
from stwkg.qa.pipeline import QAPipeline  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 90
base = parse_markdown_dir(ROOT / "data" / "fixtures" / "md")
docs = []
for k in range(N):
    for d in base:
        c = copy.deepcopy(d)
        c.id = f"{d.id}-v{k}"; c.title = f"{d.title} v{k}"; c.condition = f"{d.condition} variant {k}"
        for s in c.sections:
            s.id = s.id.replace(d.id, c.id)
            for st in s.statements:
                st.id = st.id.replace(d.id, c.id)
        docs.append(c)
t = time.perf_counter()
nodes, edges, info = GraphBuilder().build(docs, with_icd10=True)
store = LocalGraphStore(Path("/tmp/scale.json.gz")); store.upsert_nodes(nodes); store.upsert_edges(edges)
tb = time.perf_counter() - t
t = time.perf_counter(); qa = QAPipeline(store=store, llm=None); ti = time.perf_counter() - t
qs = ["dose of levetiracetam in status epilepticus", "child with fever bleeding gums low platelets",
      "first line antihypertensive at PHC", "uterotonic drugs after delivery", "insulin infusion in DKA"] * 10
lat = []
for q in qs:
    t = time.perf_counter(); qa.ask(q, use_llm=False); lat.append((time.perf_counter() - t) * 1000)
st = store.stats()
print({"guidelines": len(docs), "statements": len(qa.index.statements), "nodes": st["nodes"],
       "relationships": st["relationships"], "build_s": round(tb, 1), "index_s": round(ti, 1),
       "query_ms_p50": round(statistics.median(lat), 1), "query_ms_p95": round(sorted(lat)[int(.95 * len(lat)) - 1], 1)})
