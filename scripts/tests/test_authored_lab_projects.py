"""Portable C++23 replay and authoring transaction gates for specialized projects."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from kairo_lab_workbench import TEMPLATES, create, publish, read, command

ROOT = Path(__file__).resolve().parents[2]


class AuthoredLabTests(unittest.TestCase):
    def test_native_documents_and_rejection(self):
        compiler = shutil.which('c++')
        self.assertIsNotNone(compiler, 'Portable qualification requires a C++23 compiler')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            executable = root / 'lab-replay'
            subprocess.run([compiler, '-std=c++23', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(ROOT/'Runtime/KairoPlayer'), str(ROOT/'scripts/tests/authored_lab_replay.cpp'),
                            '-o', str(executable)], check=True, timeout=90)
            paths=[]
            for key, (_, source) in TEMPLATES.items():
                path=root/(key+'.klab');path.write_text(source,encoding='ascii');paths.append(path)
            subprocess.run([str(executable),*map(str,paths)],check=True,timeout=30)
            malformed = [
                TEMPLATES['relay-defense'][1].replace('#..P..P..P...#','#..P.=P..P...#'),
                TEMPLATES['relay-defense'][1].replace('build 3 2','build 1 3'),
                TEMPLATES['relay-defense'][1].replace('gold 12','gold 3'),
                TEMPLATES['relay-defense'][1].replace('tick 150','tick 1'),
                TEMPLATES['resource-relay'][1].replace('tick 100','tick 1'),
                TEMPLATES['resource-relay'][1].replace('goal 6','goal 6000'),
                TEMPLATES['midnight-signal'][1].replace('bridge listen decode','missing listen decode'),
                TEMPLATES['keeper-quest'][1].replace('0 0 1 0','1 0 1 0'),
                TEMPLATES['keeper-quest'][1]+'unknown record\n',
                'a'*16385,
            ]
            for i, source in enumerate(malformed):
                path=root/f'bad{i}.klab';path.write_text(source,encoding='ascii')
                result=subprocess.run([str(executable),str(path)],capture_output=True,timeout=30)
                self.assertNotEqual(result.returncode,0)

    def test_publication_preserves_baseline_and_rejects_stale_edits(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('kairo_lab_workbench.validate',return_value='validated') as validate:
                path=create('keeper-quest',root,'Quest Copy',root/'host')
                original=read(path)
                self.assertEqual(original,TEMPLATES['keeper-quest'][1].encode('ascii'))
                with self.assertRaises(FileExistsError):create('keeper-quest',root,'Quest Copy',root/'host')
                revised=original.replace(b'THE KEEPER THANKS YOU',b'THE VILLAGE THANKS YOU')
                publish(root/'host',path,original,revised)
                self.assertEqual(read(path),revised)
                with self.assertRaises(ValueError):publish(root/'host',path,original,original)
                with patch('kairo_lab_workbench.validate',side_effect=ValueError('bad document')):
                    with self.assertRaises(ValueError):publish(root/'host',path,revised,b'invalid')
                self.assertEqual(read(path),revised)
                self.assertEqual(list(path.parent.iterdir()),[path])
                self.assertGreaterEqual(validate.call_count,2)

if __name__=='__main__':unittest.main()
