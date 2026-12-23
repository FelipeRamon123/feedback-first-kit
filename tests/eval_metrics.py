"""Deterministic checks of the evaluation measurement, not model quality."""
import json
from pathlib import Path
import unittest
from evals import wer, FIX

class EvalMetrics(unittest.TestCase):
    def test_wer(self):
        self.assertEqual(wer("Olá, mundo!", "Olá mundo"), 0)
        self.assertEqual(wer("one two", "one three"), .5)
        self.assertEqual(wer("one two", "one"), .5)
        self.assertEqual(wer("one two", "one two extra"), .5)
        self.assertEqual(wer("one two", ""), 1)
        with self.assertRaises(ValueError):
            wer("", "one")

    def test_fixtures(self):
        speech = json.loads((FIX / "speech.json").read_text())
        rewrite = json.loads((FIX / "rewrite.json").read_text())
        self.assertTrue(all(x["reference"] and x["language"] for x in speech))
        self.assertTrue(all((FIX / x["file"]).is_file() if "file" in x else x["voice"] for x in speech))
        self.assertTrue(all(x["input"] and x["checks"] for x in rewrite))

if __name__ == "__main__":
    unittest.main(verbosity=2)
