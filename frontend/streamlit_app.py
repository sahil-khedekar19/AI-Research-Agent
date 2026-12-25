"""Streamlit research dashboard."""

import time

import httpx
import streamlit as st

API_URL = st.sidebar.text_input("Backend URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="AI Research Agent", page_icon="🔎", layout="wide")
st.title("AI Research Agent")
st.caption("Research questions, evidence-backed findings, and source-linked reports.")

with st.sidebar:
    st.subheader("Research history")
    try:
        history_response = httpx.get(f"{API_URL}/api/history", timeout=5)
        history_response.raise_for_status()
        for item in history_response.json():
            label = f"{item['query'][:52]} · {item['status']}"
            if st.button(label, key=f"history-{item['id']}", use_container_width=True):
                st.session_state["research_id"] = item["id"]
    except httpx.HTTPError:
        st.info("Start the API to load saved research history.")

question = st.text_area(
    "Research question",
    placeholder="What are the latest developments in Agentic AI?",
    height=100,
)
depth = st.selectbox("Research depth", ["quick", "standard", "deep"], index=1)
if st.button("Start Research", type="primary", disabled=len(question.strip()) < 5):
    try:
        response = httpx.post(
            f"{API_URL}/api/research",
            json={"query": question.strip(), "depth": depth},
            timeout=10,
        )
        response.raise_for_status()
        st.session_state["research_id"] = response.json()["id"]
        st.session_state.pop("last_result", None)
    except httpx.HTTPError as exc:
        st.error(f"Could not start research: {exc}")

research_id = st.session_state.get("research_id")
if research_id:
    status_area = st.empty()
    progress = st.progress(0)
    result = st.session_state.get("last_result")
    if not result or result.get("status") not in {"completed", "failed"}:
        for attempt in range(120):
            try:
                response = httpx.get(
                    f"{API_URL}/api/research/{research_id}", timeout=10
                )
                response.raise_for_status()
                result = response.json()
                st.session_state["last_result"] = result
            except httpx.HTTPError as exc:
                status_area.error(f"Could not retrieve research status: {exc}")
                break
            if result["status"] == "completed":
                progress.progress(100)
                status_area.success("Research complete")
                break
            if result["status"] == "failed":
                status_area.error(result.get("error") or "Research failed")
                break
            progress.progress(min(95, 5 + attempt))
            status_area.info(f"Research in progress: {result['status']}")
            time.sleep(1)
        else:
            status_area.warning("Research is still running. Refresh to check again.")

    if result:
        if result.get("plan"):
            with st.expander("Research plan", expanded=True):
                for step in result["plan"]:
                    st.markdown(f"- {step}")
        if result.get("sources"):
            st.subheader(f"Sources collected ({len(result['sources'])})")
            for index, source in enumerate(result["sources"], start=1):
                demo_note = " · Demo placeholder — not fetched" if source["is_demo"] else ""
                with st.expander(f"[S{index}] {source['title']}{demo_note}"):
                    st.markdown(f"[Open source]({source['url']})")
                    st.caption(source.get("content", "")[:1_200])
        if result.get("report"):
            st.subheader("Final report")
            st.markdown(result["report"])
            left, right = st.columns(2)
            left.link_button(
                "Download Markdown",
                f"{API_URL}/api/research/{research_id}/export?format=markdown",
            )
            right.link_button(
                "Download PDF",
                f"{API_URL}/api/research/{research_id}/export?format=pdf",
            )
            execution = result.get("execution") or {}
            if execution.get("duration_seconds") is not None:
                st.caption(
                    f"Completed in {execution['duration_seconds']:.1f}s · "
                    f"Tokens: {execution.get('prompt_tokens') or 0} prompt / "
                    f"{execution.get('completion_tokens') or 0} completion"
                )
