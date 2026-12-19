#!/usr/bin/env python3
"""Update the public feed from Crossref, PubMed and Cell Press using the standard library."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import urllib.parse
from pathlib import Path

from paper_sources import (
    BEIJING, CELL_FEEDS, clean_markup, pubmed_records, read_source, supplement_pubmed, sync_cell,
)
from paper_topics import is_clearly_outside_biology, is_evolutionary

JOURNALS = [
    ("Nature", "0028-0836"), ("Science", "0036-8075"), ("Cell", "0092-8674"),
    ("Nature Communications", "2041-1723"), ("Science Advances", "2375-2548"),
    ("PNAS", "0027-8424"), ("eLife", "2050-084X"),
    ("Nature Medicine", "1078-8956"), ("Nature Biotechnology", "1087-0156"),
    ("Nature Biomedical Engineering", "2157-846X"), ("Nature Aging", "2662-8465"),
    ("Science Translational Medicine", "1946-6234"), ("Cell Reports Medicine", "2666-3791"),
    ("Nature Cell Biology", "1465-7392"), ("Cell Stem Cell", "1934-5909"),
    ("Developmental Cell", "1534-5807"), ("Molecular Cell", "1097-2765"),
    ("Neuron", "0896-6273"), ("Nature Neuroscience", "1097-6256"),
    ("Current Biology", "0960-9822"), ("Cell Metabolism", "1550-4131"),
    ("Nature Ecology & Evolution", "2397-334X"), ("Development", "0950-1991"),
    ("Bone Research", "2095-6231"), ("Osteoarthritis and Cartilage", "1063-4584"),
    ("Biomaterials", "0142-9612"), ("Nature Genetics", "1061-4036"),
    ("Nature Methods", "1548-7091"), ("Genome Biology", "1474-760X"),
    ("Genes & Development", "0890-9369"), ("Genome Research", "1088-9051"),
]

KEYWORD_WEIGHTS = {
    "aldh1a2": 40, "retinoic": 24, "retinoid": 20, "regenerat": 22,
    "blastema": 22, "wound": 13, "fibroblast": 16, "enhancer": 18,
    "cis-regulat": 18, "chromatin": 14, "chromatin accessibility": 12, "multiome": 18,
    "single-cell": 12, "single-nucleus": 12,
    "atac": 13, "scrna": 12, "snrna": 12, "hi-c": 14, "micro-c": 18,
    "3d genome": 15, "crispr": 10, "lineage": 10, "appendage": 15,
    "limb": 10, "axolotl": 16, "zebrafish fin": 16,
    "gene regulation": 10, "regulatory evolution": 14, "developmental": 6,
    "cartilage": 24, "chondrogen": 26, "chondrocyte": 24,
    "chondral": 18, "osteochondral": 24, "endochondral": 20,
    "articular cartilage": 28, "growth plate": 20, "perichondrium": 22,
    "extracellular matrix": 10, "matrix remodeling": 14,
    "sox9": 24, "col2a1": 24, "aggrecan": 20, "acan": 16,
    "gdf5": 18, "prg4": 18, "ear pinna": 25, "auricular": 16,
}

EXACT_TERMS = {"acan", "sox9", "col2a1", "gdf5", "prg4", "micro-c", "hi-c", "aldh1a2"}
TERM_PATTERNS = {
    key: re.compile(r"\b" + (r"(?:sc|sn)?" if key == "atac" else "")
                    + re.escape(key) + (r"\b" if key in EXACT_TERMS else ""))
    for key in KEYWORD_WEIGHTS
}

NON_RESEARCH_PREFIXES = (
    "snapshot:", "corrigendum", "erratum", "retraction", "author correction",
    "publisher correction", "editorial expression of concern", "in this issue",
)


def date_from_parts(value: object) -> str:
    if not isinstance(value, dict):
        return ""
    parts = value.get("date-parts") or []
    if not parts or not isinstance(parts[0], list) or len(parts[0]) < 3:
        return ""
    nums = parts[0]
    try:
        return dt.date(int(nums[0]), int(nums[1]), int(nums[2])).isoformat()
    except (TypeError, ValueError):
        return ""


def publication(item: dict, today: str) -> tuple[str, str]:
    for key in ("published-online", "published-print", "published", "issued"):
        value = date_from_parts(item.get(key))
        if value and value <= today:
            return value, "crossref"
    # An issue month alone is not an online publication date.
    created = (item.get("created", {}).get("date-time", "") or "")[:10]
    return (created if created <= today else ""), "indexed"


def is_research_article(doi: str, title: str, abstract: str) -> bool:
    doi_l, title_l = doi.lower(), title.strip().lower()
    if title_l.startswith(NON_RESEARCH_PREFIXES):
        return False
    if "10.1038/" in doi_l:
        suffix = doi_l.split("10.1038/", 1)[1]
        return not suffix.startswith("d") and bool(abstract)
    if "10.1016/" in doi_l:
        return True
    return bool(abstract)


def keyword_rank(title: str, abstract: str, evolution: bool = False) -> tuple[int, str]:
    text = f"{title} {abstract}".lower()
    text = re.sub(r"[‐‑–−]", "-", text).replace("single cell", "single-cell")
    hits = [(key, weight) for key, weight in KEYWORD_WEIGHTS.items()
            if key in text and TERM_PATTERNS[key].search(text)
            and not (key == "cartilage" and "articular cartilage" in text)]
    if evolution and "regulatory evolution" not in text:
        hits.append(("进化生物学", 16))
    hits.sort(key=lambda pair: pair[1], reverse=True)
    score = min(100, sum(weight for _, weight in hits))
    reason = "关键词：" + "、".join(key for key, _ in hits[:6]) if hits else ""
    return score, reason


def fetch_journal(name: str, issn: str, since: str, today: str, rows: int = 500) -> list[dict]:
    params = urllib.parse.urlencode({
        "filter": f"from-created-date:{since},type:journal-article",
        "sort": "created", "order": "desc", "rows": rows,
        "select": "DOI,title,author,abstract,created,published-online,published-print,published,issued",
    })
    payload = read_source(f"https://api.crossref.org/journals/{issn}/works?{params}")
    papers: list[dict] = []
    for item in payload.get("message", {}).get("items", []):
        titles = item.get("title") or []
        doi = (item.get("DOI") or "").strip()
        if not titles or not doi:
            continue
        title = clean_markup(titles[0])
        abstract = clean_markup(item.get("abstract", ""))[:1500]
        if not is_research_article(doi, title, abstract):
            continue
        authors = item.get("author") or []
        first_author = ""
        if authors:
            first_author = (authors[0].get("family") or authors[0].get("name") or "").strip()
            if len(authors) > 1:
                first_author += " et al."
        date, source = publication(item, today)
        papers.append({
            "doi": doi, "journal": name, "title": title, "abstract": abstract,
            "first_author": first_author, "published_date": date, "date_source": source,
        })
    return papers


def update_metadata(by_doi: dict, since: str, today: str) -> None:
    # A supplemental outage should not erase a section or block the other 30 journals.
    for section, url in CELL_FEEDS.items():
        try:
            count = sync_cell(by_doi, section, read_source(url, xml=True, attempts=2), today)
            print(f"{section}: {count} articles")
        except Exception as exc:
            print(f"::warning::{section}: retained previous list ({exc})")
    try:
        journals = {p["journal"] for doi, p in by_doi.items() if doi.startswith("10.1016/")}
        issns = [issn for name, issn in JOURNALS if name in journals or name == "Cell"]
        count = supplement_pubmed(by_doi, pubmed_records(issns, since, today), today)
        print(f"PubMed: supplemented {count} papers")
    except Exception as exc:
        print(f"::warning::PubMed supplement unavailable ({exc})")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--out", type=Path, default=Path("public/papers.json"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--metadata-only", action="store_true", help="Refresh Cell and PubMed without Crossref.")
    mode.add_argument(
        "--classify-only", action="store_true", help="Clean and tag an existing feed without fetching."
    )
    args = parser.parse_args()
    if (args.classify_only or args.metadata_only) and not args.out.is_file():
        parser.error("An existing feed is required")
    existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else []
    by_doi = {paper["doi"].lower(): paper for paper in existing if paper.get("doi")}
    existing_dois = set(by_doi)
    next_id = max((int(paper.get("id", 0)) for paper in existing), default=0) + 1
    day = dt.datetime.now(BEIJING).date()
    today = day.isoformat()
    since = (day - dt.timedelta(days=max(1, args.days))).isoformat()
    failures: list[str] = []
    journals = [] if args.classify_only or args.metadata_only else JOURNALS
    for name, issn in journals:
        try:
            for paper in fetch_journal(name, issn, since, today):
                key = paper["doi"].lower()
                current = by_doi.get(key, {})
                if current.get("date_source") in {"cell", "pubmed"}:
                    paper["date_source"] = current["date_source"]
                    paper["published_date"] = current["published_date"]
                elif paper["date_source"] == "indexed" and current.get("date_source") == "crossref":
                    paper["date_source"] = current["date_source"]
                    paper["published_date"] = current["published_date"]
                if not paper["abstract"] and current.get("abstract"):
                    paper["abstract"] = current["abstract"]
                by_doi[key] = {**current, **paper}
            print(f"{name}: ok")
        except Exception as exc:
            failures.append(f"{name}: {exc}")
            print(f"{name}: failed ({exc})")
    if len(failures) > len(JOURNALS) // 3:
        raise RuntimeError("Too many journal feeds failed: " + "; ".join(failures))
    if not args.classify_only:
        update_metadata(by_doi, since, today)

    # Apply the same rules to stored records and fetched records. Never infer
    # that a paper is unrelated solely from a missing abstract or a low score.
    excluded = set()
    for doi, paper in by_doi.items():
        title, abstract = paper["title"], paper.get("abstract") or ""
        if not (paper.get("cell_online") or paper.get("cell_current")) and is_clearly_outside_biology(title, abstract):
            excluded.add(doi)
        else:
            if "id" not in paper:
                paper["id"] = next_id
                next_id += 1
            if "url" not in paper:
                paper["url"] = "https://doi.org/" + urllib.parse.quote(paper["doi"], safe="/")
            paper["evolution"] = is_evolutionary(title, abstract)
            paper["score"], paper["reason"] = keyword_rank(title, abstract, paper["evolution"])
    for doi in excluded:
        del by_doi[doi]

    papers = sorted(by_doi.values(), key=lambda paper: paper["id"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(papers, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"Updated {len(papers)} papers; added {len(by_doi.keys() - existing_dois)}; "
        f"removed {len(excluded & existing_dois)} stored and skipped {len(excluded - existing_dois)} new "
        f"non-biology records; evolution {sum(paper['evolution'] for paper in papers)}; "
        f"failed journals {len(failures)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
