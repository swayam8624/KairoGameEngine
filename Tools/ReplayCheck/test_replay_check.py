"""Run with python3 -m unittest discover -s Tools/ReplayCheck."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "WebLab"
GOOD = (HERE / "fixtures/baseline.jsonl").read_bytes()
CHANGED = (HERE / "fixtures/changed.jsonl").read_bytes()


class Check(unittest.TestCase):
    def run_pair(self, a, b, code, *opts):
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / name for name in ("old", "new")]
            for f, data in zip(files, (a, b)):
                f.write_bytes(data)
            proc = subprocess.run([sys.executable, HERE / "replay_check.py", *files, *opts],
                                  capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, code, proc.stderr)
            self.assertNotIn(folder.encode(), proc.stdout + proc.stderr)
            return json.loads(proc.stdout)

    def test_equal(self):
        self.assertEqual(self.run_pair(GOOD, GOOD, 0), dict(status="equal", samples=4))

    def test_private(self):
        self.assertEqual(self.run_pair(GOOD, CHANGED, 1),
                         dict(status="changed", reason="state", tick=3, field_count=2))

    def test_details(self):
        self.assertEqual(self.run_pair(GOOD, CHANGED, 1, "--details")["fields"],
                         {"kills": [1, 0], "won": [True, False]})

    def test_length(self):
        out = self.run_pair(GOOD, b"\n".join(GOOD.splitlines()[:-1]), 1)
        self.assertEqual((out["reason"], out["tick"]), ("different_length", 3))

    def test_malformed(self):
        for data in [b"", b"\xff", GOOD.splitlines()[0], CHANGED + b"bad\n",
                     GOOD.replace(b'"tick":2', b'"tick":3'), GOOD.replace(b'10}', b'false}'),
                     GOOD.replace(b'"gate"', b'"other"'), GOOD.replace(b'10}', b'11}'),
                     GOOD.replace(b'"tick":0', b'"tick":0,"tick":0'),
                     GOOD.replace(b"false", b"0"), GOOD.replace(b"false", b"0", 1),
                     GOOD.replace(b'"shots"', b'"other"'), GOOD.replace(b"false", b"NaN"),
                     GOOD.replace(b"false", b"0.0"), GOOD.replace(b'false', b'9223372036854775808'),
                     GOOD + b"x" * 65537, GOOD + b'[' * 1500]:
            with self.subTest(start=data[:60]):
                self.assertEqual(self.run_pair(GOOD, data, 2)["status"], "invalid")

    def test_cloudbreak(self):
        with tempfile.TemporaryDirectory() as folder:
            base = WEB / "Cloudbreak.klab"
            trial = Path(folder) / "trial.klab"
            trial.write_bytes(base.read_bytes().replace(b"wave 6 3 3", b"wave 6 20 3"))
            traces = []
            for project in (base, trial):
                out = Path(folder) / (project.name + ".jsonl")
                cmd = ["node", HERE / "klab_trace.js", project, out]
                subprocess.run(cmd, check=True)
                self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
                traces.append(out.read_bytes())
            diff = self.run_pair(*traces, 1, "--details")
            self.assertEqual((diff["tick"], diff["fields"]), (1, {"enemy_hp": [3, 20]}))
            rows = [json.loads(line) for line in traces[1].splitlines()[1:]]
            self.assertEqual(next(r["tick"] for r in rows if r["state"]["lives"] < 3), 17)
            self.assertTrue(json.loads(traces[0].splitlines()[-1])["state"]["won"])

    @unittest.skipUnless((WEB / "build.py").exists(), "Requires Web Lab build sources")
    def test_web_policy(self):
        sys.path.insert(0, str(WEB))
        import build
        html = build.bundle({"player": False, "projects": {}}).decode()
        payload = re.search(r'application/octet-stream">([^<]+)', html)[1]
        player = base64.b64decode(json.loads(base64.b64decode(payload))["template"]).decode()
        for doc in (html, player):
            scripts = re.findall(r'<script>(.*?)</script>', doc, re.S)
            self.assertEqual(len(scripts), 3)
            hashes = [base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in scripts]
            self.assertEqual(hashes, re.findall(r"'sha256-([^']+)'", doc))
            self.assertIn("connect-src 'none'", doc)
            self.assertIn('name="referrer" content="no-referrer"', doc)
            self.assertNotIn("navigator.clipboard", doc)
            self.assertNotIn("Share project", doc)


if __name__ == "__main__":
    unittest.main()
