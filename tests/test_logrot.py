import gzip
import tempfile
import unittest
from pathlib import Path

from src.logrot import (
    archive_path,
    list_archives,
    main,
    next_archive_index,
    parse_args,
    prune_archives,
    rotate_dir,
    rotate_file,
)


class ParseArgsTest(unittest.TestCase):
    def test_defaults(self):
        args = parse_args(['--dir', '/var/log/nginx'])
        self.assertEqual(args.max_bytes, 10 * 1024 * 1024)
        self.assertEqual(args.keep, 7)
        self.assertEqual(args.pattern, '*.log')
        self.assertFalse(args.dry_run)

    def test_custom_values(self):
        args = parse_args(
            [
                '--dir',
                '/tmp/logs',
                '--max-bytes',
                '64',
                '--keep',
                '2',
                '--pattern',
                'access*',
                '--dry-run',
            ]
        )
        self.assertEqual(args.max_bytes, 64)
        self.assertEqual(args.keep, 2)
        self.assertEqual(args.pattern, 'access*')
        self.assertTrue(args.dry_run)


class ArchiveNamingTest(unittest.TestCase):
    def test_archive_path(self):
        log = Path('/var/log/nginx/access.log')
        self.assertEqual(
            archive_path(log, 3),
            Path('/var/log/nginx/access.log.3.gz'),
        )

    def test_next_index_starts_at_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('line')
            self.assertEqual(next_archive_index(log), 1)

    def test_next_index_uses_highest_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('line')
            (Path(tmp) / 'access.log.2.gz').write_bytes(b'old')
            (Path(tmp) / 'access.log.7.gz').write_bytes(b'old')
            self.assertEqual(next_archive_index(log), 8)


class RotateFileTest(unittest.TestCase):
    def test_below_limit_keeps_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('small')
            self.assertIsNone(rotate_file(log, max_bytes=1024, keep=3))
            self.assertTrue(log.exists())

    def test_rotates_and_gzips_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('one two')
            destination = rotate_file(log, max_bytes=1, keep=3)
            self.assertIsNotNone(destination)
            self.assertFalse(log.exists())
            self.assertTrue(destination.exists())
            with gzip.open(destination, 'rt') as handle:
                self.assertEqual(handle.read(), 'one two')

    def test_dry_run_leaves_files_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('one')
            destination = rotate_file(log, max_bytes=1, keep=3, dry_run=True)
            self.assertEqual(destination.name, 'access.log.1.gz')
            self.assertTrue(log.exists())
            self.assertFalse(destination.exists())


class PruneArchivesTest(unittest.TestCase):
    def test_keeps_newest_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('active')
            for index in range(1, 5):
                (Path(tmp) / f'access.log.{index}.gz').write_bytes(b'old')
            removed = prune_archives(log, keep=2)
            self.assertEqual(
                [path.name for path in removed],
                ['access.log.1.gz', 'access.log.2.gz'],
            )
            remaining = [path.name for _, path in list_archives(log)]
            self.assertEqual(remaining, ['access.log.3.gz', 'access.log.4.gz'])

    def test_keep_zero_removes_all_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'access.log'
            log.write_text('active')
            (Path(tmp) / 'access.log.1.gz').write_bytes(b'old')
            removed = prune_archives(log, keep=0)
            self.assertEqual([path.name for path in removed], ['access.log.1.gz'])
            self.assertEqual(list_archives(log), [])


class RotateDirTest(unittest.TestCase):
    def test_rotates_matching_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'access.log').write_text('access')
            (root / 'error.log').write_text('error')
            (root / 'notes.txt').write_text('keep')
            rotated = rotate_dir(root, max_bytes=1, keep=3, pattern='*.log')
            names = sorted(destination.name for _, destination in rotated)
            self.assertEqual(
                names,
                ['access.log.1.gz', 'error.log.1.gz'],
            )
            self.assertTrue((root / 'notes.txt').exists())

    def test_respects_pattern(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'access.log').write_text('access')
            (root / 'debug.log').write_text('debug')
            rotated = rotate_dir(root, max_bytes=1, keep=3, pattern='access*.log')
            self.assertEqual([source.name for source, _ in rotated], ['access.log'])

    def test_rejects_missing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing'
            with self.assertRaises(NotADirectoryError):
                rotate_dir(missing, max_bytes=1, keep=3)

    def test_rejects_bad_keep(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                rotate_dir(Path(tmp), max_bytes=1, keep=-1)


class MainTest(unittest.TestCase):
    def test_nothing_to_rotate(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = main(['--dir', tmp, '--max-bytes', '1024'])
            self.assertEqual(code, 0)

    def test_missing_directory_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / 'missing')
            code = main(['--dir', missing])
            self.assertEqual(code, 2)
