import tempfile
import unittest
from pathlib import Path

from src.logrot import main, rotate_dir


class RotateDirValidationTest(unittest.TestCase):
    def test_rejects_non_positive_max_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                rotate_dir(Path(tmp), max_bytes=0, keep=3)

    def test_rejects_negative_keep(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                rotate_dir(Path(tmp), max_bytes=1, keep=-1)


class MainEdgeTest(unittest.TestCase):
    def test_dry_run_reports_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('payload')
            code = main(['--dir', tmp, '--max-bytes', '1', '--dry-run'])
            self.assertEqual(code, 0)
            self.assertTrue(log.exists())
            self.assertFalse((Path(tmp) / 'access.log.1.gz').exists())

    def test_keep_zero_removes_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('payload')
            code = main(['--dir', tmp, '--max-bytes', '1', '--keep', '0'])
            self.assertEqual(code, 0)
            self.assertFalse(log.exists())
            self.assertEqual(list(Path(tmp).glob('access.log.*.gz')), [])
