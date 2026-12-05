import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from msgen import build, selfcheck  # noqa: E402
from msgen.config import load_config  # noqa: E402

CFG = os.path.join(ROOT, "examples", "sample-site", "site.json")
TODAY = dt.date(2026, 12, 5)


def write(path, obj):
    with open(path, "w") as fh:
        json.dump(obj, fh)


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "dist")
        self.cfg = load_config(CFG)

    def tearDown(self):
        self.tmp.cleanup()

    def test_builds_and_passes_selfcheck(self):
        info = build.build(self.cfg, self.out, TODAY)
        self.assertEqual(info["events"], 9)  # the one past event is dropped
        self.assertEqual(selfcheck.run_checks(self.cfg, self.out, TODAY), [])
        page = open(os.path.join(self.out, "index.html"), encoding="utf-8").read()
        self.assertNotIn("Past Event That Must Not Show", page)

    def test_faq_matches_jsonld(self):
        build.build(self.cfg, self.out, TODAY)
        bad = selfcheck.run_checks(self.cfg, self.out, TODAY)
        self.assertFalse([b for b in bad if "FAQ" in b])

    def test_selfcheck_catches_banned_word(self):
        build.build(self.cfg, self.out, TODAY)
        p = os.path.join(self.out, "index.html")
        txt = open(p, encoding="utf-8").read().replace("Frequently asked questions", "The cheapest tickets")
        open(p, "w", encoding="utf-8").write(txt)
        self.assertTrue(any("cheapest" in b for b in selfcheck.run_checks(self.cfg, self.out, TODAY)))

    def test_cli_roundtrip(self):
        r = subprocess.run([sys.executable, "-m", "msgen", "build", CFG, "--out", self.out, "--today", "2026-12-05"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, "-m", "msgen", "check", CFG, "--out", self.out, "--today", "2026-12-05"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("PASS", r.stdout)


class FixedFeedTests(unittest.TestCase):
    def test_lastmod_and_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            feed = {"events": [
                {"id": "a", "venue": "sample-arena", "title": "Act A", "date": "2027-01-10", "time": "7 PM", "url_path": "/tickets/a/"},
            ]}
            with open(CFG) as fh:
                site = json.load(fh)
            site["source"] = {"adapter": "file", "path": "feed.json"}
            write(os.path.join(tmp, "feed.json"), feed)
            write(os.path.join(tmp, "site.json"), site)
            cfg = load_config(os.path.join(tmp, "site.json"))
            out = os.path.join(tmp, "dist")
            build.build(cfg, out, dt.date(2026, 12, 5))
            same = build.build(cfg, out, dt.date(2026, 12, 6))
            self.assertFalse(same["changed"])
            self.assertEqual(same["lastmod"], "2026-12-05")  # unchanged set keeps old lastmod
            feed["events"].append({"id": "b", "venue": "sample-arena", "title": "Act B", "date": "2027-02-01", "url_path": "/tickets/b/"})
            write(os.path.join(tmp, "feed.json"), feed)
            moved = build.build(cfg, out, dt.date(2026, 12, 7))
            self.assertTrue(moved["changed"])
            self.assertEqual(moved["lastmod"], "2026-12-07")
            self.assertEqual(moved["added"], ["b"])


if __name__ == "__main__":
    unittest.main()
