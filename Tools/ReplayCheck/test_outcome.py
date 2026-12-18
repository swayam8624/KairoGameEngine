"""Integration tests for the native simulation, documentation and outcome guard."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from balance_sweep import HERE, LAB, compile_runner, run, sweep
from outcome import evaluate
from replay_check import Invalid


class TestOutcome(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = compile_runner(Path(folder.name))
        cls.policy = json.loads((HERE / "fixtures/cloudbreak.json").read_text())
        cls.base = run(cls.exe)

    def test_native_browser(self):
        # Exercise winning and losing runs against the exact Web Lab adapter.
        program = """
const lab = require('./runtime.js'), fs = require('node:fs');
const project = lab.parse(fs.readFileSync('Cloudbreak.klab', 'ascii'));
for (let hp=1; hp<=20; hp++) {
    project.waves[0].health=hp;
    process.stdout.write(lab.defenseTrace(lab.encode(project)));
}"""
        web = subprocess.check_output(["node", "-e", program], cwd=LAB, timeout=30).splitlines()
        native = [line for hp in range(1, 21) for line in run(self.exe, hp).splitlines()]
        self.assertEqual(len(native), 20 * 212)
        self.assertEqual(len(native), len(web))
        for a, b in zip(native, web):
            self.assertEqual(json.loads(a), json.loads(b))

    def test_decisions(self):
        rows = sweep(self.exe)
        self.assertEqual([r["health"] for r in rows if r["status"] == "passed"], list(range(1, 10)))
        self.assertEqual([r["tick"] for r in rows[9:]], [20] + [17] * 10)
        self.assertEqual([r["health"] for r in rows if r["difference_tick"] is None], [3])

    def test_guard(self):
        def check(data=self.base, **options):
            return evaluate(io.BytesIO(data), {**self.policy, **options})
        self.assertEqual(check(run(self.exe, 9))["status"], "passed")
        self.assertEqual(check(run(self.exe, 10)), dict(status="failed", tick=20, rule="always"))
        self.assertEqual(check(final={"won": False}), dict(status="failed", tick=210, rule="final"))
        for opts in ({"samples": True}, {"final": {}}, {"final": {"won": 1}},
                     {"always": {"absent": 1}}, {"step_hz": 30}, {"scenario": "wrong"}):
            with self.assertRaises(Invalid):
                check(**opts)
        with self.assertRaises(Invalid):
            check(b"\n".join(self.base.splitlines()[:-1]))
        with self.assertRaises(ValueError):
            check(run(self.exe, 20) + b"broken\n")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private-name.jsonl"
            for raw, code in [(self.base, 0), (run(self.exe, 20), 1), (b"bad", 2)]:
                path.write_bytes(raw)
                proc = subprocess.run([sys.executable, HERE / "outcome.py",
                                       HERE / "fixtures/cloudbreak.json", path],
                                      capture_output=True, timeout=10)
                self.assertEqual(proc.returncode, code)
                self.assertNotIn(b"lives", proc.stdout)
                self.assertNotIn(b"private-name", proc.stdout + proc.stderr)

    def test_rejected_overrides(self):
        for option in ["", "+1", "-1", "21", "0", "10x", "4294967297"]:
            proc = subprocess.run([self.exe, LAB / "Cloudbreak.klab", "--health", option],
                                  capture_output=True, timeout=10)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, b"")
