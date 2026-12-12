"""Run the public-record JavaScript regression contract in the offline test suite."""
from pathlib import Path
import shutil
import subprocess
import unittest


class RecordViewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is needed for presentation tests")
    def test_record_navigation_and_safety(self):
        result = subprocess.run(
            ["node", str(Path(__file__).with_suffix(".js"))],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
