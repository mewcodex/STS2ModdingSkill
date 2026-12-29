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
                    ns = runpy.run_path(str(script))
                    self.assertEqual(ns["port"],port)
                    paths = []
                    def respond(path):
                        paths.append(path)
                        return dict(control=dict(ready=False), frame=dict(screen="GAME_OVER"))
                    with patch.dict(ns["get"].__globals__, request=respond):
                        ns["get"]()
                        ns["get_for_read"]("look card h2 p0 h2 c5 | detail d8 | power h9")
                        ns["get"].__globals__["reward_text"] = True
                        ns["get_for_read"]("card h0 c0&x=2 sr02 sp0 s1 ssr1 sp0&x=1")
                    self.assertEqual(paths, ["/observation", "/observation?card_text=h2,p0,c5,d8,power",
                                             "/observation?card_text=reward,h0,sr2,sp0"])
                    for ready, duration, count in [(False, 3, 1), (True, 0, 1), (True, 2, 3), (True, 99, 12)]:
                        calls = []
                        def observe(path):
                            calls.append(path)
                            return dict(control=dict(ready=True, counter_flashing=len(calls) <= duration),
                                        frame=dict(screen="REWARD" if duration == 2 else "COMBAT"))
                        with patch.dict(ns["get"].__globals__, request=observe, _remember_ready=lambda obs: None), \
                                patch("time.sleep"):
                            ns["get"](ready=ready)
                        self.assertEqual(len(calls), count)
                else:
                    with self.assertRaises(ValueError):
                        runpy.run_path(str(script))
