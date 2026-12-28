import os
import pandas as pd
import streamlit as st
from google.genai.errors import ClientError
from streamlit.errors import StreamlitSecretNotFoundError

from agent import (
    DEFAULT_MODEL_ID,
    SAMPLE_ABSTRACT,
    run_offline_demo,
    run_triage_agent,
)
from fetcher import fetch_paper

st.set_page_config(
    page_title="Research Paper Triage Agent",
    page_icon="🧪",
    layout="wide",
)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_fetch_paper(raw_input: str) -> dict:
    """Cache fetched abstracts for 1 hour to stay polite with PubMed/arXiv rate limits."""
    return fetch_paper(raw_input)


def get_api_key(sidebar_key: str) -> str:
    """Resolve Gemini API key: sidebar input -> st.secrets -> environment variable."""
    if sidebar_key.strip():
        return sidebar_key.strip()

    try:
        secret_key = st.secrets.get("GEMINI_API_KEY")
        if secret_key:
            return str(secret_key).strip()
    except (StreamlitSecretNotFoundError, KeyError, FileNotFoundError):
        pass

    return os.getenv("GEMINI_API_KEY", "").strip()


# Initialize per-session state
if "triage_log" not in st.session_state:
    st.session_state.triage_log = []
if "last_run" not in st.session_state:
    st.session_state.last_run = None
if "abstract_text" not in st.session_state:
    st.session_state.abstract_text = SAMPLE_ABSTRACT
if "fetched_paper" not in st.session_state:
    st.session_state.fetched_paper = None

# Sidebar configuration
with st.sidebar:
    st.header("Configuration")
    sidebar_key = st.text_input(
        "Gemini API Key (optional)",
        type="password",
        help="Overrides app secrets if provided. Leave blank to use Streamlit Secrets or env var.",
    )
    model_id = st.text_input(
        "Model ID",
        value=DEFAULT_MODEL_ID,
        help="Switch model IDs if a specific free-tier daily quota is exhausted.",
    )
    max_steps = st.slider("Max agent steps", min_value=2, max_value=8, value=5)

    st.divider()
    active_key = get_api_key(sidebar_key)
    if active_key:
        st.success("API key detected (live mode ready)")
    else:
        st.info("No API key set — use Offline Demo or add a key above.")

# Main header
st.title("Research Paper Triage Agent")
st.caption(
    "Fetches or accepts raw scientific abstracts and verifies math & methodological rigor "
    "with deterministic Python tools."
)

# v2: Fetch paper bar (placed BEFORE text_area so session_state updates cleanly)
f_col1, f_col2 = st.columns([4, 1], vertical_alignment="bottom")
paper_input = f_col1.text_input(
    "Fetch from PubMed or arXiv (optional)",
    placeholder="Paste PMID/URL (e.g. 32678530) or arXiv ID/URL (e.g. 1706.03762)",
)
fetch_clicked = f_col2.button("Fetch Paper", width="stretch")

if fetch_clicked:
    with st.spinner("Fetching abstract..."):
        try:
            paper = cached_fetch_paper(paper_input)
            st.session_state.fetched_paper = paper
            st.session_state.abstract_text = f"{paper['title']}\n\n{paper['abstract']}"
        except ValueError as exc:
            st.error(str(exc))

if st.session_state.fetched_paper:
    p = st.session_state.fetched_paper
    st.caption(
        f"Loaded **{p['source']}** (`{p['paper_id']}`, {p['year']}): "
        f"[{p['title']}]({p['url']})"
    )

# Input panel (bound to session_state.abstract_text)
abstract_text = st.text_area(
    "Paste or review research abstract",
    key="abstract_text",
    height=200,
    placeholder="Paste any scientific abstract here...",
)

col_run, col_demo, col_clear = st.columns([2, 2, 1])
run_live = col_run.button("Run Triage Agent (Live)", type="primary", width="stretch")
run_demo = col_demo.button("Run Offline Demo (0 API calls)", width="stretch")
clear_log = col_clear.button("Clear Log", width="stretch")

if clear_log:
    st.session_state.triage_log = []
    st.session_state.last_run = None
    st.session_state.fetched_paper = None
    st.session_state.abstract_text = SAMPLE_ABSTRACT
    st.rerun()

if run_demo:
    with st.status("Running offline tool pipeline...", expanded=True) as status:
        result = run_offline_demo(st.session_state.triage_log)
        st.session_state.last_run = result
        status.update(label="Offline demo complete (0 API calls used)", state="complete", expanded=False)

if run_live:
    if not abstract_text.strip():
        st.warning("Paste or fetch an abstract before running the agent.")
    elif not active_key:
        st.warning("Add a Gemini API key in the sidebar (or App Secrets), or click **Run Offline Demo**.")
    else:
        with st.status("Running triage agent...", expanded=True) as status:
            try:
                result = run_triage_agent(
                    abstract_text=abstract_text.strip(),
                    api_key=active_key,
                    session_log=st.session_state.triage_log,
                    model_id=model_id.strip() or DEFAULT_MODEL_ID,
                    max_steps=max_steps, 
                    on_progress=status.writen,
                )
                st.session_state.last_run = result
                label = (
                    "Triage complete"
                    if result["status"] == "complete"
                    else f"Stopped at step limit ({max_steps})"
                )
                status.update(
                    label=label,
                    state="complete" if result["status"] == "complete" else "error",
                    expanded=False,
                )
            except ClientError as exc:
                status.update(label="API request failed", state="error", expanded=True)
                if getattr(exc, "code", None) == 429 or "RESOURCE_EXHAUSTED" in str(exc):
                    st.warning(
                        "Daily free-tier API quota reached for this model. Try another model ID "
                        "in the sidebar, wait for the quota reset, or test with **Run Offline Demo**."
                    )
                else:
                    st.error(f"ClientError: {exc}")
            except Exception as exc:
                status.update(label="Unexpected error", state="error", expanded=True)
                st.error(f"Error: {exc}")

# Latest run output
if st.session_state.last_run:
    st.divider()
    left, right = st.columns([3, 2])

    with left:
        st.subheader("Triage Report")
        if st.session_state.triage_log:
            latest = st.session_state.triage_log[-1]
            m1, m2, m3 = st.columns(3)
            m1.metric("Priority", latest["priority"])
            m2.metric("Math Verified", "Yes" if latest["math_verified"] else "No")
            m3.metric("Rigor Flags", len(latest["rigor_flags"]))
        st.markdown(st.session_state.last_run["report"])

    with right:
        st.subheader("Execution Trace")
        with st.expander("Inspect tool calls & deterministic outputs", expanded=True):
            for entry in st.session_state.last_run["steps"]:
                st.markdown(f"**Step {entry['step']} — `{entry['tool']}`**")
                st.json({"args": entry["args"], "response": entry["response"]})

# Persistent session triage log
if st.session_state.triage_log:
    st.divider()
    st.subheader(f"Session Triage Log ({len(st.session_state.triage_log)})")

    display_rows = [
        {
            "title_or_topic": r["title_or_topic"],
            "priority": r["priority"],
            "math_verified": r["math_verified"],
            "rigor_flags": ", ".join(r["rigor_flags"]) if r["rigor_flags"] else "None",
            "summary_note": r["summary_note"],
        }
        for r in st.session_state.triage_log
    ]
    df = pd.DataFrame(display_rows)
    st.dataframe(df, width="stretch", hide_index=True)

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Triage Log (CSV)",
        data=csv_bytes,
        file_name="triage_log.csv",
        mime="text/csv",
        width="stretch",
    )
