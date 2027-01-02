from typing import Optional

ALLOWED_DESIGNS = (
    "randomized_controlled_trial",
    "observational_cohort",
    "case_control",
    "in_vitro_or_animal",
    "review_or_meta_analysis",
    "unclear",
)

ALLOWED_PRIORITIES = ("Pass", "Review", "Reject")


def verify_percentage_claim(
    part: int,
    total: int,
    reported_pct: float,
    tolerance: float = 0.5,
) -> dict:
    """Verify whether a reported percentage matches (part / total) * 100 within tolerance."""
    if total <= 0:
        return {"status": "error", "reason": "total must be greater than 0"}

    actual_pct = round((part / total) * 100, 2)
    diff = round(abs(actual_pct - reported_pct), 2)

    return {
        "status": "ok",
        "actual_pct": actual_pct,
        "reported_pct": reported_pct,
        "difference": diff,
        "is_consistent": diff <= tolerance,
    }


def audit_study_rigor(
    study_design: str,
    sample_size: Optional[int],
    has_control_group: bool,
    claims_causal_effect: bool,
) -> dict:
    """Check a study for methodological red flags.

    study_design must be strictly one of:
    "randomized_controlled_trial", "observational_cohort", "case_control",
    "in_vitro_or_animal", "review_or_meta_analysis", or "unclear".
    """
    if study_design not in ALLOWED_DESIGNS:
        return {
            "status": "error",
            "reason": f"study_design must be one of {ALLOWED_DESIGNS}",
        }

    flags = []
    if sample_size is None:
        flags.append("missing_sample_size")
    elif sample_size < 30:
        flags.append("small_sample_size")

    if not has_control_group and study_design != "review_or_meta_analysis":
        flags.append("no_control_group")

    if claims_causal_effect and study_design in (
        "observational_cohort",
        "case_control",
        "unclear",
    ):
        flags.append("causal_claim_from_non_experimental_design")

    return {
        "flag_count": len(flags),
        "flags": flags,
        "passes_basic_rigor": len(flags) == 0,
    }


def make_log_triage_record(session_log: list[dict]):
    """Create a log_triage_record tool bound to a single user's session log."""

    def log_triage_record(
        title_or_topic: str,
        priority: str,
        math_verified: optional[bool],
        rigor_flags: list[str],
        summary_note: str,
    ) -> dict:
        """Save a completed paper triage record.
          True = percentage math checked and consistent
          False = percentage math checked and inconsistent
          None = no checkable numerator/denominator percentages in the abstract
        Args:
            title_or_topic: Short title or subject of the paper.
            priority: Must be exactly "Pass", "Review", or "Reject".
            math_verified: True if all quantitative claims checked out, else False.
            rigor_flags: List of red flag strings from audit_study_rigor (empty if none).
            summary_note: One concise sentence explaining the triage decision.
        """
        if priority not in ALLOWED_PRIORITIES:
            return {
                "status": "error",
                "reason": f"priority must be one of {ALLOWED_PRIORITIES}",
            }

        record = {
            "title_or_topic": title_or_topic,
            "priority": priority,
            "math_verified": math_verified,
            "rigor_flags": rigor_flags,
            "summary_note": summary_note,
        }
        session_log.append(record)
        return {
            "status": "logged",
            "record_count": len(session_log),
            "record": record,
        }

    return log_triage_record
