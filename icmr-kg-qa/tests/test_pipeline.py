"""Offline tests: parsing, extraction, graph schema, routing, grounding. Run: pytest -q"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stwkg.build import parse_markdown_dir  # noqa: E402
from stwkg.extract.rules import enrich  # noqa: E402
from stwkg.graph.builder import GraphBuilder  # noqa: E402
from stwkg.graph.store import LocalGraphStore  # noqa: E402
from stwkg.ingest.catalog import seed_catalog  # noqa: E402
from stwkg.parse.structurer import structure  # noqa: E402
from stwkg.qa.answer import verify  # noqa: E402
from stwkg.qa.pipeline import QAPipeline  # noqa: E402
from stwkg.retrieval.router import Evidence  # noqa: E402
from stwkg.schema import CareLevel, SectionType  # noqa: E402

FIX = ROOT / "data" / "fixtures" / "md"


@pytest.fixture(scope="module")
def docs():
    return parse_markdown_dir(FIX)


@pytest.fixture(scope="module")
def qa(docs, tmp_path_factory):
    nodes, edges, _ = GraphBuilder().build(docs, with_icd10=True)
    st = LocalGraphStore(tmp_path_factory.mktemp("g") / "g.json.gz")
    st.upsert_nodes(nodes); st.upsert_edges(edges)
    return QAPipeline(store=st, llm=None)


def test_catalog_unique_ids():
    cat = seed_catalog()
    assert len(cat) >= 150
    assert len({e.id for e in cat}) == len(cat)
    assert not any("_all" in e.filename for e in cat)


def test_care_level_is_sticky_and_referral_unit_is_not_referral_section():
    md = "# X\n## FIRST REFERRAL UNIT / DISTRICT HOSPITAL\n- Carboprost 250 mcg IM every 15 minutes\n- Monitor BP"
    d = enrich(structure(md, gid="x", title="X", specialty="s"))
    sts = list(d.statements())
    assert all(s.care_level in (CareLevel.CHC, CareLevel.DH) for s in sts)
    assert sts[0].section_type == SectionType.DRUG_DOSAGE
    assert d.sections[0].section_type != SectionType.REFERRAL


def test_dosage_extraction(docs):
    epi = next(d for d in docs if d.id == "neurology-epilepsy")
    regs = {(z.drug, z.route) for s in epi.statements() for z in s.dosages}
    assert ("levetiracetam", "intravenous") in regs
    assert ("lorazepam", "intravenous") in regs
    valp = [z for s in epi.statements() for z in s.dosages if z.drug == "sodium valproate" and z.adverse_effects]
    assert valp and "thrombocytopenia" in [a.lower() for a in valp[0].adverse_effects]


def test_volume_not_a_dose():
    d = enrich(structure("# P\n## DEFINITION\n- Blood loss of 500 ml or more", gid="p", title="P", specialty="s"))
    assert next(d.statements()).section_type != SectionType.DRUG_DOSAGE


def test_graph_schema(docs):
    nodes, edges, info = GraphBuilder().build(docs, with_icd10=False)
    labels = {lb for n in nodes for lb in n["labels"]}
    for need in ["Guideline", "Condition", "Section", "Statement", "Drug", "DosageRegimen", "CareLevel", "RedFlag"]:
        assert need in labels
    rels = {e[1] for e in edges}
    for need in ["HAS_SECTION", "AT_CARE_LEVEL", "MENTIONS", "SPECIFIES", "TREATED_WITH", "PRESENTS_WITH", "NEXT"]:
        assert need in rels
    ids = {n["id"] for n in nodes}
    assert all(s in ids and d in ids for s, _, d, _ in edges)


@pytest.mark.parametrize("q,gid", [
    ("dose of levetiracetam in status epilepticus", "neurology-epilepsy"),
    ("petit mal management", "neurology-epilepsy"),                       # ICD-10 ontology synonym
    ("child with fever, bleeding gums and low platelets", "paediatrics-dengue-fever"),  # KG symptom routing
    ("first line antihypertensive", "cardiology-hypertension"),           # drug-class expansion
    ("uterotonic for bleeding after delivery", "obg-postpartum-haemorrhage"),
    ("insulin infusion in DKA", "endocrinology-diabetic-ketoacidosis"),   # abbreviation alias
])
def test_routing(qa, q, gid):
    assert qa.ask(q, use_llm=False)["guidelines"][0]["id"] == gid


def test_abstains_out_of_scope(qa):
    r = qa.ask("how to repair a car gearbox", use_llm=False)
    assert not r["evidence"]


def test_care_level_filter(qa):
    r = qa.ask("dengue treatment at primary health centre", use_llm=False)
    assert r["evidence"][0]["care_level"] in ("Primary Health Centre", "All levels")


def test_verifier_rejects_hallucinated_dose():
    ev = [Evidence("E1", "s1", "g", "G", "sec", "drug_dosage", "PHC", 1, "Amlodipine 5 mg OD", 1.0)]
    assert verify("Start amlodipine 5 mg OD [E1]", ev)["grounded"]
    bad = verify("Start amlodipine 50 mg OD [E1]", ev)
    assert not bad["grounded"] and bad["unsupported_numbers"]
    assert not verify("Start amlodipine 5 mg OD [E9]", ev)["grounded"]


class _StubLLM:
    """Pretends to be an LLM; lets us test the generation + verification path offline."""
    available = True
    model = "stub"

    def __init__(self, reply):
        self.reply = reply

    def chat(self, messages, **kw):
        return self.reply


def test_llm_answer_accepted_when_grounded(qa):
    qa.llm = _StubLLM("- Levetiracetam 20-30 mg/kg IV at 5 mg/kg/min (max 3g) [E1]")
    r = qa.ask("dose of levetiracetam in status epilepticus")
    assert r["mode"] == "llm" and r["verification"]["grounded"]


def test_llm_hallucinated_dose_falls_back_to_extractive(qa):
    qa.llm = _StubLLM("- Give levetiracetam 60 mg/kg IV [E1]")   # 60 mg/kg is not in the STW
    r = qa.ask("dose of levetiracetam in status epilepticus")
    assert r["mode"] == "extractive" and r["fallback_reason"] == "llm answer failed verification"
    assert "20-30 mg/kg" in r["answer"]
    qa.llm = None
