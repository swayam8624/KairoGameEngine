"""Validate all 23 authoring starters and replay the four new worlds."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from kairo_hub_core import ROOT, TEMPLATES, create, sample_files
from kairo_template_variants import SPECS
from kairo_world2d_editor import World


def inventory(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sample_files(root)}


class ExpandedCatalogTests(unittest.TestCase):
    def test_every_catalog_entry_is_a_distinct_project_and_source_is_unchanged(self):
        self.assertEqual(len(TEMPLATES), 23)
        self.assertEqual(len({t.key for t in TEMPLATES}), len(TEMPLATES))
        sources = {t.sample for t in TEMPLATES if t.sample}
        before = {name: inventory(ROOT / 'Samples' / name) for name in sources}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fingerprints = set()
            for template in TEMPLATES:
                with self.subTest(template=template.key):
                    project = create(template.key, 'Catalog ' + template.key, root, ROOT)
                    self.assertTrue((project.parent / 'Assets.kassets').is_file())
                    self.assertTrue(list((project.parent / 'Scenes').glob('*.kscene')))
                    # Ignore descriptor renaming and documentation: content itself must differ.
                    files = inventory(project.parent)
                    signature = tuple(sorted((name, digest) for name, digest in files.items()
                                             if name.startswith(('Config/', 'Scenes/'))))
                    self.assertNotIn(signature, fingerprints)
                    fingerprints.add(signature)
                    self.assertIn('name "Catalog ' + template.key + '"', project.read_text())
                    with self.assertRaises(FileExistsError):
                        create(template.key, 'Catalog ' + template.key, root, ROOT)
        self.assertEqual(before, {name: inventory(ROOT / 'Samples' / name) for name in sources})

    def test_new_games_finish_in_real_cpp23_core(self):
        compiler = shutil.which('c++')
        if compiler is None:
            self.skipTest('C++ compiler unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            worlds = []
            for key, spec in SPECS.items():
                project = create(key, 'Replay ' + key, root, ROOT)
                config = project.parent / 'Config'
                world = World.parse((config / 'World.k2d').read_bytes())
                self.assertEqual(world.mode, spec['mode'])
                self.assertEqual(sum(a.kind == 'collect' for a in world.actors), len(spec['coins']))
                self.assertIn('levels 1\nmain\n', (config / 'Campaign.kcampaign').read_text())
                worlds.append(config / 'World.k2d')
            binary = root / 'replay'
            subprocess.run([compiler, '-std=c++23', '-Wall', '-Wextra', '-Werror', '-O2',
                            '-I' + str(ROOT / 'Runtime/KairoPlayer'),
                            str(ROOT / 'scripts/tests/template_game_replay.cpp'), '-o', str(binary)],
                           check=True, timeout=90)
            subprocess.run([str(binary), *map(str, worlds)], check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
