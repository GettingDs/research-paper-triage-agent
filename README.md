# Research Paper Triage Agent

An AI agent that reads raw scientific abstracts, extracts quantitative and methodological claims, and verifies them with deterministic Python tools before assigning a triage priority (`Pass`, `Review`, or `Reject`).

**Live App:** [research-paper-triage-agent-cgmqgrvjqbmffcukzdkphu.streamlit.app](https://research-paper-triage-agent-cgmqgrvjqbmffcukzdkphu.streamlit.app)

---

## Why Hybrid LLM + Deterministic Tools?

Large language models excel at parsing unstructured scientific prose, but they are unreliable at arithmetic and strict rule enforcement. This project separates those responsibilities:

1. **LLM (Gemini via `google-genai`)** parses the abstract, identifies study design and reported numbers, chooses which tools to call, and writes the final triage report grounded in tool outputs.
2. **Deterministic Python tools (`tools.py`)** run exact percentage arithmetic, enforce methodological rigor rules, and validate schema constraints.

---

## Features

* **Quantitative Claim Verification:** Checks reported percentages against `(part / total) * 100` with a configurable rounding tolerance (`±0.5%` default) and zero-denominator guards.
* **Methodological Rigor Audit:** Flags missing sample sizes, small sample sizes (`n < 30`), missing control groups (exempting systematic reviews/meta-analyses), and causal claims made from non-experimental designs.
* **Bounded Agent Loop & Resilience:** Manual tool-calling loop capped at `max_steps` (default `5`) with exponential backoff retries for transient `5xx` API errors.
* **Transparent Execution Trace:** Inspect every tool call, argument payload, and deterministic tool output alongside the final report.
* **Offline Demo Mode (0 API Calls):** Runs the deterministic Python pipeline directly on a sample abstract so visitors can test the full workflow without an API key.
* **Session-Safe Logging & CSV Export:** Stores triaged papers in per-user `st.session_state` and exports the session table to `triage_log.csv`.

---

## Tool Architecture

| Tool | Purpose | Deterministic Checks |
| :--- | :--- | :--- |
| `verify_percentage_claim` | Audits numeric consistency | Computes exact `(part / total) * 100`, checks tolerance, blocks `total <= 0` |
| `audit_study_rigor` | Flags design & reporting flaws | Validates `study_design` enum; flags `missing_sample_size`, `small_sample_size`, `no_control_group`, and `causal_claim_from_non_experimental_design` |
| `log_triage_record` | Persists structured decision | Validates `priority` (`Pass` / `Review` / `Reject`) and appends to session log |

---

## Evaluation Benchmark (`5/5`)

The agent was evaluated against a 5-case suite covering quantitative errors, rounding tolerance, missing metadata, and study-design exceptions, scoring **5/5** on exact priority, math verification, and rigor-flag set matching:

| Test Case | What It Tests | Expected Priority | Result |
| :--- | :--- | :---: | :---: |
| `bad_math_and_causal_overclaim` | 10% math error (`30/48` claimed as `72.5%`) + causal claim from observational study without control | `Reject` | PASS |
| `clean_rct_pass` | Double-blind RCT (`n=240`) with placebo arm and exact percentage (`180/240 = 75%`) | `Pass` | PASS |
| `missing_sample_size_review` | RCT with no reported enrollment count and no percentage claims | `Review` | PASS |
| `small_sample_tolerance_ok` | Small RCT (`n=20`) with acceptable rounding difference (`14/20 = 70.0%` vs `70.2%`) | `Review` | PASS |
| `meta_analysis_no_control_ok` | Meta-analysis (`n=1,200`) with no shared control arm and non-causal wording | `Pass` | PASS |

---

## Project Structure

```text
research-paper-triage-agent/
├── streamlit_app.py   # Streamlit UI, sidebar config, execution trace, CSV export
├── agent.py           # Bounded Gemini tool-calling loop, retries, offline demo runner
├── tools.py           # Deterministic Python verification & rigor-auditing tools
├── requirements.txt   # Python dependencies
└── .gitignore         # Excludes secrets and cache files
```

---

## Quick Start

### 1. Try Online (No Setup)
Open the [live Streamlit app](https://research-paper-triage-agent-cgmqgrvjqbmffcukzdkphu.streamlit.app):
* Click **Run Offline Demo (0 API calls)** to test the deterministic tool pipeline immediately.
* For **Live Mode**, paste a free [Google AI Studio](https://aistudio.google.com/) API key into the sidebar, pick an active Gemini model ID (e.g., `gemini-helium` or `gemini-4-helium`), and click **Run Triage Agent (Live)**.

### 2. Run Locally

```bash
git clone [https://github.com/GettingDs/research-paper-triage-agent.git](https://github.com/GettingDs/research-paper-triage-agent.git)
cd research-paper-triage-agent
pip install -r requirements.txt
streamlit run streamlit_app.py
```

*(Optionally set `GEMINI_API_KEY` as an environment variable or in `.streamlit/secrets.toml` — never commit API keys to GitHub.)*

---

## Tech Stack

* **LLM & SDK:** Google Gemini API (`google-genai`)
* **Web UI & Deployment:** Streamlit & Streamlit Community Cloud
* **Data Handling:** Python, Pandas, Pydantic

---

## Planned v2 Upgrades

* Automatic abstract fetching via PubMed PMID or arXiv URL
* Automated `pytest` unit test suite for deterministic tools
* Batch triage upload for screening multiple abstracts at once
