#!/usr/bin/env python3
"""Keep a copy of the source pages away from this Mac, as compressed archives in a folder of your choice.

    python3 scripts/backup_capture.py --to FOLDER   back up to FOLDER (one Dropbox or iCloud syncs) from the next weekly run
    python3 scripts/backup_capture.py               back up now, to the folder remembered
    python3 scripts/backup_capture.py --status      where backups go, and the newest one
    python3 scripts/backup_capture.py --off         stop backing up; the archives already made stay

capture/ is Git-ignored and exists only on this Mac. Most of it is work output the scripts
can make again. The pages the source served cannot be fetched again as they were: the
published provenance cites them, every offline audit and replay reads them, and a fix to
how pages are read re-reads them all. Two kinds of archive keep them:

- pages-first-collection-<signature>.tar.gz: capture/ttscore, the pages of the first
  collection. Written once, and again (beside the older one) only if those pages change.
- weekly-<date>-<time>.tar.gz: capture/refresh (each weekly cycle's pages, plan and
  audit), capture/rankings (the ranking-history pages) and the files at the top of
  capture/ (the run logs and state). The newest 8 are kept.

The weekly update (scripts/update_site.py) backs up after each run that did work, and on
a later daily start while the last backup is older than what it covers, so a backup that
failed is tried again the next day. A backup never fails the update; a failure is reported.
Each archive is written under a temporary name and read back in full before it takes its
name, so a backup cut short never replaces a good one.

To restore, unpack the first-collection archive and then the newest weekly one:
    tar -xzf ARCHIVE -C capture
"""
import argparse
import datetime as dt
import gzip
import hashlib
import os
from pathlib import Path
import stat
import sys
import tarfile
import tempfile

FIRST = 'ttscore'                 # the pages of the first collection; they do not change
WEEKLY = ('refresh', 'rankings')  # the weekly cycles' pages and the ranking-history pages
KEEP = 8                          # weekly archives kept
SETTING = 'backup-to'             # in the state folder (outside the project): the backup folder's path


class BackupError(Exception):
    """A backup could not be made; the message says why."""


def destination(state):
    """The backup folder remembered in the state folder, or None when backups are not set up."""
    setting = Path(state)/SETTING
    text = setting.read_text(encoding='utf-8').strip() if setting.exists() else ''
    return Path(text) if text else None


def remember(state, folder, capture):
    folder = Path(folder).expanduser().resolve()
    reachable(folder)
    capture = Path(capture).resolve()
    if folder == capture or capture in folder.parents:
        raise BackupError('The backup folder must be outside capture/')
    Path(state).mkdir(parents=True, exist_ok=True)
    (Path(state)/SETTING).write_text(f'{folder}\n', encoding='utf-8')
    return folder


def reachable(folder):
    try:
        about = folder.stat()
    except PermissionError:
        raise BackupError(f'macOS did not let this process reach {folder}; allow it in System Settings, Privacy & Security') from None
    except FileNotFoundError:
        raise BackupError(f'The backup folder {folder} is not there (is Dropbox running?)') from None
    if not stat.S_ISDIR(about.st_mode):
        raise BackupError(f'{folder} is not a folder')


def files(root, names):
    """Every regular file under the named files and folders of root, as sorted paths relative to root."""
    found = []
    for name in names:
        path = root/name
        if path.is_file():
            found.append(name)
        elif path.is_dir():
            inside = []
            for folder, subfolders, contents in os.walk(path):
                subfolders[:] = [sub for sub in subfolders if sub != '__pycache__']
                inside += [Path(folder, entry).relative_to(root).as_posix() for entry in contents
                           if os.path.isfile(os.path.join(folder, entry)) and not entry.endswith('.partial')]
            found += sorted(inside)
    return found


def top_files(capture):
    return sorted(p.name for p in Path(capture).iterdir() if p.is_file() and not p.name.endswith('.partial'))


def signature(root, names):
    """Twelve hex digits that change when any of the files is added, removed or rewritten."""
    digest = hashlib.sha256()
    for name in names:
        about = (root/name).stat()
        digest.update(f'{name}\0{about.st_size}\0{about.st_mtime_ns}\n'.encode())
    return digest.hexdigest()[:12]


def first_archive(capture, folder, names):
    """Only a completed archive for this exact collection covers the current source pages."""
    return folder/f'pages-first-collection-{signature(capture, names)}.tar.gz'


def write(target, root, names):
    """Archive the files; read the archive back in full before it takes its name. Returns its size in bytes."""
    # Leave any previous interrupted copy intact, including one still syncing to Dropbox.
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name+'.', suffix='.partial', delete=False) as tmp:
        partial = Path(tmp.name)
    try:
        with tarfile.open(partial, 'w:gz', compresslevel=6) as archive:
            for name in names:
                archive.add(root/name, arcname=name, recursive=False)
        with gzip.open(partial, 'rb') as stream:  # every byte, so a damaged archive fails its checksum here
            while stream.read(1 << 20):
                pass
        with tarfile.open(partial, 'r:gz') as archive:
            if [member.name for member in archive] != names:
                raise BackupError(f'{target.name} did not read back as it was written')
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return target.stat().st_size


def size_text(size):
    return f'{size/1e6:.1f} MB'


def back_up(capture, folder, keep=KEEP, now=None):
    """Write the archives that are missing or out of date into folder. Returns what was done, in a sentence."""
    capture, folder = Path(capture), Path(folder)
    reachable(folder)
    done = []
    first = files(capture, [FIRST])
    if first:
        target = first_archive(capture, folder, first)
        if target.is_file():
            done.append(f'the first collection ({len(first):,} pages) is there already')
        else:
            done.append(f'{target.name} ({len(first):,} pages, {size_text(write(target, capture, first))})')
    weekly = files(capture, [*WEEKLY, *top_files(capture)])
    target = folder/f"weekly-{(now or dt.datetime.now()).strftime('%Y-%m-%d-%H%M%S')}.tar.gz"
    done.append(f'{target.name} ({len(weekly):,} files, {size_text(write(target, capture, weekly))})')
    for older in sorted(folder.glob('weekly-*.tar.gz'))[:-keep]:
        older.unlink()
    return f"Backed up the source pages to {folder}: {'; '.join(done)}."


def due(capture, folder):
    """Whether a backup is missing, or older than a page, log or plan it covers (not the update's own output log)."""
    capture, folder = Path(capture), Path(folder)
    weekly = sorted(folder.glob('weekly-*.tar.gz'))
    if not weekly:
        return True
    first = files(capture, [FIRST])
    if first and not first_archive(capture, folder, first).is_file():
        return True
    made = weekly[-1].stat().st_mtime
    watched = files(capture, [*WEEKLY, 'update-runs.log'])
    return any((capture/name).stat().st_mtime > made for name in watched)


def when_due(capture, state):
    """Back up when backups are set up and one is due. Returns what was done, or None when nothing was."""
    folder = destination(state)
    if folder is None:
        return None
    reachable(folder)
    return back_up(capture, folder) if due(capture, folder) else None


def status(state):
    folder = destination(state)
    if folder is None:
        return 'Backup: not set up; start it with: python3 scripts/backup_capture.py --to FOLDER'
    try:
        reachable(folder)
    except BackupError as exc:
        return f'Backup: {exc}'
    weekly = sorted(folder.glob('weekly-*.tar.gz'))
    if not weekly:
        return f'Backup: to {folder}; none made yet.'
    made = dt.datetime.fromtimestamp(weekly[-1].stat().st_mtime).astimezone().isoformat(timespec='minutes')
    return f'Backup: to {folder}; the newest is {weekly[-1].name}, made {made}.'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--to', metavar='FOLDER', help='Back up to this folder from now on; the weekly job makes the first backup')
    choice.add_argument('--status', action='store_true', help='Where backups go, and the newest one')
    choice.add_argument('--off', action='store_true', help='Stop backing up; the archives already made stay')
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh
    import update_site
    capture, state = refresh.CAPTURE, update_site.state_folder()
    try:
        if args.status:
            print(status(state))
        elif args.off:
            (state/SETTING).unlink(missing_ok=True)
            print('Backups are off; the archives already made stay where they are.')
        elif args.to:
            folder = remember(state, args.to, capture)
            print(f'Backups go to {folder} from now on. The next start of the weekly job makes the first one '
                  '(python3 scripts/schedule_update.py run starts it now); or make it here: python3 scripts/backup_capture.py')
        else:
            folder = destination(state)
            if folder is None:
                raise BackupError('No backup folder is set; choose one with: python3 scripts/backup_capture.py --to FOLDER')
            print(back_up(capture, folder))
    except (BackupError, OSError, tarfile.TarError) as exc:
        raise SystemExit(f'Backup not made: {exc}')


if __name__ == '__main__':
    main()
