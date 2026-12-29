 # Research Paper Triage Agent

![CI](https://github.com/GettingDs/research-paper-triage-agent/actions/workflows/ci.yml/badge.svg)
[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://research-paper-triage-agent-cgmqgrvjqbmffcukzdkphu.streamlit.app)

A hybrid LLM + deterministic verification agent built with Gemini and Streamlit. Paste a scientific abstract—or fetch one directly from **PubMed** or **arXiv**—and the agent verifies reported percentage math, audits methodological rigor against explicit rules, logs structured triage outcomes to a session table, and exports results as CSV.

---

## What's New in v2

- **Live PubMed & arXiv Fetcher (`fetcher.py`):** Accepts a PubMed PMID/URL or arXiv ID/URL and retrieves the title and abstract using Python's standard library (`urllib` + `xml.etree.ElementTree`) with 1-hour `@st.cache_data` caching. Preserves structured PubMed section labels (`METHODS:`, `RESULTS:`) and strips inline XML tags cleanly.
- **API Timeout & Live Step Streaming (`agent.py`, `streamlit_app.py`):** Configures a 60-second per-request HTTP timeout (`HttpOptions(timeout=60_000)`) and streams progress updates directly into Streamlit's `st.status` container via an `on_progress` callback.
- **Offline Test Suite & CI (`tests/`, `.github/workflows/ci.yml`):** Automated `pytest` suite covering deterministic tools, `run_offline_demo`, ID/URL parsing, and mocked PubMed/arXiv XML responses—running on every push and pull request to `main` with zero API quota usage.

---

## Architecture & Repository Structure

| File | Role |
| :--- | :--- |
| `streamlit_app.py` | Streamlit interface: configuration sidebar, PubMed/arXiv fetch bar, live/offline controls, execution trace inspector, and CSV triage log download (`triage_log.csv`). |
| `agent.py` | Bounded Gemini function-calling loop (`max_steps`), retry backoff, 60s HTTP timeout, live progress callback, and zero-API-call `run_offline_demo`. |
| `tools.py` | Deterministic Python tools: `verify_percentage_claim`, `audit_study_rigor`, and `make_log_triage_record`. |
| `fetcher.py` | Keyless XML fetchers for NCBI E-utilities (PubMed EFetch) and the arXiv Atom API, plus regex identifier detection. |
| `tests/test_tools_and_fetcher.py` | Offline unit tests using `monkeypatch` for XML responses and covering edge cases across `tools.py`, `fetcher.py`, and `agent.py`. |
| `.github/workflows/ci.yml` | GitHub Actions workflow running `python -m pytest -v` on Python 3.13 (`ubuntu-latest`). |

---

## Deterministic Tools & Rigor Rubric

1. **`verify_percentage_claim(part, total, reported_pct)`**  
   Recomputes `part / total * 100` in Python and checks whether it matches the reported percentage within the configured tolerance. Rejects zero denominators.
2. **`audit_study_rigor(study_design, sample_size, has_control_group, claims_causal_effect)`**  
   Accepts strictly one of:
   `randomized_controlled_trial`, `observational_cohort`, `case_control`, `in_vitro_or_animal`, `review_or_meta_analysis`, `unclear`.  
   Flags:
   - `missing_sample_size` — `sample_size` is `None`
   - `small_sample_size` — `sample_size < 30`
   - `no_control_group` — missing control group (exempt for `review_or_meta_analysis`)
   - `causal_claim_from_non_experimental_design` — causal claim with `observational_cohort`, `case_control`, or `unclear` design
3. **`log_triage_record(...)`**  
   Appends each structured result (`title_or_topic`, `priority`, `math_verified`, `rigor_flags`, `summary_note`) to the per-session log for tabular inspection and CSV export.

---

## Real-Paper Live Verification

Tested live on the deployed Streamlit app using `gemini-4-helium`:

| Paper | Source | Priority | Math Verified | Rigor Flags | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| *Dexamethasone in Hospitalized Patients with Covid-19* (2021) | PubMed `32678530` | **Pass** | Yes | `0` | Dispatched parallel checks for `482 / 2,104` (reported `22.9%`, actual `22.91%`, diff `0.01%`) and `1,110 / 4,321` (reported `25.7%`, actual `25.69%`, diff `0.01%`); summed `n = 6,425`; flagged subgroup percentages as uncheckable without numerators/denominators. |
| *Attention Is All You Need* (2017) | arXiv `1706.03762` | **Reject** | Yes | `2` (`missing_sample_size`, `no_control_group`) | Correctly skipped percentage verification (abstract reports BLEU scores, training time, and GPU counts) and strictly followed the rubric rather than overriding from model memory. |

---

## Known Limitations & Potential v3 Improvements

- **Rubric domain boundary:** The current rigor checks are calibrated for clinical and experimental studies, not ML architecture or benchmark papers. As shown by the arXiv `1706.03762` run, future work could add a `paper_type` field or domain-specific rubric so non-clinical benchmarks are not judged on patient counts or concurrent control groups.
- **Binary `math_verified` flag:** Abstracts with no checkable numerator/denominator percentages currently log `math_verified: true`. A tri-state status (`Yes` / `No` / `N/A`) would distinguish verified math from abstracts where no percentage check applied.
- **Repeated tool calls on ambiguous abstracts:** On `unclear` non-clinical designs, the model occasionally invokes `audit_study_rigor` across consecutive steps before finalizing the report.

---

## Running Locally & Testing

```bash
pip install -r requirements.txt pytest
```

### Run the Offline Test Suite
```bash
python -m pytest -v
```

### Run the Streamlit App
```bash
streamlit run streamlit_app.py
```

### API Key Configuration
Provide a Gemini API key via any of the following (checked in this order):
1. The **Gemini API Key** password input in the app sidebar.
2. Streamlit Secrets (`GEMINI_API_KEY = "..."`).
3. The `GEMINI_API_KEY` environment variable.

To explore the tool pipeline and CSV logging with zero API calls, click **Run Offline Demo (0 API calls)**.
