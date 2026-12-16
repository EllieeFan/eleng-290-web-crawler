"""Protect the published current-law database and its link to the verification ledger."""
import csv
import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'research_audit/current-law-review'
STATUSES = {'verified_official', 'verified_amended', 'verified_mirror', 'text_differs', 'fetch_failed', 'unverified'}
VERIFIED = {'verified_official', 'verified_amended', 'verified_mirror'}


class CurrentLawPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / 'docs/data/current_law_database.json').read_text(encoding='utf-8'))
        cls.records = cls.data['records']
        with (AUDIT / 'verification_ledger.csv').open(encoding='utf-8', newline='') as stream:
            cls.ledger = {r['record_id']: r for r in csv.DictReader(stream)}
        cls.added = {r['id'] for r in json.loads((AUDIT / 'added_records.json').read_text(encoding='utf-8'))}

    def test_public_entries_are_classified_and_sourced(self):
        ids = [r['id'] for r in self.records]
        self.assertEqual(len(ids), len(set(ids)))
        for r in self.records:
            with self.subTest(id=r['id']):
                self.assertIn(r['tier'], (1, 2, 3))
                self.assertEqual(r['category_name'], self.data['codebook'][r['category_code']])
                self.assertIn(r['verification_status'], STATUSES)
                self.assertNotIn('Bill', r['instrument_type'])
                self.assertTrue(r['classification_rationale'])
                self.assertTrue(r['operative_evidence'])
                self.assertTrue(r['source_ids'])
                if r['verification_status'] in VERIFIED:
                    self.assertTrue(r['official_url'])

    def test_all_public_counts_reconcile(self):
        counts = self.data['counts']
        self.assertEqual(counts['total'], len(self.records))
        self.assertEqual(counts['by_tier'], dict(Counter(str(r['tier']) for r in self.records)))
        for field, key in [('jurisdiction', 'by_jurisdiction'), ('instrument_type', 'by_instrument_type'),
                           ('category_code', 'by_category'), ('verification_status', 'by_verification_status')]:
            self.assertEqual(counts[key], dict(Counter(r[field] for r in self.records)))
        self.assertEqual(sum(counts['by_tier'].values()), counts['total'])

    def test_every_record_is_accounted_for_in_the_ledger(self):
        base = json.loads((AUDIT / 'law_database_base_2026-11-18.json').read_text(encoding='utf-8'))['records']
        self.assertEqual({r['id'] for r in base}, set(self.ledger))
        public = {r['id'] for r in self.records}
        removed = {k for k, r in self.ledger.items() if r['decision'] == 'remove'}
        self.assertFalse(public & removed)
        self.assertEqual(public - set(self.ledger), self.added & public)
        self.assertEqual(self.data['counts']['removed'], len(set(self.ledger) - public))
        for r in self.records:
            if r['id'] in self.ledger:
                with self.subTest(id=r['id']):
                    self.assertEqual(r['verification_status'], self.ledger[r['id']]['verification_status'])

    def test_pages_and_codebook_are_current(self):
        html = (ROOT / 'docs/law_database.html').read_text(encoding='utf-8')
        self.assertNotIn('const LEGISLATION =', html)
        self.assertNotIn('const CROSSWALK =', html)
        self.assertNotIn('cohort_', html)
        self.assertNotIn('3,832', html)
        self.assertNotIn('id="full-codebook"', html)
        self.assertEqual(html.count('data-tier-overview='), 3)
        self.assertIn('data/current_law_database.csv', html)
        crosswalk = (ROOT / 'docs/crosswalk.html').read_text(encoding='utf-8')
        for anchor in ('id="cross-tbody"', 'id="kpi-tied-val"', 'id="gap-themes-grid"', 'crosswalk_app.js'):
            self.assertIn(anchor, crosswalk)
        self.assertNotIn('3,832', crosswalk)
        codes = [c for c in self.data['codebook'] if c not in ('GEN', 'NONE')]
        self.assertEqual(len(codes), 35)
        self.assertEqual(Counter(code[0] for code in codes), {'A': 5, 'B': 6, 'C': 5, 'D': 6, 'E': 6, 'F': 7})
        with (AUDIT / 'jurisdiction_tracker.csv').open(encoding='utf-8-sig', newline='') as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 52)

    def test_gap_analysis_bundle_matches_sources(self):
        gap = json.loads((ROOT / 'docs/data/gap_analysis.json').read_text(encoding='utf-8'))
        rows = json.loads((ROOT / 'docs/data/news_to_law_crosswalk.json').read_text(encoding='utf-8'))['rows']
        self.assertEqual(gap['laws_total'], len(self.records))
        self.assertEqual(gap['news_total'], len(rows))
        self.assertEqual(gap['by_relationship'], {k: sum(r['legal_relationship'] == k for r in rows)
                                                  for k in ('Directly Tied', 'Potentially Associated', 'Unaddressed Gap')})
        self.assertEqual(sum(s['items'] for s in gap['subclasses']), len(rows))
        self.assertEqual(gap['verification'], self.data['counts']['by_verification_status'])
        page = (ROOT / 'docs/law_gap_analysis.html').read_text(encoding='utf-8')
        self.assertIn('data/gap_analysis_bundle.js', page)


if __name__ == '__main__':
    unittest.main()
