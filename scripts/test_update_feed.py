"""Offline checks for date accuracy and Cell collection changes."""

import copy
import unittest
import xml.etree.ElementTree as ET

from paper_sources import supplement_pubmed, sync_cell
from update_feed import keyword_rank, publication


def feed(*dois, issue_date="2026-12-10"):
    root = ET.fromstring(f"""<rdf xmlns="http://purl.org/rss/1.0/"
        xmlns:dc="http://purl.org/dc/elements/1.1/">
        <channel><issn>0092-8674</issn><volume>189</volume><number>25</number>
        <publicationDate>{issue_date}-08:00</publicationDate></channel></rdf>""")
    for doi in dois:
        root.append(ET.fromstring(f"""<item xmlns:dc="http://purl.org/dc/elements/1.1/">
            <dc:identifier>{doi}</dc:identifier><dc:date>2026-09-15</dc:date>
            <title>Paper</title><description>Short summary</description>
            <section>Article</section></item>"""))
    return root


class FeedTest(unittest.TestCase):
    def test_month_or_future_not_used_as_publication_day(self):
        item = {"published-print": {"date-parts": [[2027, 5, 4]]},
                "issued": {"date-parts": [[2026, 12]]},
                "created": {"date-time": "2026-12-18T12:00:00Z"}}
        self.assertEqual(publication(item, "2026-12-19"), ("2026-12-18", "indexed"))
        item["published-online"] = {"date-parts": [[2026, 12, 17]]}
        self.assertEqual(publication(item, "2026-12-19"), ("2026-12-17", "crossref"))

    def test_section_rollover_retains_paper_and_original_date(self):
        old, new = "10.1016/j.cell.2026.09.001", "10.1016/j.cell.2026.09.002"
        papers = {old: {"doi": old, "id": 77, "abstract": "Longer abstract"}}
        sync_cell(papers, "cell_online", feed(old.upper(), new), "2026-12-09")
        sync_cell(papers, "cell_current", feed(old), "2026-12-10")
        sync_cell(papers, "cell_online", feed(new), "2026-12-10")
        self.assertEqual(set(papers), {old, new})
        self.assertNotIn("cell_online", papers[old])
        self.assertEqual(papers[old]["issue_date"], "2026-12-10")
        self.assertEqual(papers[old]["published_date"], "2026-09-15")
        self.assertEqual(papers[old]["abstract"], "Longer abstract")
        self.assertEqual(papers[old]["id"], 77)
        sync_cell(papers, "cell_current", feed(new, issue_date="2026-12-24"), "2026-12-24")
        self.assertNotIn("cell_current", papers[old])
        self.assertIn("cell_current", papers[new])
        self.assertIn("cell_online", papers[new])

    def test_bad_or_stale_rss_cannot_erase_membership(self):
        doi = "10.1016/j.cell.2026.08.001"
        papers = {}
        sync_cell(papers, "cell_current", feed(doi), "2026-12-10")
        cached = copy.deepcopy(papers)
        for broken in [feed(), feed(doi, ""), feed(doi, issue_date="2026-11-26"), ET.fromstring("<html/>")]:
            with self.assertRaises(ValueError):
                sync_cell(papers, "cell_current", broken, "2026-12-11")
            self.assertEqual(papers, cached)

    def test_pubmed_backfill_without_claiming_current_membership(self):
        doi = "10.1016/j.cell.2026.06.033"
        record = ET.fromstring(f"""<PubmedArticle>
          <MedlineCitation><Article><Journal><Title>Cell</Title></Journal>
          <ArticleTitle>Title <i>with</i> markup</ArticleTitle>
          <ArticleDate DateType="Electronic"><Year>2026</Year><Month>07</Month><Day>17</Day></ArticleDate>
          </Article></MedlineCitation><PubmedData><ArticleIdList>
          <ArticleId IdType="doi">{doi}</ArticleId></ArticleIdList></PubmedData></PubmedArticle>""")
        papers = {}
        supplement_pubmed(papers, [record, record], "2026-12-10")
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[doi]["published_date"], "2026-07-17")
        self.assertEqual(papers[doi]["title"], "Title with markup")
        self.assertNotIn("cell_current", papers[doi])

    def test_no_double_weight_or_accidental_substrings(self):
        self.assertEqual(keyword_rank("articular cartilage", "")[0], 28)
        self.assertEqual(keyword_rank("vacancy and micro-CT", "")[0], 0)
        self.assertGreater(keyword_rank("scATAC-seq", "", True)[0], 16)


if __name__ == "__main__":
    unittest.main()
