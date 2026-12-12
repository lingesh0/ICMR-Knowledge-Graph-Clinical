# Architecture — Knowledge-Graph Clinical Q&A over ICMR Standard Treatment Workflows

## 1. Problem framing

ICMR / DHR publish **about 160 Standard Treatment Workflows (STWs)** across 25 specialties
(listing on icmr.gov.in). Each STW is a dense 1–3 page flowchart PDF with a fixed shape:

* condition title + **ICD-10 code**
* boxes per **level of care**: Community/ASHA → PHC (Medical Officer) → CHC/FRU → District Hospital → Tertiary
* **red-flag signs**, **reasons for referral**
* **drug tables**: drug · starting/maintenance dose · route · frequency · adverse effects
* emergency algorithms (e.g. status epilepticus timeline)

The task has three hard requirements:

| Requirement | How this design meets it |
|---|---|
| Use official ICMR STWs | Seed catalog of 160 individual STW PDFs from icmr.gov.in, plus live re-discovery; bundles and volumes de-duplicated; every node traces back to `SourceDocument` (URL, sha256, publish date) |
| > 14,000 nodes | STW-derived layer (atomic statements, dose regimens, entities, sections): 15,118 nodes on the full corpus, **plus** the WHO ICD-10 ontology layer (12,542 codes) that the STW conditions are linked into. `stwkg stats --min-nodes 14000` enforces it in the ingest job |
| Fetch the *correct* guideline for the question | Dedicated **guideline router** (stage 1) fusing alias, lexical, knowledge-graph and ontology signals, with explainable reasons and abstention, *before* any evidence is retrieved |

The key insight: in clinical Q&A the most dangerous failure is **answering from the wrong
guideline** (e.g. the neonatal sepsis dose for an adult). So routing is a first-class,
separately evaluated stage, not a side effect of top-k chunk similarity.

## 2. System overview

```mermaid
flowchart LR
  subgraph Ingestion [Batch ingestion - nightly / on change]
    A[Catalog<br/>seed + live discovery] --> B[Downloader<br/>async, sha256 manifest]
    B --> C[PDF parser<br/>PyMuPDF layout + tables + OCR fallback]
    C --> D[Structurer<br/>care-level sections, atomic statements]
    D --> E[Extractor<br/>lexicon+regex rules, optional LLM w/ grounding]
    E --> F[Graph builder<br/>entities, dose regimens, condition-level KG edges, entity resolution]
    O[WHO ICD-10 ontology] --> F
    F --> G[(Neo4j / local graph)]
  end
  subgraph Serving [Online Q&A]
    Q[Question] --> QU[Query understanding<br/>intent, care level, population, entities, drug classes]
    QU --> R1[Stage 1: Guideline router<br/>alias + BM25 + KG + ICD-10 (+dense)]
    R1 -->|confident| R2[Stage 2: Evidence retriever<br/>statement scoring + graph expansion]
    R1 -->|low confidence| X[Abstain]
    R2 --> GEN[Grounded generation<br/>LLM w/ citations]
    GEN --> V{Verifier<br/>citations + dose numbers}
    V -->|pass| ANS[Answer + citations + sources]
    V -->|fail / no LLM| EXT[Extractive answer<br/>verbatim STW statements]
  end
  G --> R1
  G --> R2
```

## 3. Knowledge-graph schema

```mermaid
graph LR
  Specialty -->|HAS_GUIDELINE| Guideline
  Guideline -->|DERIVED_FROM| SourceDocument
  Guideline -->|ABOUT| Condition
  Condition -->|CODED_AS| ICD10Code
  ICD10Code -->|ICD_PARENT| ICD10Code
  Guideline -->|HAS_SECTION| Section
  Section -->|AT_CARE_LEVEL| CareLevel
  Section -->|HAS_STATEMENT| Statement
  Statement -->|NEXT| Statement
  Statement -->|MENTIONS| Drug & Investigation & ClinicalFeature & Procedure & Condition
  Statement -->|SPECIFIES| DosageRegimen
  DosageRegimen -->|OF_DRUG| Drug
  Drug -->|HAS_ADVERSE_EFFECT| AdverseEffect
  Statement -->|APPLIES_TO| Population
  Condition -->|PRESENTS_WITH| ClinicalFeature
  Condition -->|TREATED_WITH| Drug
  Condition -->|DIAGNOSED_BY| Investigation
  Guideline -->|RELATED_GUIDELINE| Guideline
```

**Four layers**

1. **Provenance** — Specialty → Guideline → SourceDocument (url, sha256, publish date derived from
   the upload timestamp in the filename). Answers always cite the exact STW and version.
2. **Workflow** — Section (heading, `section_type`, care level) → **Statement** (one bullet / one table
   row) linked in reading order by `NEXT`. Statements carry stacked labels
   (`:Statement:RedFlag`, `:ReferralCriterion`, `:DosageInstruction`, `:DiagnosticStep` …), so
   "all red flags of X" is a one-hop typed lookup.
3. **Entities** — Drug, Investigation, ClinicalFeature, Procedure, Population, AdverseEffect,
   **DosageRegimen** (drug + dose + route + frequency + duration + population, scoped to one STW
   and one care level). Entities are canonicalised (synonyms, abbreviations, INN suffixes) and
   fuzzy-merged across STWs, so `levetiracetam` is one node shared by epilepsy, neonatal seizures …
4. **Knowledge** — Condition-level edges derived from statements by section semantics:
   `PRESENTS_WITH` (from clinical-feature / red-flag / diagnosis sections), `TREATED_WITH` (from
   treatment / dosage / emergency sections, with care level), `DIAGNOSED_BY`. Each carries a weight
   and the evidence statement ids. This layer is what makes symptom-only questions routable
   ("fever + bleeding gums + low platelets" → dengue) and supports drug → conditions queries.
5. **Ontology** — WHO ICD-10 2019 (22 chapters → 274 blocks → 2,050 categories → 10,196
   subcategories). Conditions link via `CODED_AS` (printed on the STW, or auto-coded by fuzzy
   description match). Descendant descriptions become *weak router aliases* ("petit mal" → G40.x →
   Epilepsy STW) and give a standard join key for EHR / claims integration.

**Why atomic statements instead of 512-token chunks?** STWs are already written as atomic clinical
instructions. A statement is a whole recommendation, carries its care level and section type, and
gives precise citations ("District Hospital › AED table › Levetiracetam row"). Chunking would mix
PHC and tertiary instructions in one context window, which is how wrong-level answers happen.

**Measured node count (full corpus)**: 27,693 nodes, of which 15,118 come from the STWs and 12,575 are
ICD10Code nodes. Raw output: [graph_stats.json](../../docs/results/graph_stats.json). The ingest job fails
if the count is under 14,000 (`stats --min-nodes 14000`).

## 4. Ingestion pipeline

| Stage | Module | Details |
|---|---|---|
| Catalog | `ingest/catalog.py` | 160 seed STWs grouped by specialty (Dec 2026 snapshot of the ICMR listing) + `discover()` re-scrapes the listing for new or updated PDFs. Excludes `*_all.pdf`, volume compilations (including the 32-page TB compilation) and manuals (duplicates). Title overrides for concatenated filenames. Newest upload wins on id collision (STW revisions). |
| Download | `ingest/download.py` | async httpx, concurrency 4, retries with backoff, `%PDF` magic check, sha256 manifest → idempotent re-runs. |
| Parse | `parse/pdf_parser.py` | PyMuPDF `get_text("dict")`: headings from font size / bold / upper-case ratio; bullets (•, ●, ·, o, ➢ …); `find_tables()` for drug tables, **interleaved in reading order** so a table keeps its section context; text inside table boxes de-duplicated by overlap ratio; boilerplate disclaimer removed; OCR (Tesseract) for scanned pages with < 40 chars of text. Output: a tiny markdown dialect (`##`, `-`, `|`). |
| Structure | `parse/structurer.py` | Care level is **sticky** (everything under "PRIMARY HEALTH CENTRE" stays PHC until the next care-level heading). Care-level phrases are stripped before section typing ("First *Referral* Unit" is a place, not a referral section). Inline labels (`**Laboratory investigations:** CBC, LFT`) become typed statements. Table header rows label the cells of later rows (`Drug: …; Dose: …; Adverse effects: …`). Wrapped lines are merged. ICD-10 codes extracted. |
| Extract (rules) | `extract/rules.py`, `extract/lexicon.py` | ~436 drug terms (NLEM-based generics + synonyms) + 25 abbreviations (`VPA`, `PCM`, `ORS`) + INN-suffix detection for unseen drugs; 76 investigation concepts / 300 surface forms; 75 clinical-feature concepts / 251 forms; 56 procedures / 167 forms; populations (incl. ages like "3-day-old"). Dose regex captures dose (all values in a window), route (incl. *preceding* routes like "IV Lorazepam"), frequency (OD/BD/TDS/HS → normalised), duration, adverse-effect column. A statement is typed `drug_dosage` only if it has drug + dose ("500 ml blood loss" is not a dose). |
| Extract (LLM, optional) | `extract/llm_extract.py` | One call per section (~600 calls total, fits Groq free tier), JSON mode, cached by content hash. **Grounding guard**: an entity is accepted only if it fuzzily occurs in the source statement, so the LLM can label text but cannot inject facts. |
| Build | `graph/builder.py`, `graph/ontology.py` | Deterministic ids (`drug:levetiracetam`, `dose:<gid>:<drug>:<hash>`), edge weights and evidence lists, cross-STW condition linking (`RELATED_GUIDELINE`), fuzzy entity resolution, ICD-10 layer + auto-coding. |
| Load | `graph/store.py`, `graph/neo4j_store.py` | Same interface for both backends. Neo4j: one `:Entity(id)` uniqueness constraint for all MERGEs, stacked specific labels, batched `UNWIND … MERGE` (idempotent upserts), full-text indexes on statement text and entity names. |

## 5. Retrieval and answering

### 5.1 Query understanding (`retrieval/query.py`), no LLM needed
* **Intents** → section types: dosage, treatment, investigations, red flags, referral, clinical
  features, prevention, follow-up, emergency, diagnosis (multi-label, with expansion, e.g. treatment ⇒ dosage).
* **Care level** ("at PHC", "district hospital", "ASHA").
* **Population** (child / neonate / pregnant / postpartum / elderly, including ages "6 year old").
* **Entities** via the same lexicon as ingestion (so "fits" ⇒ `seizures`, "CBC" ⇒ `complete blood count`),
  plus **drug-class expansion** ("antihypertensive" ⇒ amlodipine, telmisartan …; "uterotonic" ⇒ oxytocin, misoprostol …).

### 5.2 Stage 1: Guideline router (`retrieval/router.py`)
Four signals, each normalised to 0–1 and combined with weights, then population priors:

| Signal | What it catches | Example |
|---|---|---|
| **alias** (0.45) | condition name, title, curated lay synonyms, ICD code; fuzzy for typos; ICD-10 subtree terms as weaker aliases | "high BP" → Hypertension; "G40.3" / "petit mal" → Epilepsy |
| **lexical** (0.30) | BM25 over each guideline's profile (title ×3 + all statements + ICD terms), **calibrated** against the query's IDF mass so weak absolute matches can't dominate | long free-text questions |
| **graph** (0.25) | question entities → `Condition-[PRESENTS_WITH/TREATED_WITH/DIAGNOSED_BY]->entity`, IDF-weighted so specific findings count more than "fever" | "child, fever, bleeding gums, falling platelets" → Dengue (no disease named; works on fixtures, fails on the full corpus, see README limitations) |
| dense (0.15, optional) | embedding similarity (bge-small) of best statement | paraphrases |

Priors: child/neonate in question ×1.25 for paediatric/neonatal STWs (×0.9 others); pregnancy ×1.2 for OBG.
Secondary guidelines are kept only if ≥ 60 % of the winner's score (multi-condition questions).
If the top score < `min_route_confidence` the system abstains. On the full corpus this threshold is too
low: it abstained on 1 of 10 out-of-scope questions.
Every routed guideline returns human-readable `reasons` (e.g. `KG: condition linked to drug 'oxytocin'`).

### 5.3 Stage 2: Evidence retriever
Scores only statements of the routed STWs:
`0.55·BM25 (+0.35·dense) + intent fit (+0.35 primary / +0.18 related) + care-level fit (+0.30 / +0.08 all-levels / −0.12 other)
+ population fit (+0.12) + entity overlap (drugs/tests +0.2 each; symptoms only for presentation questions)`, scaled by guideline confidence.
**Graph expansion** for safety intents: red-flag / referral / emergency questions return the complete
typed list from the graph (a red-flag list must never be truncated by top-k).

### 5.4 Generation and verification (`qa/answer.py`)
* LLM (any OpenAI-compatible endpoint: Groq free tier, Ollama, OpenRouter) gets only the evidence,
  labelled `[E1]…[En]` with STW, care level and section; temperature 0; must cite every bullet,
  copy doses verbatim, say which care level applies, and say "not covered" when it isn't.
* **Verifier**: rejects answers with unknown citations or any number+unit (`mg`, `mcg`, `ml`, `IU`,
  `mmHg`, `%` …) that does not occur in the cited statements, which catches hallucinated or
  converted doses.
  Limit: the number is matched as a substring of the cited text, so "50" passes against "250mg", and
  route and frequency are not checked.
* **Fallback**: on rejection, LLM error or no key, it returns a deterministic **extractive answer**
  built from verbatim STW statements grouped by STW → section → care level. The system never emits
  an unsourced clinical statement. Every response carries a decision-support disclaimer.

## 6. Production concerns

| Concern | Approach |
|---|---|
| Freshness | Nightly job: `catalog --live` → `download` (sha256 diff) → rebuild only changed STWs (ids are deterministic, MERGE upserts). `published` date on every guideline; newest revision wins. |
| Serving | FastAPI (stateless, 2+ workers) with in-memory retrieval index rebuilt from the graph at start-up (2.84 s at 11,843 statements); Neo4j is the source of truth and serves traversal and Cypher analytics. Real corpus: **27,693 nodes / 52,566 rels / 11,843 statements → retrieval p50 2.7 ms, p95 4.0 ms** (`eval/run_eval.py`). LLM latency dominates (~0.5–2 s on Groq). |
| Scale-out | The index is read-only → horizontal API replicas. If the corpus grows 10×: move statement search to Neo4j vector + full-text indexes or OpenSearch; keep the router in memory (it is per-guideline, small). |
| Safety | Two-stage routing with abstention; care-level and population-aware evidence; verbatim-dose verifier; extractive fallback; disclaimer; no patient data stored (questions are logged without identifiers, configurable). |
| Observability | Structured logs per request (routed ids, mode, grounded flag, latency); `X-Response-Time-ms` header; `/health` shows index size and LLM status; parse report (`parse_report.json`) flags STWs with few statements or OCR pages for manual QA. |
| Quality gates | `pytest` (16 tests: parsing edge cases, schema invariants, routing, abstention, verifier, LLM fallback with a stub model) + fixture eval in CI; full-corpus routing eval (59 questions across 25 specialties, Hit@1 / Hit@3 / MRR) after each rebuild. |
| Cost | Zero-cost default stack: PyMuPDF, rank-bm25, rapidfuzz, networkx/Neo4j Community, Groq free tier or local Ollama. LLM extraction optional and cached. |
| Security | Secrets via env/.env; read-only API; CORS configurable; Neo4j credentials not baked into images. |

## 7. Design trade-offs (what I'd say in the interview)

* **Rules-first extraction, LLM optional.** Deterministic, reproducible and auditable (important for
  clinical content), fast, free. The LLM adds recall, and the grounding check keeps it from adding facts.
* **Graph and text together, not graph only.** Pure KGQA (text→Cypher) is brittle for free-text clinical
  questions; pure vector RAG picks the wrong guideline. Here the KG does what graphs are good at
  (routing by findings, typed lists, care-level structure, provenance, cross-guideline links), and
  BM25 handles wording.
* **Router before retriever.** Makes the "correct guideline" requirement measurable (Hit@1) and
  prevents cross-guideline contamination of the context.
* **Extractive fallback.** A slightly less fluent answer beats a fluent wrong dose.
* **Local backend.** Same code path with zero infrastructure, so reviewers can run it in one command;
  Neo4j for production.

## 8. Roadmap
1. Dense + cross-encoder reranking (bge-reranker) once HuggingFace access is available; benchmark vs BM25.
2. Flowchart-arrow parsing (vector graphics) to add explicit `NEXT_IF {condition}` decision edges.
3. Text-to-Cypher tool for analytical questions ("which STWs use ceftriaxone at PHC?"), with guarded templates.
4. Hindi / regional-language queries (Bhashini / IndicTrans2) mapped onto the same graph.
5. Clinician review UI: flag wrong extractions → corrections feed back into the lexicon.
