"""Streamlit demo UI.  streamlit run src/stwkg/ui/app.py
Talks to the FastAPI service (STWKG_API_URL, default http://localhost:8000)."""
from __future__ import annotations

import os

import httpx
import pandas as pd
import streamlit as st

API = os.getenv("STWKG_API_URL", "http://localhost:8000")
st.set_page_config(page_title="ICMR STW Clinical Q&A", page_icon="⚕️", layout="wide")


@st.cache_data(ttl=300)
def get(path: str, **params):
    return httpx.get(f"{API}{path}", params=params, timeout=30).json()


st.title("ICMR Standard Treatment Workflows — Knowledge-Graph Q&A")
with st.sidebar:
    try:
        stats = get("/graph/stats")
        st.metric("Graph nodes", f"{stats['nodes']:,}")
        st.metric("Relationships", f"{stats['relationships']:,}")
        st.caption("Nodes by label")
        st.dataframe(pd.Series(stats["nodes_by_label"], name="count"), height=330)
    except Exception as exc:
        st.error(f"API not reachable at {API}: {exc}")
    care = st.selectbox("Level of care (optional)", ["", "Community (ASHA/HWC)", "Primary Health Centre",
                                                       "Community Health Centre", "District Hospital",
                                                       "Tertiary / Medical College"])
    use_llm = st.toggle("Use LLM to compose answer", value=True)

examples = ["What is the dose of levetiracetam in status epilepticus?",
            "Child with fever, abdominal pain and bleeding gums — what to do at PHC?",
            "Which uterotonic drugs are used for postpartum haemorrhage?",
            "Red flag signs in epilepsy", "First-line antihypertensive at PHC"]
q = st.text_input("Ask a clinical question", value=examples[0])
cols = st.columns(len(examples))
for c, ex in zip(cols, examples):
    if c.button(ex[:28] + "…", use_container_width=True):
        q = ex

if q:
    with st.spinner("Routing to guideline, traversing graph, composing answer…"):
        res = httpx.post(f"{API}/ask", json={"question": q, "care_level": care or None, "use_llm": use_llm},
                         timeout=120).json()
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Answer")
        st.markdown(res["answer"])
        v = res.get("verification") or {}
        badge = "✅ grounded in cited STW text" if v.get("grounded") else "⚠️ not verified"
        st.caption(f"{badge} · mode: {res['mode']} · retrieval {res['latency_ms']['retrieval']} ms · "
                   f"generation {res['latency_ms']['generation']} ms")
        if res.get("fallback_reason"):
            st.warning(f"Fell back to extractive answer: {res['fallback_reason']}")
        st.info(res["disclaimer"])
    with right:
        st.subheader("Guideline routing")
        for g in res["guidelines"]:
            st.markdown(f"**{g['title']}** · {g['specialty']} · score {g['score']:.2f}  \n"
                        f"ICD-10: {', '.join(g['icd10']) or '—'} · published {g.get('published') or '—'}  \n"
                        f"[source PDF]({g['source_url']})")
            st.caption(" · ".join(g["reasons"]) or "lexical match")
            st.progress(min(1.0, g["score"]))
        st.caption(f"Query analysis: {res['query_analysis']}")
    st.subheader("Evidence (atomic STW statements)")
    if res["evidence"]:
        df = pd.DataFrame(res["evidence"])[["ref", "guideline_title", "care_level", "section", "text", "score"]]
        st.dataframe(df, use_container_width=True, hide_index=True)
