#!/usr/bin/env python3
"""Run shared synthetic decode/export fixtures; never read a real collection.

Usage: python3 tools/selftest_app_format.py [path/to/format_contract_cases.json]
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import check_app_format as CAF

HERE = Path(__file__).resolve().parent
FIXTURES = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else HERE / "fixtures/format_contract_cases.json"


class ContractTests(unittest.TestCase):
    def test_shared_cases(self):
        cases = json.loads(FIXTURES.read_text(encoding="utf8"))
        with tempfile.TemporaryDirectory() as folder:
            spec = (HERE.parent / "APP-FORMAT.md").read_text(encoding="utf8")
            for case in cases:
                with self.subTest(case=case["name"]):
                    doc = json.loads(case["json"], parse_constant=CAF.invalid_constant)
                    warnings = []
                    errors = CAF.check_decoder(doc, warnings)
                    self.assertEqual(not errors, case["decode"], errors)
                    if "errorPath" in case:
                        self.assertTrue(any(e.startswith(case["errorPath"] + ":") for e in errors), errors)
                    if "warningPath" in case:
                        self.assertTrue(any(e.startswith(case["warningPath"] + ":") for e in warnings), warnings)
                    errors = CAF.check(doc, folder) + CAF.check_hidden(doc, folder) + CAF.doc_sync(doc, spec)
                    self.assertEqual(not errors, case["export"], errors)
            print(f"Shared fixtures: {len(cases)} cases")

    def test_existing_image_integrity(self):
        # Existence checks need only files, not real artwork or image decoding.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            images = root / "images"
            images.mkdir()
            for name in ("photo.jpg", "cover.jpg", "hidden.jpg", "connecting.jpg"):
                (images / name).touch()
            doc = {"albums": [{"id": "test", "title": "Synthetic", "coverPath": "images/cover.jpg", "pages": []}],
                   "cards": [{"id": "test:1:1", "album": "test", "page": 1, "slot": 1, "name": "Synthetic",
                              "photoPath": "images/photo.jpg", "imageList": [{"path": "images/photo.jpg"}],
                              "hiddenDetail": {"title": "Synthetic", "text": "Synthetic", "path": "images/hidden.jpg"}}],
                   "connectingArt": [{"slug": "synthetic", "image": "images/connecting.jpg"}]}
            self.assertEqual(CAF.check(doc, folder) + CAF.check_hidden(doc, folder), [])
            for name in ("photo.jpg", "cover.jpg", "hidden.jpg", "connecting.jpg"):
                (images / name).unlink()
            errors = CAF.check(doc, folder) + CAF.check_hidden(doc, folder)
            self.assertEqual(len(errors), 4, errors)
            self.assertTrue(all("file not found" in e for e in errors), errors)
            self.assertEqual(CAF.check_decoder(doc), [])

    def test_cli(self):
        cases = json.loads(FIXTURES.read_text(encoding="utf8"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "collection.json"
            for case in cases:
                with self.subTest(case=case["name"]):
                    path.write_text(case["json"], encoding="utf8")  # lint: allow-write (temp synthetic data)
                    for flag, expected in (([], case["export"]), (["--decode-only"], case["decode"])):
                        r = subprocess.run([sys.executable, str(HERE / "check_app_format.py"), *flag, str(path)],
                                           capture_output=True, text=True)
                        self.assertEqual(r.returncode, 0 if expected else 1, r.stdout + r.stderr)
                        self.assertNotIn("Traceback", r.stderr)
                        if "errorPath" in case and flag:
                            self.assertIn(case["errorPath"] + ":", r.stdout)
            path.write_text('{"albums":[],"cards":[],"price":NaN}', encoding="utf8")  # lint: allow-write
            r = subprocess.run([sys.executable, str(HERE / "check_app_format.py"), str(path)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("not a JSON number", r.stderr)


if __name__ == "__main__":
    unittest.main()
