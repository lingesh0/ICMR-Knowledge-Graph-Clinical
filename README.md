# ICMR STW Knowledge-Graph Clinical Q&A

A production-style pipeline that turns the **official ICMR Standard Treatment Workflows**
(161 STW PDFs, 25 specialties, stw.icmr.org.in) into a **clinical knowledge graph** and answers
clinical questions by **first routing to the correct guideline**, then retrieving care-level-aware
evidence and generating a **cited, dose-verified** answer.

```
question ─► query understanding ─► GUIDELINE ROUTER ─► evidence retriever ─► LLM answer ─► verifier ─► cited answer
            intent · care level      alias + BM25 +       statements of the      (optional)    doses must      (or extractive
            population · entities    KG + ICD-10          chosen STW only                      match source     fallback)
```

* **Graph:** Specialty → Guideline → Section (care level) → atomic Statement → Drug / DosageRegimen /
  Investigation / ClinicalFeature / Procedure / Population, plus condition-level knowledge edges
  (`PRESENTS_WITH`, `TREATED_WITH`, `DIAGNOSED_BY`) and the **WHO ICD-10 ontology** (12,542 codes).
  Expected **~28–38k nodes** on the full corpus (≥ 14,000 enforced by `make stats`).
* **Correct guideline:** a dedicated, explainable router fusing 4 signals, with abstention when unsure.
* **Safety:** answers cite STW statements; any dose or number not present in the cited text is rejected
  and replaced by a verbatim extractive answer.
* **Zero-cost stack:** PyMuPDF · rank-bm25 · rapidfuzz · networkx **or Neo4j** · FastAPI · Streamlit ·
  Groq free tier / local Ollama (optional, and it works without any LLM).

Full design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## Results so far

| Check | Result |
|---|---|
| Unit / integration tests | **16 / 16 pass** (parsing edge cases, schema invariants, routing, abstention, verifier, LLM fallback with stub model) |
| Fixture eval (6 STWs, 20 questions incl. 1 out-of-scope) | **Hit@1 1.00 · MRR 1.00 · abstention 1/1 · exact dose/fact in answer 1.00 · grounded 1.00** |
| PDF path | Fixtures rendered to real PDFs and re-parsed: same sections, statements, ICD codes and dose regimens as the source |
| Load test (synthetic, real-corpus scale) | 29.7k nodes · 72k relationships · 9.6k statements → build 1.9 s, index 2.2 s, **retrieval p50 3.3 ms / p95 5.6 ms** (2 vCPU) |
| Full-corpus routing eval | 59 questions across all specialties in `eval/routing_questions.jsonl`; run `make eval` after `make all` |

> The build sandbox had no access to icmr.gov.in, so the numbers above use fixtures (one condensed from
> the real Epilepsy STW, others clearly marked synthetic). Running `make all` on any normal internet
> connection downloads and processes the real corpus.

---

## Quick start (local, no Docker, no LLM needed)

```bash
pip install -r requirements.txt
export PYTHONPATH=src

make all          # catalog --live → download 161 PDFs → parse → extract → build graph → assert ≥14k nodes
make eval         # routing accuracy on the real corpus (Hit@1 / Hit@3 / MRR)
make ask Q="What is the dose of levetiracetam in status epilepticus?"
make api          # http://localhost:8000/docs
make ui           # http://localhost:8501
```

Offline demo (no internet): `make fixtures && make eval-fixture && make api`.

### Enable LLM answers (free)
```bash
cp .env.example .env     # set STWKG_LLM_API_KEY=<groq key>   (or point STWKG_LLM_BASE_URL at Ollama)
make build-llm           # optional: LLM-assisted extraction (cached, grounding-checked)
```

### Production stack with Neo4j
```bash
docker compose up -d neo4j
docker compose run --rm ingest        # download, parse, load Neo4j, fail if < 14,000 nodes
docker compose up -d api ui           # API :8000, UI :8501, Neo4j browser :7474
```

---

## API

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"Uterotonic drugs for bleeding after delivery","care_level":"Primary Health Centre"}'
```
Response: `answer`, `mode` (llm | extractive), `guidelines` (routed STWs with score, **reasons**, ICD-10,
source PDF, publish date), `evidence` (statement ids, care level, section, page), `verification`
(citations, unsupported numbers), `latency_ms`.

Other endpoints: `GET /guidelines`, `GET /guidelines/{id}`, `GET /graph/stats`,
`GET /graph/neighborhood?node_id=cond:epilepsy`, `GET /health`.

## Example Cypher (Neo4j browser)

```cypher
// First-line drugs for a condition at PHC, with doses
MATCH (g:Guideline)-[:ABOUT]->(:Condition {name:'epilepsy'})
MATCH (g)-[:HAS_SECTION]->(s)-[:AT_CARE_LEVEL]->(:CareLevel {name:'Primary Health Centre'})
MATCH (s)-[:HAS_STATEMENT]->(st)-[:SPECIFIES]->(d:DosageRegimen)-[:OF_DRUG]->(drug)
RETURN drug.name, d.dose, d.route, d.frequency, st.text;

// Which STWs present with these findings? (symptom → guideline routing in pure graph)
MATCH (f:ClinicalFeature)<-[p:PRESENTS_WITH]-(c:Condition)<-[:ABOUT]-(g:Guideline)
WHERE f.name IN ['fever','bleeding','abdominal pain']
RETURN g.title, count(f) AS matched, sum(p.weight) AS w ORDER BY matched DESC, w DESC LIMIT 5;

// Every red flag across paediatric STWs
MATCH (:Specialty {name:'Paediatrics'})-[:HAS_GUIDELINE]->(g)-[:HAS_SECTION]->()-[:HAS_STATEMENT]->(r:RedFlag)
RETURN g.title, collect(r.text);
```

## Repository layout

```
src/stwkg/
  ingest/    catalog.py (161 STW sources + live discovery) · download.py (async, sha256 manifest)
  parse/     pdf_parser.py (layout, tables, OCR) · structurer.py (care-level sections → statements)
  extract/   lexicon.py (drugs, tests, features, procedures, aliases) · rules.py (doses, routes, AEs) · llm_extract.py
  graph/     builder.py (4-layer KG) · ontology.py (ICD-10) · store.py (local) · neo4j_store.py
  retrieval/ query.py (intent, care level, population) · index.py · router.py (guideline router + evidence)
  qa/        llm.py (OpenAI-compatible) · answer.py (prompt, verifier, extractive) · pipeline.py
  api/main.py · ui/app.py · build.py · cli.py
eval/        routing_questions.jsonl (59, real corpus) · fixture_questions.jsonl · run_eval.py
tests/       test_pipeline.py
scripts/     make_fixture_pdfs.py · scale_test.py
data/        catalog/ · fixtures/ · raw/ (PDFs) · processed/ (parsed docs, graph, stats, parse report)
```

## 5-minute interview demo script
1. `make stats` → node/relationship counts by label (STW layer vs ontology layer shown separately).
2. Ask **"A 6 year old has fever, bleeding gums and falling platelets — what to do at PHC?"**: no disease
   named, routed to Dengue via KG `PRESENTS_WITH` edges, child prior, PHC-level evidence first.
3. Ask **"petit mal management"**: routed through the ICD-10 subtree (G40.x) to Epilepsy.
4. Ask **"dose of levetiracetam in status epilepticus"**: exact dose row with citation; show the
   verifier rejecting a stub LLM's hallucinated 60 mg/kg (`tests/test_pipeline.py`).
5. Ask something out of scope: the system abstains instead of guessing.
6. Open Neo4j browser: run the symptom → guideline Cypher above.

*Decision support only. Content belongs to ICMR / DHR; always defer to the treating physician and the
latest STW at stw.icmr.org.in.*
