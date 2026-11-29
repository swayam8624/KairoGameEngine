"""Fixture-only transaction and inventory tests for standalone specialized exports."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kairo_specialized_export as specialized
import kairo_specialized_launch as launch


class SpecializedExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.studio = self.root / 'studio'
        (self.studio / 'scripts').mkdir(parents=True)
        (self.studio / 'LICENSE').write_text('first party fixture\n', encoding='utf-8')
        for modules in specialized.MODULES.values():
            for module in modules:
                (self.studio / 'scripts' / module).write_text('# fixture\n', encoding='utf-8')
        self.studio.joinpath('scripts/kairo_specialized_launch.py').write_text(
            (Path(__file__).resolve().parents[1] / 'kairo_specialized_launch.py').read_text(encoding='utf-8'),
            encoding='utf-8')
        (self.studio / 'KairoNotices').mkdir()
        (self.studio / 'KairoNotices/NOTICE.txt').write_text('notice\n', encoding='utf-8')
        for tools in specialized.TOOLSETS.values():
            for tool in tools:
                path = self.studio / 'build/game-clang' / tool
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(sys.executable, path)
                path.chmod(0o755)
        self.projects = self.root / 'projects'
        self.projects.mkdir()

    def project(self, game):
        if game in ('surface', 'caves'):
            folder = self.projects / game
            folder.mkdir()
            project = folder / 'World.ksurvival'
            project.write_text('{"fixture": true}\n', encoding='utf-8')
            (folder / 'World.ksave').write_bytes(b'initialized fixture save')
            return project
        if game == 'racing':
            folder = self.projects / 'race'
            folder.mkdir()
            project = folder / 'Project.kproject'
            project.write_text('kairo-project 1\n', encoding='utf-8')
            (folder / 'Assets.kassets').write_text('asset fixture\n', encoding='utf-8')
            return project
        project = self.projects / (game + '.klab')
        project.write_text('kairo-lab fixture\n', encoding='utf-8')
        return project

    def export_one(self, game, key):
        destination = self.root / 'output'
        destination.mkdir(exist_ok=True)
        archive = destination / (key + '.zip')
        extracted = destination / key
        project = None if game == 'coop' else self.project(game)
        sha = specialized.export(self.studio, game, key, project, archive, extracted)
        self.assertEqual(len(sha), 64)
        inventory = launch.verified_bundle(extracted)
        manifest = launch.read_manifest(extracted, inventory)
        self.assertEqual(manifest['kind'], 'survival' if game in ('surface', 'caves') else game)
        self.assertEqual(manifest['id'], key)
        return archive, extracted, manifest

    def test_all_nine_specialized_game_exports_include_required_assets(self):
        for key in ('relay-defense', 'resource-relay', 'mining-colony', 'keeper-quest', 'midnight-signal'):
            with self.subTest(game=key):
                _, extracted, manifest = self.export_one('lab', key)
                self.assertTrue((extracted / manifest['project']).is_file())
        for game in ('racing', 'surface', 'caves', 'coop'):
            with self.subTest(game=game):
                _, extracted, manifest = self.export_one(game, 'local-coop' if game == 'coop' else game)
                if game == 'racing':
                    self.assertTrue((extracted / 'project/Assets.kassets').is_file())
                if game in ('surface', 'caves'):
                    self.assertTrue((extracted / 'project/World.ksave').is_file())
                if game == 'coop':
                    self.assertEqual(manifest['project'], '')

    def test_export_collision_and_missing_survival_save_leave_outputs_absent(self):
        output = self.root / 'output'
        output.mkdir()
        project = self.project('surface')
        (project.parent / 'World.ksave').unlink()
        archive, extracted = output / 'surface.zip', output / 'surface'
        with self.assertRaises(ValueError):
            specialized.export(self.studio, 'surface', 'surface', project, archive, extracted)
        self.assertFalse(archive.exists())
        self.assertFalse(extracted.exists())

    def test_installation_publication_failure_rolls_back_archive(self):
        output = self.root / 'output'
        output.mkdir()
        project = self.project('lab')
        archive, extracted = output / 'lab.zip', output / 'lab'
        extract = specialized.extract

        def occupy_install_path(candidate, target, sha):
            target.mkdir()
            return extract(candidate, target, sha)

        with mock.patch.object(specialized, 'extract', side_effect=occupy_install_path):
            with self.assertRaisesRegex(ValueError, 'Installation already exists'):
                specialized.export(self.studio, 'lab', 'lab', project, archive, extracted)
        self.assertFalse(archive.exists())
        self.assertTrue(extracted.is_dir())

    def test_tampered_bundle_is_rejected_before_launch(self):
        _, extracted, manifest = self.export_one('lab', 'relay-defense')
        path = extracted / manifest['project']
        path.chmod(0o644)
        path.write_text('altered\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            launch.verified_bundle(extracted)

    def test_survival_save_creation_is_exclusive_and_preserves_partial_user_data(self):
        source_project = self.project('surface')
        destination = self.root / 'save-root' / 'world'
        destination.parent.mkdir()
        result = launch.initialize_save(source_project, source_project.parent / 'World.ksave', destination)
        self.assertEqual(result.read_bytes(), source_project.read_bytes())
        self.assertEqual((destination / 'World.ksave').read_bytes(), b'initialized fixture save')
        incomplete = destination.parent / 'incomplete'
        incomplete.mkdir()
        (incomplete / 'notes.txt').write_text('preserve me')
        with self.assertRaises(ValueError):
            launch.initialize_save(source_project, source_project.parent / 'World.ksave', incomplete)
        self.assertEqual((incomplete / 'notes.txt').read_text(), 'preserve me')


if __name__ == '__main__':
    unittest.main()
