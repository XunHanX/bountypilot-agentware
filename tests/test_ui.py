from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "web" / "app.js").read_text(encoding="utf-8")


class BountyPilotUITests(unittest.TestCase):
    def test_metrics_distinguish_candidate_evaluations_from_verification(self):
        self.assertIn("CANDIDATES EVALUATED", HTML)
        self.assertIn("Not a count of fully verified requirements", HTML)
        self.assertNotIn("REQUIREMENTS CHECKED", HTML)
        self.assertNotIn("opportunity requirements were checked", JS)

    def test_incomplete_details_and_source_warnings_are_explicit(self):
        self.assertIn('id="details-alert"', HTML)
        self.assertIn("DETAILS INCOMPLETE", JS)
        self.assertIn("source_warning", JS)
        self.assertIn("requirements_data_received", JS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
