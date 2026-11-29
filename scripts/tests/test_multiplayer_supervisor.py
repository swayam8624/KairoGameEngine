"""Run real native TCP peers through Studio's process supervisor."""
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from kairo_multiplayer_workbench import HEADLESS_SUCCESS, run

BUILD=Path(sys.argv.pop(1)).resolve(strict=True)


class MultiplayerSupervisorTests(unittest.TestCase):
    def run_tracked(self, cancel=None, notify=lambda _:None):
        children=[]
        actual=subprocess.Popen
        def launch(*args,**kwargs):
            child=actual(*args,**kwargs)
            children.append(child)
            return child
        # Inject stale credentials into the parent process; the workbench
        # must remove them and issue a fresh protected session.
        with patch.dict(os.environ,{'KAIRO_COOP_SEAT0':'invalid','KAIRO_COOP_SEAT1':'invalid',
                                    'KAIRO_COOP_TICKET':'invalid'}):
            with patch('kairo_multiplayer_workbench.subprocess.Popen',side_effect=launch):
                result=run(BUILD,smoke=True,cancel=cancel,notify=notify,headless=True)
        self.assertTrue(children)
        self.assertTrue(all(child.poll() is not None for child in children),'Native process escaped supervisor')
        return result,len(children)

    def test_actual_three_process_authority(self):
        result,count=self.run_tracked()
        self.assertEqual(result,HEADLESS_SUCCESS)
        self.assertEqual(count,3)

    def test_cancel_before_admission(self):
        cancel=threading.Event();cancel.set()
        result,count=self.run_tracked(cancel)
        self.assertEqual(result,'Local match cancelled.')
        self.assertEqual(count,1)

    def test_cancel_after_both_clients_launch(self):
        cancel=threading.Event()
        result,count=self.run_tracked(cancel,lambda _:cancel.set())
        self.assertEqual(result,'Local match cancelled.')
        self.assertEqual(count,3)

if __name__=='__main__':unittest.main()
