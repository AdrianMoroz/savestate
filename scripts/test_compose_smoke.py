import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("smoke", Path(__file__).with_name("compose-smoke.py"))
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)

class StartupTests(unittest.TestCase):
    def test_handles_reset_then_readiness(self):
        results = iter([ConnectionResetError(), ConnectionRefusedError(), (200, {}, b'{"mode":"postgresql"}')])
        def probe(_):
            result = next(results)
            if isinstance(result, Exception):
                raise result
            return result
        smoke.ready(probe, lambda _: None, 3)

    def test_fails_if_never_ready(self):
        def probe(_):
            raise ConnectionResetError()
        with self.assertRaises(RuntimeError):
            smoke.ready(probe, lambda _: None, 2)

    def test_rejects_demo_readiness(self):
        with self.assertRaises(RuntimeError):
            smoke.ready(lambda _: (200, {}, b'{"mode":"demo"}'), lambda _: None, 2)
