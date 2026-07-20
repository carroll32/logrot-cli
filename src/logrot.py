'''Rotate nginx access logs by size and keep gzipped archives.'''

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import sys
from pathlib import Path
from typing import Iterable, Sequence

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_KEEP = 7
CHUNK_SIZE = 64 * 1024


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog='logrot',
        description='Gzip nginx log files once they reach a size limit.',
    )
    parser.add_argument(
        '--dir',
        required=True,
        type=Path,
        help='directory containing nginx log files',
    )
    parser.add_argument(
        '--max-bytes',
        type=int,
        default=DEFAULT_MAX_BYTES,
        help='rotate files at or above this size',
    )
    parser.add_argument(
        '--keep',
        type=int,
        default=DEFAULT_KEEP,
        help='number of gzipped archives to retain per log',
    )
    parser.add_argument(
        '--pattern',
        default='*.log',
        help='glob used to find active log files',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='print planned archives without changing files',
    )
    return parser.parse_args(argv)


def archive_path(log_path: Path, index: int) -> Path:
    return log_path.with_name(f'{log_path.name}.{index}.gz')


def next_archive_index(log_path: Path) -> int:
    prefix = f'{log_path.name}.'
    highest = 0
    for candidate in log_path.parent.glob(f'{log_path.name}.*.gz'):
        suffix = candidate.name[len(prefix):-3]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return highest + 1


def archive_index(log_path: Path, archive: Path) -> int | None:
    prefix = f'{log_path.name}.'
    if not archive.name.startswith(prefix) or not archive.name.endswith('.gz'):
        return None
    suffix = archive.name[len(prefix):-3]
    return int(suffix) if suffix.isdigit() else None


def list_archives(log_path: Path) -> list[tuple[int, Path]]:
    archives: list[tuple[int, Path]] = []
    for candidate in log_path.parent.glob(f'{log_path.name}.*.gz'):
        index = archive_index(log_path, candidate)
        if index is not None:
            archives.append((index, candidate))
    return sorted(archives, key=lambda item: item[0])


def prune_archives(log_path: Path, keep: int) -> list[Path]:
    if keep < 0:
        raise ValueError('keep must be zero or greater')
    archives = list_archives(log_path)
    removable = archives if keep == 0 else archives[:-keep]
    removed: list[Path] = []
    for _, archive in removable:
        archive.unlink()
        removed.append(archive)
    return removed


def gzip_log(log_path: Path, destination: Path) -> None:
    partial = destination.with_name(f'{destination.name}.part')
    try:
        with log_path.open('rb') as source, gzip.open(partial, 'wb') as target:
            shutil.copyfileobj(source, target, length=CHUNK_SIZE)
        os.replace(partial, destination)
        log_path.unlink()
    except Exception:
        partial.unlink(missing_ok=True)
        raise


def rotate_file(
    log_path: Path,
    max_bytes: int,
    keep: int,
    dry_run: bool = False,
) -> Path | None:
    if not log_path.is_file() or log_path.name.endswith('.gz'):
        return None
    if log_path.stat().st_size < max_bytes:
        return None
    destination = archive_path(log_path, next_archive_index(log_path))
    if dry_run:
        return destination
    gzip_log(log_path, destination)
    prune_archives(log_path, keep)
    return destination


def iter_log_files(directory: Path, pattern: str) -> Iterable[Path]:
    for path in sorted(directory.glob(pattern)):
        if path.is_file() and not path.name.endswith('.gz'):
            yield path


def rotate_dir(
    directory: Path,
    max_bytes: int = DEFAULT_MAX_BYTES,
    keep: int = DEFAULT_KEEP,
    pattern: str = '*.log',
    dry_run: bool = False,
) -> list[tuple[Path, Path]]:
    if max_bytes <= 0:
        raise ValueError('max-bytes must be positive')
    if keep < 0:
        raise ValueError('keep must be zero or greater')
    if not directory.is_dir():
        raise NotADirectoryError(f'not a directory: {directory}')
    rotated: list[tuple[Path, Path]] = []
    for log_path in iter_log_files(directory, pattern):
        destination = rotate_file(log_path, max_bytes, keep, dry_run)
        if destination is not None:
            rotated.append((log_path, destination))
    return rotated


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        rotated = rotate_dir(
            args.dir,
            max_bytes=args.max_bytes,
            keep=args.keep,
            pattern=args.pattern,
            dry_run=args.dry_run,
        )
    except (NotADirectoryError, OSError, ValueError) as exc:
        print(f'logrot: {exc}', file=sys.stderr)
        return 2
    verb = 'would rotate' if args.dry_run else 'rotated'
    for source, destination in rotated:
        print(f'{verb} {source.name} -> {destination.name}')
    if not rotated:
        print('logrot: nothing to rotate')
    return 0
