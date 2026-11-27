"""Streamlit integration checks. Run with the dependencies in requirements.txt."""

import importlib.util
import os
from unittest.mock import patch
import unittest

from vector_store import ROOT


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Install requirements.txt for Streamlit integration tests")
class AppTests(unittest.TestCase):
    def test_offline_reviews_custom_input_and_jira_citations(self):
        from streamlit.testing.v1 import AppTest

        source = (ROOT / "app.py").read_text(encoding="utf-8")
        # Change only test defaults: no model/network requests or cache writes.
        source = source.replace('ROOT = Path(__file__).resolve().parent', f'ROOT = Path({str(ROOT)!r})')
        source = source.replace('st.checkbox("Use offline evidence demo (skip Ollama)", value=False)', 'st.checkbox("Use offline evidence demo (skip Ollama)", value=True)')
        source = source.replace('st.checkbox("Use disk cache (`triage_cache.json`)", value=True)', 'st.checkbox("Use disk cache (`triage_cache.json`)", value=False)')
        with patch.dict(os.environ, {"JIRA_BASE_URL": "", "JIRA_USER_EMAIL": "", "JIRA_API_TOKEN": ""}):
            app = AppTest.from_string(source, default_timeout=60).run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            processed = app.session_state["processed_df"]
            self.assertEqual(len(processed), 25)
            self.assertTrue(all(len(trace) == 2 for trace in processed["tool_trace"]))
            self.assertTrue(all(mode == "lexical_fallback" for mode in processed["retrieval_mode"]))

            button = next(b for b in app.button if b.key == "jira_btn_REV-001")
            button.click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            payload = app.session_state["jira_tickets"]["REV-001"]["payload"]
            description = payload["fields"]["description"]
            self.assertIn("Evidence Sources:", description)
            self.assertIn("ERP:transport_trips:1", description)
            self.assertIn("Logistics handbook, page", description)

            next(t for t in app.text_area if t.label == "Guest review").set_value("The pool was closed for our entire stay.")
            next(t for t in app.text_input if t.label.startswith("Guest name")).set_value("Unknown")
            next(b for b in app.button if b.label == "Find evidence and recommend actions").click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            result = app.session_state["custom_analysis"]
            self.assertEqual(len(result["tool_trace"]), 2)
            self.assertTrue(any(s["kind"] == "handbook" and s["page"] == 2 for s in result["sources"]))
            self.assertFalse(any(s.get("table") == "bookings" for s in result["retrieved_sources"]))


if __name__ == "__main__":
    unittest.main()
