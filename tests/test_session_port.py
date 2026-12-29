"""Exercise startup against temporary local metadata without a running game."""
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


class SessionPortTest(unittest.TestCase):
    def test_default_custom_and_mismatched(self):
        source = Path(__file__).resolve().parents[1]/"client"/"play.py"
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            here = Path(folder)
            script = here/"play.py"
            script.write_bytes(source.read_bytes())
            (here/"pid.txt").write_text("50")
            data = here/"Sts2ModelPlayer"
            data.mkdir()
            config = data/"connection-50.json"
            for port,expected,pid,success in [(18276,None,50,True),(18277,18277,50,True),
                    (18276,18277,50,False),(18277,18277,51,False),(100,100,50,False)]:
                config.write_text(json.dumps(dict(url=f"http://127.0.0.1:{port}",pid=pid)))
                (here/"session.json").write_text(json.dumps({} if expected is None else dict(bridge_port=expected)))
                if success:
                    self.assertEqual(runpy.run_path(str(script))["port"],port)
                else:
                    with self.assertRaises(ValueError):
                        runpy.run_path(str(script))
