# ICMR STW Knowledge-Graph Clinical Q&A

## Results on the real ICMR corpus

| Measure | Result | Raw output |
|---|---|---|
| STW PDFs downloaded / parsed / failed | **160 / 160 / 0** (166 pages, 0 pages needed OCR) | [pipeline run](docs/results/pipeline_run.txt), [parse report](docs/results/parse_report.json) |
| Total graph nodes | **27,693** | [graph stats](docs/results/graph_stats.json) |
| Nodes from the STW guidelines alone (no ICD-10 nodes at all) | **15,118** | [graph stats](docs/results/graph_stats.json) |
| Relationships | **52,566** (12,544 of them are the ICD-10 hierarchy) | [graph stats](docs/results/graph_stats.json) |
| Statements | **11,843** (10,127 distinct texts) | [graph stats](docs/results/graph_stats.json) |
| Guideline routing, 59 questions | **Hit@1 0.814 · Hit@3 0.864 · MRR 0.833** | [routing eval](docs/results/routing_eval.txt) |
| Abstention, 10 out-of-scope questions | **1 / 10** (weak, see [Known limitations](#known-limitations)) | [abstention eval](docs/results/abstention_eval.txt) |
| Retrieval latency (routing + evidence) | **p50 2.7 ms · p95 4.0 ms**, after the index is loaded | [routing eval](docs/results/routing_eval.txt) |
| Tests | **16 / 16 pass** | [test log](docs/results/tests.txt) |

Measured on Windows 11 with Python 3.10.11, the local (networkx) graph backend and no LLM
(extractive answers). The source PDFs come from the
[ICMR STW listing](https://www.icmr.gov.in/standard-treatment-workflows-stws); the URL and SHA-256 of
each one is in [pdf_manifest.json](docs/results/pdf_manifest.json).

---

A pipeline that turns the **ICMR Standard Treatment Workflows** (160 STW PDFs, 25 specialties) into a
**clinical knowledge graph** and answers clinical questions by **first routing to a guideline**, then
retrieving care-level-aware evidence and returning a **cited** answer.

```
question ─► query understanding ─► GUIDELINE ROUTER ─► evidence retriever ─► LLM answer ─► verifier ─► cited answer
            intent · care level      alias + BM25 +       statements of the      (optional)    numbers checked    (or extractive
            population · entities    KG + ICD-10          routed STWs only                     against source     fallback)
```

* **Graph:** Specialty → Guideline → Section (care level) → atomic Statement → Drug / DosageRegimen /
  Investigation / ClinicalFeature / Procedure / Population, plus condition-level knowledge edges
  (`PRESENTS_WITH`, `TREATED_WITH`, `DIAGNOSED_BY`) and the **WHO ICD-10 ontology**.
* **Routing:** an explainable router fusing alias, BM25 and knowledge-graph signals (dense embeddings optional).
* **Grounding:** answers cite STW statements. An LLM answer with an unknown citation, or a number that
  does not appear in the cited text, is replaced by a verbatim extractive answer.
* **Zero-cost stack:** PyMuPDF · rank-bm25 · rapidfuzz · networkx (or Neo4j) · FastAPI · Streamlit ·
  optional Groq or Ollama.

Design details: [ARCHITECTURE.md](icmr-kg-qa/docs/ARCHITECTURE.md)

## Node and relationship counts

| STW layer | Nodes |
|---|---:|
| Statement | 11,843 |
| Section | 1,658 |
| DosageRegimen | 540 |
| Drug | 299 |
| Guideline | 160 |
| SourceDocument | 160 |
| Condition | 158 |
| ClinicalFeature | 75 |
| Investigation | 74 |
| AdverseEffect | 60 |
| Procedure | 53 |
| Specialty | 25 |
| Population | 8 |
| CareLevel | 5 |
| **STW layer total** | **15,118** |

| ICD-10 ontology layer | Nodes |
|---|---:|
| WHO ICD-10 codes | 12,542 |
| Codes printed on STWs that are not in the WHO list | 33 |
| **ICD10Code total** | **12,575** |

| Relationship | Count | Relationship | Count |
|---|---:|---|---:|
| ICD_PARENT | 12,544 | DIAGNOSED_BY | 643 |
| HAS_STATEMENT | 11,843 | PRESENTS_WITH | 642 |
| NEXT | 11,683 | SPECIFIES | 553 |
| MENTIONS | 7,852 | OF_DRUG | 540 |
| HAS_SECTION | 1,658 | RELATED_GUIDELINE | 514 |
| AT_CARE_LEVEL | 1,658 | HAS_GUIDELINE | 160 |
| TREATED_WITH | 928 | DERIVED_FROM | 160 |
| APPLIES_TO | 795 | ABOUT | 160 |
| HAS_ADVERSE_EFFECT | 79 | CODED_AS | 154 |

`graph_stats.json` also reports `stw_derived_nodes: 15293`. That figure includes 175 ICD10Code nodes
created from codes printed on the STWs; 15,118 above excludes them.

---

## Reproduce it

All commands run from the `icmr-kg-qa/` folder.

**Linux / macOS**
```bash
cd icmr-kg-qa
pip install -r requirements.txt
export PYTHONPATH=src

make all          # catalog --live → download 160 PDFs → parse → extract → build graph → assert ≥14k nodes
make eval         # routing accuracy on the real corpus (Hit@1 / Hit@3 / MRR)
make ask Q="What is the dose of levetiracetam in status epilepticus?"
make api          # http://localhost:8000/docs
make ui           # http://localhost:8501 (needs the API running)
```

**Windows (PowerShell, no `make` needed)**
```powershell
cd icmr-kg-qa
py -3.10 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"; $env:PYTHONIOENCODING = "utf-8"

.venv\Scripts\python -m stwkg.cli catalog --live
.venv\Scripts\python -m stwkg.cli download
.venv\Scripts\python -m stwkg.cli build
.venv\Scripts\python -m stwkg.cli stats --min-nodes 14000
.venv\Scripts\python eval\run_eval.py --set routing
.venv\Scripts\python eval\run_eval.py --set abstention
.venv\Scripts\python -m pytest -q tests
.venv\Scripts\python -m uvicorn stwkg.api.main:app --port 8000     # terminal 1
.venv\Scripts\python -m streamlit run src\stwkg\ui\app.py          # terminal 2
```

The full pipeline run behind the numbers above took 241 s and downloaded about 190 MB.

> **Windows Smart App Control:** if importing PyMuPDF fails with *"An Application Control policy has
> blocked this file"*, install the release used for these results:
> `.venv\Scripts\python -m pip install pymupdf==1.27.2.3`

### Offline demo (no internet)
`make fixtures && make eval-fixture && make api` builds a small graph from 6 sample STWs (one condensed
from the real Epilepsy STW, the others marked synthetic). On Windows:
`python -m stwkg.cli fixtures` then `python eval\run_eval.py --set fixture`. Its scores are **not**
corpus results. It overwrites the graph in `data/processed/`, so run `build` again afterwards.

### Optional: LLM answers
```bash
cp .env.example .env     # set STWKG_LLM_API_KEY=<groq key>   (or point STWKG_LLM_BASE_URL at Ollama)
make build-llm           # optional LLM-assisted extraction (cached, grounding-checked)
```
The results above were measured without an LLM.

### Optional: Neo4j with Docker
```bash
docker compose up -d neo4j
docker compose run --rm ingest        # download, parse, load Neo4j, fail if < 14,000 nodes
docker compose up -d api ui           # API :8000, UI :8501, Neo4j browser :7474
```
The Neo4j path was not exercised for the results above.

---

## Screenshots

| Ask a question | Answer with citations |
|---|---|
| ![Ask screen](docs/screenshots/ask.png) | ![Answer with citations](docs/screenshots/answer-citations.png) |

![Neo4j graph view](docs/screenshots/neo4j-graph.png)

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
icmr-kg-qa/
  src/stwkg/
    ingest/    catalog.py (160 STW sources + live discovery) · download.py (async, sha256 manifest)
    parse/     pdf_parser.py (layout, tables, OCR) · structurer.py (care-level sections → statements)
    extract/   lexicon.py (drugs, tests, features, procedures, aliases) · rules.py (doses, routes, AEs) · llm_extract.py
    graph/     builder.py (4-layer KG) · ontology.py (ICD-10) · store.py (local) · neo4j_store.py
    retrieval/ query.py (intent, care level, population) · index.py · router.py (guideline router + evidence)
    qa/        llm.py (OpenAI-compatible) · answer.py (prompt, verifier, extractive) · pipeline.py
    api/main.py · ui/app.py · build.py · cli.py
  eval/        routing_questions.jsonl (59) · abstention_questions.jsonl (10) · fixture_questions.jsonl · run_eval.py
  tests/       test_pipeline.py
  scripts/     make_fixture_pdfs.py · scale_test.py
  data/        catalog/ · fixtures/ · raw/ (PDFs, not committed) · processed/ (graph, not committed)
docs/          results/ (raw outputs) · screenshots/
```

## 5-minute demo script
1. `stats` → node and relationship counts by label.
2. Ask **"Uterotonic drugs for bleeding after delivery"**: routed to Postpartum Haemorrhage, with cited
   oxytocin, misoprostol and carboprost doses.
3. Ask **"petit mal management"**: routed through the ICD-10 synonym to Epilepsy.
4. Ask **"dose of levetiracetam in status epilepticus"**: cited dose rows; the test suite shows the
   verifier rejecting a stub LLM's hallucinated 60 mg/kg
   ([test_pipeline.py](icmr-kg-qa/tests/test_pipeline.py)).
5. Show a failure: **"A 6 year old has fever, bleeding gums and falling platelets — what to do at PHC?"**
   routes to *Fever in Children* rather than *Dengue*, because the generic word "fever" dominates.
6. Neo4j browser: run the symptom → guideline Cypher above.

Output of the five questions from the original script: [demo_questions.txt](docs/results/demo_questions.txt)

## Known limitations

* **Abstention does not work reliably.** On the full corpus, 9 of 10 out-of-scope questions were answered
  from an unrelated guideline ("how to repair a car gearbox" returns hernia-repair text). The threshold
  was set on the small fixture set.
* **Routing misses.** 11 of 59 questions do not rank an expected guideline first. Generic words
  ("fever", "headache", "sugar", "hand", "jaundice") can outweigh the specific findings.
* **The number check is loose.** It matches substrings, so "50 mg" passes if the cited text contains
  "250mg". It does not check route or frequency.
* **PDF text is noisy.** Flowcharts are segmented line by line: 4,021 of 11,843 statements are under
  25 characters, and some drug-table cells are interleaved with vertical label text.
* **Not clinically validated.** Routing questions were written for this project, and answer correctness
  was not reviewed by a clinician.

*Decision support only. Content belongs to ICMR / DHR; always defer to the treating physician and the
latest STW from ICMR.*
