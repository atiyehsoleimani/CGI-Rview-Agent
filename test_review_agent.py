"""Grounding, isolation and real HTTP serialization checks; no live model needed."""

import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import tempfile
from threading import Thread
from types import SimpleNamespace
import unittest

from erp_tool import ERPTool
from review_agent import ReviewAgent, evidence_revision, format_sources
from semantic_store import KnowledgeSearch, OllamaEmbedder
from vector_store import ROOT, build


BASELINE = {"topic": "Facilities", "urgency": "Medium", "department": "Maintenance", "draft_response": "Thanks", "suggested_solution": "Inspect the issue."}


class ERPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "hotel_reviews.csv").open(encoding="utf-8", newline="") as stream:
            cls.reviews = list(csv.DictReader(stream))

    def test_shuttle_booking_join_and_vehicle(self):
        result = ERPTool()(self.reviews[0])
        trips = [s for s in result["sources"] if s["table"] == "transport_trips"]
        self.assertTrue(trips)
        self.assertEqual({s["record"]["booking_id"] for s in trips}, {1})
        self.assertTrue(any(s["table"] == "vehicles" and s["record"]["status"] == "in_repair" for s in result["sources"]))
        self.assertNotIn("email", json.dumps(result))

    def test_all_reviews_foreign_keys_stay_scoped_and_no_future_orders(self):
        bookings = {b["id"]: b for b in json.loads((ROOT / "erp/bookings.json").read_text())}
        guests = {g["id"]: g for g in json.loads((ROOT / "erp/guests.json").read_text())}
        for review in self.reviews:
            for source in ERPTool()(review)["sources"]:
                record = source["record"]
                if source["table"] in {"transport_trips", "luggage_log", "room_service_orders", "billing_charges"}:
                    booking = bookings[record["booking_id"]]
                    self.assertEqual(guests[booking["guest_id"]]["name"], review["customer_name"])
                    self.assertLessEqual(booking["check_in"], review["date"])
                    self.assertGreaterEqual(booking["check_out"], review["date"])
                if source["table"] == "maintenance_orders":
                    self.assertLessEqual(record["created_at"][:10], review["date"])

    def test_unknown_guest_never_gets_guest_specific_records(self):
        result = ERPTool()({"review_text": "I was charged twice for the minibar", "customer_name": "Unknown", "date": "2026-11-07"})
        self.assertEqual(result["booking_match"], "none")
        self.assertEqual(result["sources"], [])

    def test_missing_date_does_not_match_guest_bookings(self):
        result = ERPTool()({"review_text": "the shuttle never arrived", "customer_name": "Diana"})
        self.assertFalse(any(s["table"] in {"bookings", "transport_trips"} for s in result["sources"]))

    def test_overlapping_bookings_are_not_silently_resolved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "erp").mkdir()
            (root / "erp/guests.json").write_text(json.dumps([{"id": 1, "name": "Guest"}]))
            bookings = [{"id": i, "guest_id": 1, "room_id": i, "check_in": "2026-11-01", "check_out": "2026-11-09"} for i in (1, 2)]
            (root / "erp/bookings.json").write_text(json.dumps(bookings))
            result = ERPTool(root)({"review_text": "noise through the walls", "customer_name": "Guest", "date": "2026-11-03"})
            self.assertEqual(result["booking_match"], "ambiguous")
            self.assertTrue(all(s["scope"] == "candidate_booking" for s in result["sources"]))


class EmbeddingTests(unittest.TestCase):
    def test_real_http_embedding_contract_and_semantic_cache(self):
        requests_seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests_seen.append((self.path, payload))
                # Controlled semantic stand-in: the paraphrase and pool passage
                # intentionally have the same vector despite no word overlap.
                vectors = [[1.0, 0.0] if ("pool" in text.casefold() or "aquatic" in text.casefold()) else [0.0, 1.0] for text in payload["input"]]
                body = json.dumps({"embeddings": vectors}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "data/facilities").mkdir(parents=True)
                document = root / "data/facilities/policy.md"
                document.write_text('# Facilities\n\n**Topic:** Facilities\n\n## Page 2 of 5 - Pool\n\nPool closure requires notice.\n\nGym equipment needs inspection.\n')
                embedder = OllamaEmbedder(f"http://127.0.0.1:{server.server_port}", "test-embeddings")
                first = KnowledgeSearch(root, embedder)("Aquatic access was unavailable")
                self.assertEqual(first["mode"], "semantic")
                self.assertEqual(first["sources"][0]["page"], 2)
                self.assertIn("Pool closure", first["sources"][0]["excerpt"])
                self.assertEqual(len(requests_seen), 2)  # index batch and query
                KnowledgeSearch(root, embedder)("Aquatic access was unavailable")
                self.assertEqual(len(requests_seen), 3)  # reused persistent index
                document.write_text(document.read_text() + '\nPool reopening needs sign-off.\n')
                KnowledgeSearch(root, embedder)("Aquatic access was unavailable")
                self.assertEqual(len(requests_seen), 5)  # document change rebuilds
                self.assertTrue(all(path == "/api/embed" and payload["model"] == "test-embeddings" and payload["truncate"] is False for path, payload in requests_seen))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_unreachable_embeddings_use_labelled_lexical_fallback(self):
        class BrokenEmbedder:
            identity = "unavailable-test"

            def __call__(self, texts):
                raise ConnectionError("unreachable")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "data").mkdir()
            (root / "data/policy.md").write_text('# Policy\n\n**Topic:** Facilities\n\n## Page 2 of 5 - Pool\n\nPool closure requires notice.\n')
            build(root / "data", root / "vector_db")
            result = KnowledgeSearch(root, BrokenEmbedder())("pool closure")
            self.assertEqual(result["mode"], "lexical_fallback")
            self.assertTrue(result["warnings"])
            self.assertTrue(result["sources"])


class AgentTests(unittest.TestCase):
    def tools(self):
        knowledge = {"source_id": "K1", "kind": "handbook", "label": "Facilities handbook, page 2", "path": "data/facilities/policy.md", "matched_text": "Pool closure requires notice.", "excerpt": "Pool closure requires notice."}
        erp = {"source_id": "ERP:assets:3", "kind": "erp", "label": "ERP assets, row 3", "path": "erp/assets.json", "scope": "facility_context", "record": {"id": 3, "status": "under_maintenance"}}
        return {"knowledge_tool": lambda *args, **kwargs: {"sources": [knowledge], "mode": "semantic"}, "erp_tool": lambda *args: {"sources": [erp], "booking_match": "none"}}

    def client(self, fabricated=False):
        payload = {**{k: BASELINE[k] for k in ("topic", "urgency", "department", "draft_response")}, "actions": [{"text": "Confirm pool status and notify guests.", "source_ids": ["K999" if fabricated else "K1", "ERP:assets:3"]}]}
        create = lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))])
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    def test_model_actions_reference_both_tools_and_export_sources(self):
        agent = ReviewAgent(client=self.client(), **self.tools())
        result = agent.run({"review_text": "pool closed"}, BASELINE)
        self.assertEqual(set(agent.tools), {"search_knowledge", "find_erp_evidence"})
        self.assertEqual(result["generation_mode"], "model_grounded")
        self.assertEqual(result["suggested_solution"], "Confirm pool status and notify guests.")
        self.assertEqual({s["source_id"] for s in result["sources"]}, {"K1", "ERP:assets:3"})
        self.assertIn("page 2", format_sources(result["sources"]))
        self.assertEqual(len(result["tool_trace"]), 2)

    def test_fabricated_citation_rejects_generation(self):
        result = ReviewAgent(client=self.client(fabricated=True), **self.tools()).run({"review_text": "pool closed"}, BASELINE)
        self.assertEqual(result["generation_mode"], "offline_evidence")
        self.assertNotIn("K999", result["suggested_solution"])
        self.assertTrue(result["evidence_warnings"])
        self.assertIn("snapshot context", result["suggested_solution"])

    @unittest.skipUnless(importlib.util.find_spec("openai"), "Install requirements.txt for HTTP chat integration")
    def test_openai_http_chat_serializes_both_tool_outputs(self):
        from openai import OpenAI

        seen = []
        completion = self.client().chat.completions.create().choices[0].message.content

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, payload))
                body = json.dumps({"id": "test", "object": "chat.completion", "created": 0, "model": "qwen3.5:4b", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": completion}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with OpenAI(base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key="test", max_retries=0) as client:
                result = ReviewAgent(client=client, **self.tools()).run({"review_text": "pool closed"}, BASELINE)
            self.assertEqual(result["generation_mode"], "model_grounded")
            self.assertEqual(seen[0][0], "/v1/chat/completions")
            messages = seen[0][1]["messages"]
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "tool", "tool"])
            self.assertEqual({c["function"]["name"] for c in messages[2]["tool_calls"]}, {"search_knowledge", "find_erp_evidence"})
            self.assertIn("K1", messages[3]["content"])
            self.assertIn("ERP:assets:3", messages[4]["content"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_tool_failures_produce_no_invented_evidence(self):
        def fail(*args, **kwargs):
            raise OSError()
        result = ReviewAgent(knowledge_tool=fail, erp_tool=fail).run({"review_text": "pool closed"}, BASELINE, offline=True)
        self.assertEqual(result["sources"], [])
        self.assertIn("No supporting", result["suggested_solution"])
        self.assertEqual(len(result["tool_trace"]), 2)

    def test_cache_revision_changes_with_erp_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "erp").mkdir()
            table = root / "erp/assets.json"
            table.write_text('[]')
            before = evidence_revision(root)
            table.write_text('[{"id": 1}]')
            self.assertNotEqual(before, evidence_revision(root))


if __name__ == "__main__":
    unittest.main()
