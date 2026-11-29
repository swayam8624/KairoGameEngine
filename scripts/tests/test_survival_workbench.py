"""Check survival project identity, non-mutating regression and single-writer gate."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from kairo_survival_workbench import World, decode, read, create, command, exclusive, MAX_SEED

class SurvivalProjects(unittest.TestCase):
    def test_manifest_bounds(self):
        world=World('My Surface','surface',MAX_SEED,True)
        self.assertEqual(decode(world.encode()),world)
        for bad in [
            b'{"schema":1,"schema":1}', b'[]', b' '*4097,
            World('../escape','surface',42,True).encode(),
            World('Bad','surface',-1,False).encode(),
            World('Bad','surface',MAX_SEED+1,False).encode(),
            World('Bad','surface',True,False).encode(),
            World('Bad','caves',42,True).encode(),
            World('Bad','unknown',42,False).encode(),
        ]:
            with self.subTest(bad=bad[:80]),self.assertRaises(ValueError):
                decode(bad)

    def test_creation_and_save_isolation(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent=Path(temporary)
            host=parent/'host'
            host.touch()
            with patch('kairo_survival_workbench.run',return_value='validated') as native:
                project=create(parent,'Cave Copy','caves',123,False,parent)
                self.assertEqual(read(project),World('Cave Copy','caves',123,False))
                self.assertFalse((project.parent/'World.ksave').exists())
                with self.assertRaises(FileExistsError):
                    create(parent,'Cave Copy','caves',42,False,parent)
                self.assertEqual(native.call_count,2)
                self.assertEqual([call.args[2] for call in native.call_args_list],['initialize','validate'])
            save=project.parent/'World.ksave'
            save.write_bytes(b'existing user save')
            with patch('kairo_survival_workbench.binary',return_value=host):
                play=command(parent,project,'play','vulkan')
                self.assertEqual(play[play.index('--seed')+1],'123')
                self.assertEqual(play[play.index('--save')+1],str(save))
                self.assertIn('--strict-seed',play)
                smoke=command(parent,project,'smoke','metal')
                self.assertEqual(smoke[smoke.index('--seed')+1],'42')
                self.assertNotIn('--save',smoke)
                self.assertIn('--smoke',smoke)
                self.assertEqual(save.read_bytes(),b'existing user save')
            with exclusive(project):
                with self.assertRaises(FileExistsError):
                    with exclusive(project):pass
            self.assertFalse((project.parent/'.survival-active').exists())
            with self.assertRaises(RuntimeError):
                with exclusive(project):raise RuntimeError('fixture')
            self.assertFalse((project.parent/'.survival-active').exists())
            with patch('kairo_survival_workbench.run',side_effect=ValueError('bad world')):
                with self.assertRaises(ValueError):
                    create(parent,'Invalid World','surface',42,True,parent)
            self.assertFalse((parent/'Invalid World').exists())

if __name__=='__main__':unittest.main()
