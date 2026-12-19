"""Cell Press issue lists and supplementary bibliographic dates for Elsevier papers."""

from __future__ import annotations

import datetime as dt
import gzip
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


CELL_FEEDS = {
    "cell_online": "https://www.cell.com/cell/inpress.rss",
    "cell_current": "https://www.cell.com/cell/current.rss",
}
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BEIJING = dt.timezone(dt.timedelta(hours=8))


def read_source(url: str, *, xml: bool = False, attempts: int = 3):
    headers = {
        "User-Agent": "PaperRadar/1.0", "Accept-Encoding": "gzip",
        "Accept": "application/xml, application/rss+xml, */*" if xml else "application/json",
    }
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=35) as response:
                raw = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            return ET.fromstring(raw) if xml else json.loads(raw)
        except (OSError, ValueError, ET.ParseError, EOFError) as exc:
            if attempt + 1 == attempts:
                raise RuntimeError(f"{urllib.parse.urlsplit(url).hostname}: {exc}") from exc
            time.sleep(2 ** attempt)


def clean_markup(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_cell(root: ET.Element, section: str) -> list[dict]:
    """Parse RSS 1.0. The issue's cover date can be months after an item's online date."""
    channel = root.find("{*}channel")
    if channel is None or channel.findtext("{*}issn") != "0092-8674":
        raise ValueError("Not a Cell journal feed")
    issue = {}
    if section == "cell_current":
        volume, number = channel.findtext("{*}volume"), channel.findtext("{*}number")
        if not volume or not number:
            raise ValueError("Missing Cell issue")
        issue = {
            "issue": f"Vol. {volume} · No. {number}",
            "issue_date": dt.date.fromisoformat(channel.findtext("{*}publicationDate", "")[:10]).isoformat(),
        }
    result = []
    for item in root.findall(".//{*}item"):
        doi = item.findtext("{*}identifier", "").strip().lower()
        title = clean_markup(item.findtext("{*}title", ""))
        if not doi.startswith(("10.1016/j.cell.", "10.1016/s0092-8674")) or not title:
            raise ValueError("Incomplete Cell feed item")
        author, sep, _ = item.findtext("{*}creator", "").partition(",")
        result.append({
            "doi": doi, "journal": "Cell", "title": title,
            "first_author": author.strip() + (" et al." if sep else ""),
            "published_date": dt.date.fromisoformat(item.findtext("{*}date", "")[:10]).isoformat(),
            "date_source": "cell", "abstract": clean_markup(item.findtext("{*}description", ""))[:1500],
            "article_type": clean_markup(item.findtext("{*}section", "")), **issue,
        })
    if not result:
        raise ValueError("Empty Cell feed")
    return result


def sync_cell(papers: dict, section: str, root: ET.Element, today: str) -> int:
    # Validate the entire replacement before changing the cached membership.
    entries = parse_cell(root, section)
    if section == "cell_current":
        prev = max((p.get("issue_date", "") for p in papers.values() if p.get(section)), default="")
        if entries[0]["issue_date"] < prev:
            raise ValueError("Stale Cell issue")
    for paper in papers.values():
        paper.pop(section, None)
    for item in entries:
        paper = papers.setdefault(item["doi"], {})
        if paper.get("abstract"):
            item["abstract"] = paper["abstract"]
        if paper.get("first_author"):
            item["first_author"] = paper["first_author"]
        if paper.get("doi"):
            item["doi"] = paper["doi"]
        paper.update(item)
        paper[section] = today
    return len(entries)


def pubmed_records(issns: list[str], since: str, today: str):
    journals = " OR ".join(f"{issn}[issn]" for issn in issns)
    dates = f"{since}:{today}".replace("-", "/")
    query = f"({journals}) AND ({dates}[edat] OR {dates}[dp])"
    params = urllib.parse.urlencode(dict(db="pubmed", term=query, retmax=9000, retmode="json"))
    result = read_source(f"{EUTILS}/esearch.fcgi?{params}", attempts=2)["esearchresult"]
    ids = result["idlist"]
    if len(ids) != int(result["count"]):
        raise ValueError("PubMed date range too large")
    for start in range(0, len(ids), 160):
        time.sleep(0.4)
        batch = ",".join(ids[start:start + 160])
        yield from read_source(f"{EUTILS}/efetch.fcgi?db=pubmed&retmode=xml&id={batch}", xml=True, attempts=2)


def supplement_pubmed(papers: dict, records, today: str) -> int:
    """Prefer electronic publication over print month. Only discover missing DOIs for Cell."""
    count = 0
    for record in records:
        doi = record.findtext("PubmedData/ArticleIdList/ArticleId[@IdType='doi']", "").strip().lower()
        if not doi.startswith("10.1016/"):
            continue
        article = record.find("MedlineCitation/Article")
        if article is None:
            continue
        date = article.find("ArticleDate[@DateType='Electronic']")
        if date is None:
            date = article.find("Journal/JournalIssue/PubDate")
        if date is None:
            continue
        try:
            year, month, day = (date.findtext(key, "") for key in ("Year", "Month", "Day"))
            month = int(month) if month.isdigit() else dt.datetime.strptime(month, "%b").month
            online = dt.date(int(year), month, int(day)).isoformat()
        except ValueError:
            continue
        if online > today:
            continue
        if doi not in papers:
            if not doi.startswith("10.1016/j.cell.") or article.findtext("Journal/Title", "").lower() != "cell":
                continue
            title_node = article.find("ArticleTitle")
            title = clean_markup("".join(title_node.itertext())) if title_node is not None else ""
            types = {node.text for node in article.findall("PublicationTypeList/PublicationType")}
            if not title or types & {"Published Erratum", "Retracted Publication", "Retraction of Publication"}:
                continue
            authors = article.findall("AuthorList/Author")
            author = authors[0].findtext("LastName", "") if authors else ""
            papers[doi] = {
                "doi": doi, "journal": "Cell", "title": title, "abstract": "",
                "first_author": author + (" et al." if author and len(authors) > 1 else ""),
            }
        paper = papers[doi]
        if paper.get("date_source") != "cell":
            paper.update(published_date=online, date_source="pubmed")
        abstract = " ".join("".join(node.itertext()) for node in article.findall("Abstract/AbstractText"))
        if abstract and (not paper.get("abstract") or paper["journal"] == "Cell"):
            paper["abstract"] = clean_markup(abstract)[:1500]
        count += 1
    return count
