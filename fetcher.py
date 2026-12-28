import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER_AGENT = "ResearchPaperTriageAgent/2.0 (https://github.com/GettingDs/research-paper-triage-agent)"
TIMEOUT_SECONDS = 15

PUBMED_URL_RE = re.compile(
    r"(?:pubmed\.ncbi\.nlm\.nih\.gov|ncbi\.nlm\.nih\.gov/pubmed)/(\d+)",
    re.IGNORECASE,
)
RAW_PMID_RE = re.compile(r"^(?:pmid[:\s]*)?(\d{4,10})$", re.IGNORECASE)

ARXIV_URL_RE = re.compile(
    r"arxiv\.org/(?:abs|pdf|html)/([a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?|\d{4}\.\d{4,5}(?:v\d+)?)",
    re.IGNORECASE,
)
RAW_ARXIV_RE = re.compile(
    r"^(?:arxiv[:\s]*)?([a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?|\d{4}\.\d{4,5}(?:v\d+)?)$",
    re.IGNORECASE,
)


def _http_get(url: str) -> bytes:
    """Fetch raw bytes from a public API endpoint with a descriptive User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Upstream API returned HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"Network error while fetching paper: {exc.reason}") from exc


def parse_paper_identifier(raw_input: str) -> tuple[str, str]:
    """Identify whether input is a PubMed PMID/URL or an arXiv ID/URL."""
    text = raw_input.strip()
    if not text:
        raise ValueError("Enter a PubMed URL/PMID or an arXiv URL/ID first.")

    match = PUBMED_URL_RE.search(text) or RAW_PMID_RE.match(text)
    if match:
        return ("pubmed", match.group(1))

    match = ARXIV_URL_RE.search(text) or RAW_ARXIV_RE.match(text)
    if match:
        arxiv_id = re.sub(r"\.pdf$", "", match.group(1), flags=re.IGNORECASE)
        return ("arxiv", arxiv_id)

    raise ValueError(
        "Unrecognized format. Paste a PubMed PMID/URL (e.g. 32678530) "
        "or an arXiv ID/URL (e.g. 1706.03762)."
    )


def fetch_pubmed(pmid: str) -> dict:
    """Fetch title and structured abstract from NCBI E-utilities (PubMed EFetch)."""
    query = urllib.parse.urlencode(
        {
            "db": "pubmed",
            "id": pmid,
            "retmode": "xml",
            "tool": "research_paper_triage_agent",
        }
    )
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?{query}"
    xml_bytes = _http_get(url)

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("PubMed returned malformed XML.") from exc

    article = root.find(".//PubmedArticle")
    if article is None:
        raise ValueError(f"No PubMed article found for PMID {pmid}.")

    title_el = article.find(".//ArticleTitle")
    title = " ".join("".join(title_el.itertext()).split()) if title_el is not None else f"PMID {pmid}"

    year_el = article.find(".//JournalIssue/PubDate/Year")
    medline_date_el = article.find(".//JournalIssue/PubDate/MedlineDate")
    if year_el is not None and year_el.text:
        year = year_el.text.strip()
    elif medline_date_el is not None and medline_date_el.text:
        year = medline_date_el.text.strip()[:4]
    else:
        year = "n.d."

    abstract_sections = []
    for elem in article.findall(".//Abstract/AbstractText"):
        section_text = " ".join("".join(elem.itertext()).split())
        if not section_text:
            continue
        label = elem.attrib.get("Label")
        abstract_sections.append(f"{label}: {section_text}" if label else section_text)

    if not abstract_sections:
        raise ValueError(f"PubMed article {pmid} does not have an indexed abstract.")

    return {
        "source": "PubMed",
        "paper_id": pmid,
        "title": title,
        "year": year,
        "abstract": "\n".join(abstract_sections),
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }


def fetch_arxiv(arxiv_id: str) -> dict:
    """Fetch title and abstract from the public arXiv Atom API."""
    query = urllib.parse.urlencode({"id_list": arxiv_id})
    url = f"https://export.arxiv.org/api/query?{query}"
    xml_bytes = _http_get(url)

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("arXiv returned malformed XML.") from exc

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entry = root.find("atom:entry", ns)
    if entry is None:
        raise ValueError(f"No arXiv paper found for ID '{arxiv_id}'.")

    title_el = entry.find("atom:title", ns)
    summary_el = entry.find("atom:summary", ns)
    published_el = entry.find("atom:published", ns)

    title = " ".join((title_el.text or "").split()) if title_el is not None else ""
    abstract = " ".join((summary_el.text or "").split()) if summary_el is not None else ""
    year = (published_el.text or "")[:4] if published_el is not None else "n.d."

    if not abstract or title.lower() == "error":
        raise ValueError(f"arXiv paper '{arxiv_id}' could not be found.")

    return {
        "source": "arXiv",
        "paper_id": arxiv_id,
        "title": title,
        "year": year or "n.d.",
        "abstract": abstract,
        "url": f"https://arxiv.org/abs/{arxiv_id}",
    }


def fetch_paper(raw_input: str) -> dict:
    """Auto-detect source and fetch paper metadata + abstract."""
    source, paper_id = parse_paper_identifier(raw_input)
    if source == "pubmed":
        return fetch_pubmed(paper_id)
    return fetch_arxiv(paper_id)
