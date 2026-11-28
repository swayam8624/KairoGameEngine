"""First-party racing source, local executable staging and progression tests."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from kairo_hub_core import ROOT, sample_files
from kairo_racing_workbench import EXE, create, command


class RacingTemplateTests(unittest.TestCase):
    def test_native_ordered_gate_progression(self):
        compiler=shutil.which('c++')
        self.assertIsNotNone(compiler)
        source=ROOT/'Samples/KairoRacingGame/RaceProgressTests.cpp'
        with tempfile.TemporaryDirectory() as temporary:
            executable=Path(temporary)/'race-test'
            subprocess.run([compiler,'-std=c++23','-Wall','-Wextra','-Werror',str(source),
                            '-o',str(executable)],check=True,timeout=60)
            subprocess.run([str(executable)],check=True,timeout=10)

    def test_copy_preserves_source_and_stages_exact_host(self):
        source=ROOT/'Samples/CheckpointSprint'
        def inventory():
            return {str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sample_files(source)}
        before=inventory()
        with tempfile.TemporaryDirectory() as temporary:
            parent=Path(temporary)
            host=parent/EXE
            host.write_bytes(b'fixture native executable')
            host.chmod(0o755)
            with patch('kairo_racing_workbench.run',return_value='validated') as validate:
                project=create(parent,'My Sprint',host,ROOT)
                self.assertEqual((project.parent/'Build/Development'/EXE).read_bytes(),host.read_bytes())
                self.assertIn('name "My Sprint"',project.read_text())
                self.assertIn('--drive-smoke',command(host,project,'smoke','vulkan'))
                with self.assertRaises(FileExistsError):create(parent,'My Sprint',host,ROOT)
                self.assertEqual(validate.call_count,1)
            with patch('kairo_racing_workbench.run',side_effect=ValueError('invalid project')):
                with self.assertRaises(ValueError):create(parent,'Rejected Race',host,ROOT)
                self.assertFalse((parent/'Rejected Race').exists())
        self.assertEqual(before,inventory())

if __name__=='__main__':unittest.main()
