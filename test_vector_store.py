"""Run with: python -m unittest test_vector_store -v"""

from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest

from vector_store import ALGORITHM, DIMENSIONS, build, collect, search, sentences, vectorize


class SentenceTests(unittest.TestCase):
    def test_abbreviations_decimals_quotes_and_offsets(self):
        paragraph = 'Dr. Smith checked version 1.1. He said "Ready." Is it fixed? Yes!'
        result = list(sentences(paragraph))
        self.assertEqual([item[0] for item in result], [
            'Dr. Smith checked version 1.1.', 'He said "Ready."', 'Is it fixed?', 'Yes!',
        ])
        for text, start, end in result:
            self.assertEqual(paragraph[start:end], text)

    def test_deterministic_normalized_query_encoding(self):
        vector = vectorize("Wi-Fi access in guest rooms")
        self.assertEqual(vector, vectorize("wifi access in guest rooms"))
        self.assertEqual(len(vector), DIMENSIONS)
        self.assertAlmostEqual(math.sqrt(sum(value * value for value in vector)), 1, places=6)
        with self.assertRaises(ValueError):
            vectorize("the and of")


class StoreTests(unittest.TestCase):
    def test_build_search_metadata_export_and_rebuild(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            (data / "logistics").mkdir(parents=True)
            document = data / "logistics" / "policy.md"
            document.write_text(
                '# Hotel Policy\n\n**Topic:** Logistics\n**Document ID:** TEST-001\n\n'
                '## Page 1 of 5 - Transport\n\n### Refunds\n\n'
                "Taxi reimbursement requires a receipt. Finance checks the guest's booking.\n\n"
                '<div style="page-break-after: always;"></div>\n\n'
                '## Page 2 of 5 - Baggage\n\nLuggage carries a numbered ticket.\n',
                encoding="utf-8",
            )
            output = root / "vectors"
            manifest = build(data, output)
            self.assertEqual(manifest["sentence_count"], 3)
            self.assertEqual(manifest["document_count"], 1)
            self.assertEqual(manifest["algorithm"], ALGORITHM)
            results = search(output / "sentences.sqlite3", "taxi reimbursement receipt", "logistics", 1)
            self.assertEqual(results[0]["sentence"], "Taxi reimbursement requires a receipt.")
            metadata = results[0]["metadata"]
            self.assertEqual(metadata["section_path"], ["Page 1 of 5 - Transport", "Refunds"])
            self.assertEqual(metadata["document_code"], "TEST-001")
            self.assertEqual(metadata["page"], 1)
            self.assertEqual(metadata["line_start"], 10)
            self.assertEqual(metadata["paragraph_text"][metadata["sentence_start"]:metadata["sentence_end"]], results[0]["sentence"])
            self.assertEqual(search(output / "sentences.sqlite3", "taxi", "Billing"), [])
            sql = (output / "pgvector.sql").read_text(encoding="utf-8")
            self.assertEqual(sql.count("INSERT INTO harborlight_vectors.sentences VALUES"), 3)
            self.assertIn("guest''s booking", sql)
            self.assertIn("embedding vector(1024)", sql)
            with closing(sqlite3.connect(output / "sentences.sqlite3")) as db:
                original_ids = db.execute("SELECT id FROM sentences ORDER BY id").fetchall()
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            build(data, output)
            with closing(sqlite3.connect(output / "sentences.sqlite3")) as db:
                self.assertEqual(original_ids, db.execute("SELECT id FROM sentences ORDER BY id").fetchall())
            document.write_text('# Replacement\n\n**Topic:** Logistics\n\nOne updated policy.\n', encoding="utf-8")
            self.assertEqual(build(data, output)["sentence_count"], 1)
            with closing(sqlite3.connect(output / "sentences.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM sentences").fetchone()[0], 1)

    def test_repository_corpus_coverage_and_vectors(self):
        data = Path(__file__).resolve().parent / "data"
        documents, chunks = collect(data)
        self.assertEqual(len(documents), len(list(data.rglob("*.md"))))
        self.assertEqual({meta["topic"] for _, meta in documents}, {"Billing", "Facilities", "General Praise", "Logistics", "Technical"})
        self.assertEqual(len({row[0] for row in chunks}), len(chunks))
        for _, _, text, meta, vector in chunks:
            self.assertTrue(text.strip())
            self.assertEqual(meta["paragraph_text"][meta["sentence_start"]:meta["sentence_end"]], text)
            self.assertTrue(meta["section_path"])
            self.assertIsNotNone(meta["document_code"])
            self.assertIn(meta["page"], range(1, 6))
            self.assertEqual(len(struct.pack(f"<{DIMENSIONS}f", *vector)), 4096)
            self.assertAlmostEqual(sum(value * value for value in vector), 1, places=6)
            self.assertFalse(text.startswith(("#", "<div", "**Document")))


if __name__ == "__main__":
    unittest.main()
