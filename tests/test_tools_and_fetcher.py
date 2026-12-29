import pytest

import fetcher
from agent import run_offline_demo
from tools import (
    audit_study_rigor,
    make_log_triage_record,
    verify_percentage_claim,
)

SAMPLE_PUBMED_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <Article>
        <Journal>
          <JournalIssue>
            <PubDate><Year>2021</Year></PubDate>
          </JournalIssue>
        </Journal>
        <ArticleTitle>Effects of <i>Compound-X</i> in Adults</ArticleTitle>
        <Abstract>
          <AbstractText Label="METHODS">Randomized trial of 240 patients.</AbstractText>
          <AbstractText Label="RESULTS"><i>180 of 240</i> (75.0%) recovered.</AbstractText>
        </Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""

SAMPLE_PUBMED_MEDLINE_DATE_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <Article>
        <Journal>
          <JournalIssue>
            <PubDate><MedlineDate>2022 Spring</MedlineDate></PubDate>
          </JournalIssue>
        </Journal>
        <ArticleTitle>Fallback Date Paper</ArticleTitle>
        <Abstract>
          <AbstractText>Single unlabeled abstract body.</AbstractText>
        </Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""

SAMPLE_ARXIV_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Attention Is All   You Need</title>
    <summary>We propose a simple
    network architecture.</summary>
    <published>2017-06-12T17:57:34Z</published>
  </entry>
</feed>
"""


# ---------- Deterministic tools (tools.py) ----------


def test_verify_percentage_inconsistent():
    res = verify_percentage_claim(part=30, total=48, reported_pct=72.5)
    assert res["status"] == "ok"
    assert res["actual_pct"] == 62.5
    assert res["difference"] == 10
    assert res["is_consistent"] is False


def test_verify_percentage_exact_and_rounding_tolerance():
    recovery_res = verify_percentage_claim(part=482, total=2104, reported_pct=22.9)
    assert recovery_res["status"] == "ok"
    assert recovery_res["actual_pct"] == 22.91
    assert recovery_res["difference"] == 0.01
    assert recovery_res["is_consistent"] is True

    tol_res = verify_percentage_claim(part=14, total=20, reported_pct=70.2)
    assert tol_res["status"] == "ok"
    assert tol_res["actual_pct"] == 70.0
    assert tol_res["is_consistent"] is True


def test_verify_percentage_zero_denominator_rejected():
    res = verify_percentage_claim(part=10, total=0, reported_pct=50.0)
    assert res.get("status") == "error" or "error" in res


def test_audit_study_rigor_observational_causal_overclaim():
    res = audit_study_rigor(
        study_design="observational_cohort",
        sample_size=48,
        has_control_group=False,
        claims_causal_effect=True,
    )
    assert res["passes_basic_rigor"] is False
    assert res["flag_count"] == 2
    assert set(res["flags"]) == {
        "no_control_group",
        "causal_claim_from_non_experimental_design",
    }


def test_audit_study_rigor_clean_rct_passes():
    res = audit_study_rigor(
        study_design="randomized_controlled_trial",
        sample_size=240,
        has_control_group=True,
        claims_causal_effect=True,
    )
    assert res["passes_basic_rigor"] is True
    assert res["flag_count"] == 0
    assert res["flags"] == []


def test_audit_study_rigor_missing_and_small_sample():
    missing = audit_study_rigor(
        study_design="randomized_controlled_trial",
        sample_size=None,
        has_control_group=True,
        claims_causal_effect=False,
    )
    assert "missing_sample_size" in missing["flags"]
    assert missing["passes_basic_rigor"] is False

    small = audit_study_rigor(
        study_design="randomized_controlled_trial",
        sample_size=20,
        has_control_group=True,
        claims_causal_effect=False,
    )
    assert "small_sample_size" in small["flags"]
    assert small["passes_basic_rigor"] is False


def test_audit_study_rigor_meta_analysis_exempt_from_control():
    res = audit_study_rigor(
        study_design="review_or_meta_analysis",
        sample_size=1200,
        has_control_group=False,
        claims_causal_effect=False,
    )
    assert res["passes_basic_rigor"] is True
    assert res["flag_count"] == 0
    assert res["flags"] == []


def test_audit_study_rigor_unclear_without_sample_or_control():
    res = audit_study_rigor(
        study_design="unclear",
        sample_size=None,
        has_control_group=False,
        claims_causal_effect=False,
    )
    assert res["passes_basic_rigor"] is False
    assert set(res["flags"]) == {"missing_sample_size", "no_control_group"}


def test_log_triage_record_appends_to_session():
    session_log = []
    log_fn = make_log_triage_record(session_log)
    res = log_fn(
        title_or_topic="RECOVERY Trial",
        priority="Pass",
        math_verified=True,
        rigor_flags=[],
        summary_note="Verified overall mortality rates.",
    )
    expected_record = {
        "title_or_topic": "RECOVERY Trial",
        "priority": "Pass",
        "math_verified": True,
        "rigor_flags": [],
        "summary_note": "Verified overall mortality rates.",
    }
    assert res == {
        "status": "logged",
        "record_count": 1,
        "record": expected_record,
    }
    assert len(session_log) == 1
    assert session_log[0]["title_or_topic"] == "RECOVERY Trial"
    assert session_log[0]["priority"] == "Pass"


# ---------- Offline demo runner (agent.py) ----------


def test_run_offline_demo_end_to_end():
    session_log = []
    result = run_offline_demo(session_log)
    assert result["status"] == "complete"
    assert result["mode"] == "demo"
    assert len(result["steps"]) == 3
    assert len(session_log) == 1
    assert session_log[0]["priority"] == "Reject"
    assert session_log[0]["math_verified"] is False


# ---------- Identifier parsing & XML fetching (fetcher.py) ----------


@pytest.mark.parametrize(
    "raw_input,expected",
    [
        ("32678530", ("pubmed", "32678530")),
        ("PMID: 32678530", ("pubmed", "32678530")),
        ("https://pubmed.ncbi.nlm.nih.gov/32678530/", ("pubmed", "32678530")),
        ("https://www.ncbi.nlm.nih.gov/pubmed/32678530", ("pubmed", "32678530")),
        ("1706.03762", ("arxiv", "1706.03762")),
        ("arXiv:1706.03762v5", ("arxiv", "1706.03762v5")),
        ("https://arxiv.org/abs/1706.03762", ("arxiv", "1706.03762")),
        ("https://arxiv.org/pdf/1706.03762v5.pdf", ("arxiv", "1706.03762v5")),
        ("https://arxiv.org/html/2401.12345v1", ("arxiv", "2401.12345v1")),
        ("hep-th/9901001", ("arxiv", "hep-th/9901001")),
    ],
)
def test_parse_paper_identifier_valid(raw_input, expected):
    assert fetcher.parse_paper_identifier(raw_input) == expected


@pytest.mark.parametrize("bad_input", ["", "   ", "https://example.com/paper", "abc"])
def test_parse_paper_identifier_invalid(bad_input):
    with pytest.raises(ValueError):
        fetcher.parse_paper_identifier(bad_input)


def test_fetch_pubmed_parses_structured_abstract_and_inline_tags(monkeypatch):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: SAMPLE_PUBMED_XML)
    paper = fetcher.fetch_pubmed("32678530")
    assert paper["source"] == "PubMed"
    assert paper["paper_id"] == "32678530"
    assert paper["year"] == "2021"
    assert paper["title"] == "Effects of Compound-X in Adults"
    assert "METHODS: Randomized trial of 240 patients." in paper["abstract"]
    assert "RESULTS: 180 of 240 (75.0%) recovered." in paper["abstract"]
    assert paper["url"] == "https://pubmed.ncbi.nlm.nih.gov/32678530/"


def test_fetch_pubmed_medline_date_fallback(monkeypatch):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: SAMPLE_PUBMED_MEDLINE_DATE_XML)
    paper = fetcher.fetch_pubmed("12345678")
    assert paper["year"] == "2022"
    assert paper["abstract"] == "Single unlabeled abstract body."


@pytest.mark.parametrize(
    "bad_xml",
    [
        b"<not-xml",
        b"<PubmedArticleSet></PubmedArticleSet>",
        b"<PubmedArticleSet><PubmedArticle><ArticleTitle>No Abstract</ArticleTitle></PubmedArticle></PubmedArticleSet>",
    ],
)
def test_fetch_pubmed_errors(monkeypatch, bad_xml):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: bad_xml)
    with pytest.raises(ValueError):
        fetcher.fetch_pubmed("99999999")


def test_fetch_arxiv_parses_atom_entry(monkeypatch):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: SAMPLE_ARXIV_XML)
    paper = fetcher.fetch_arxiv("1706.03762")
    assert paper["source"] == "arXiv"
    assert paper["paper_id"] == "1706.03762"
    assert paper["title"] == "Attention Is All You Need"
    assert paper["abstract"] == "We propose a simple network architecture."
    assert paper["year"] == "2017"
    assert paper["url"] == "https://arxiv.org/abs/1706.03762"


@pytest.mark.parametrize(
    "bad_xml",
    [
        b"<broken",
        b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
        b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Error</title><summary>bad</summary></entry></feed>',
    ],
)
def test_fetch_arxiv_errors(monkeypatch, bad_xml):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: bad_xml)
    with pytest.raises(ValueError):
        fetcher.fetch_arxiv("0000.00000")


def test_fetch_paper_routes_by_source(monkeypatch):
    monkeypatch.setattr(fetcher, "_http_get", lambda _url: SAMPLE_ARXIV_XML)
    arxiv_paper = fetcher.fetch_paper("https://arxiv.org/abs/1706.03762")
    assert arxiv_paper["source"] == "arXiv"

    monkeypatch.setattr(fetcher, "_http_get", lambda _url: SAMPLE_PUBMED_XML)
    pubmed_paper = fetcher.fetch_paper("32678530")
    assert pubmed_paper["source"] == "PubMed"
