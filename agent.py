import time
from google import genai
from google.genai import types
from google.genai.errors import ServerError

from tools import (
    audit_study_rigor,
    make_log_triage_record,
    verify_percentage_claim,
)

DEFAULT_MODEL_ID = "gemini-4-helium"

SAMPLE_ABSTRACT = (
    "We followed 48 adult patients with chronic fatigue who received daily Compound-X "
    "for 6 weeks in an open-label observational cohort without a placebo arm. "
    "By week 6, 30 out of 48 patients showed significant symptom improvement, "
    "demonstrating that Compound-X directly cures fatigue in 72.5% of cases. "
    "No adverse events were recorded, though long-term follow-up was not performed."
)

SYSTEM_PROMPT = """You are a strict Research Paper Triage Agent.
For every abstract:
1. Call verify_percentage_claim for any reported percentage with a numerator and denominator.
2. Call audit_study_rigor using study_design strictly from:
   "randomized_controlled_trial", "observational_cohort", "case_control",
   "in_vitro_or_animal", "review_or_meta_analysis", or "unclear".
3. Decide priority: "Pass" (math consistent and 0 flags), "Review" (minor gaps or 1 flag),
   or "Reject" (math inconsistency or 2+ rigor flags).
4. Call log_triage_record once with the verified results.
5. Finish with a brief, factual triage report citing the tool outputs."""


def call_with_retry(fn, max_retries: int = 3, base_delay: float = 2.0):
    """Retry transient 5xx API errors with exponential backoff."""
    for attempt in range(max_retries):
        try:
            return fn()
        except ServerError:
            if attempt == max_retries - 1:
                raise
            time.sleep(base_delay * (2 ** attempt))

def run_triage_agent(
    abstract_text: str,
    api_key: str,
    session_log: list,
    model_id: str = DEFAULT_MODEL_ID,
    max_steps: int = 5,
    on_progress=None,
) -> dict:
    def _log(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60_000),  # 60s timeout per API call (ms)
    )

def run_triage_agent(
    abstract_text: str,
    api_key: str,
    session_log: list[dict],
    model_id: str = DEFAULT_MODEL_ID,
    max_steps: int = 5,
) -> dict:
    """Run the bounded triage agent loop and return report + tool trace."""
    client = genai.Client(api_key=api_key)
    log_triage_record = make_log_triage_record(session_log)

    tools = [verify_percentage_claim, audit_study_rigor, log_triage_record]
    tool_map = {fn.__name__: fn for fn in tools}

    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=f"Triage this abstract:\n\n{abstract_text}")],
        )
    ]

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=tools,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.0,
    )

    trace = []
        for step in range(1, max_steps + 1):
        _log(f"Step {step}/{max_steps}: waiting for `{model_id}`...")
        response = call_with_retry(...)

    for step in range(1, max_steps + 1):
        response = call_with_retry(
            lambda: client.models.generate_content(
                model=model_id,
                contents=contents,
                config=config,
            )
        )
                for fc in tool_calls:
            _log(f"Step {step}/{max_steps}: running `{fc.name}`...")
            # existing tool execution code stays unchanged


        contents.append(response.candidates[0].content)
        calls = response.function_calls

        if not calls:
            return {
                "status": "complete",
                "mode": "live",
                "report": response.text or "(No text returned)",
                "steps": trace,
            }

        response_parts = []
        for call in calls:
            args = dict(call.args) if call.args else {}
            func = tool_map.get(call.name)
            if func is None:
                payload = {"error": f"Unknown tool: {call.name}"}
            else:
                try:
                    payload = {"result": func(**args)}
                except Exception as exc:
                    payload = {"error": str(exc)}

            trace.append(
                {
                    "step": step,
                    "tool": call.name,
                    "args": args,
                    "response": payload,
                }
            )
            response_parts.append(
                types.Part.from_function_response(
                    name=call.name,
                    response=payload,
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    return {
        "status": "max_steps",
        "mode": "live",
        "report": f"Stopped: reached max_steps={max_steps} limit.",
        "steps": trace,
    }


def run_offline_demo(session_log: list[dict]) -> dict:
    """Exercise all three deterministic Python tools on SAMPLE_ABSTRACT (0 API calls)."""
    log_triage_record = make_log_triage_record(session_log)

    math_args = {"part": 30, "total": 48, "reported_pct": 72.5}
    math_res = verify_percentage_claim(**math_args)

    rigor_args = {
        "study_design": "observational_cohort",
        "sample_size": 48,
        "has_control_group": False,
        "claims_causal_effect": True,
    }
    rigor_res = audit_study_rigor(**rigor_args)

    log_args = {
        "title_or_topic": "Compound-X for chronic fatigue (Offline Demo)",
        "priority": "Reject",
        "math_verified": math_res["is_consistent"],
        "rigor_flags": rigor_res["flags"],
        "summary_note": (
            f"Rejected: reported {math_res['reported_pct']}% vs actual {math_res['actual_pct']}% "
            f"and {rigor_res['flag_count']} rigor flags."
        ),
    }
    log_res = log_triage_record(**log_args)

    trace = [
        {"step": 1, "tool": "verify_percentage_claim", "args": math_args, "response": {"result": math_res}},
        {"step": 1, "tool": "audit_study_rigor", "args": rigor_args, "response": {"result": rigor_res}},
        {"step": 2, "tool": "log_triage_record", "args": log_args, "response": {"result": log_res}},
    ]

    report = (
        "### Paper Triage Report (Offline Demo)\n\n"
        "* **Topic:** Compound-X for chronic fatigue\n"
        "* **Priority:** **Reject**\n"
        f"* **Math Check:** Failed — `30 / 48` equals **{math_res['actual_pct']}%**, "
        f"not **{math_res['reported_pct']}%** (`{math_res['difference']}`-point gap).\n"
        f"* **Rigor Check:** Failed (`{rigor_res['flag_count']}` flags) — "
        f"`{', '.join(rigor_res['flags'])}`.\n\n"
        "*Generated directly by your deterministic Python tools with zero LLM API calls.*"
    )

    return {"status": "complete", "mode": "demo", "report": report, "steps": trace}
