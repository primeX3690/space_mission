"""HAL contract: run the C++ simulated-HAL self-test (rate budgets, bounded noise, fault injection)."""
import os
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BIN = os.path.join(ROOT, "build", "hal_selftest" + (".exe" if os.name == "nt" else ""))


class TestHal(unittest.TestCase):
    @unittest.skipIf(not os.path.exists(BIN), "run `python tools/build_native.py` first")
    def test_hal_selftest(self):
        r = subprocess.run([BIN], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout); self.assertIn("HAL SELFTEST OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
