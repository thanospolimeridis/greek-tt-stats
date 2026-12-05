#!/usr/bin/env python3
"""Put an earlier release back on the public site, in one command.

    python3 scripts/rollback.py               which release is public, and the releases it can go back to
    python3 scripts/rollback.py --to 1.7.0    put release 1.7.0 back on the site and pause the weekly update

Only a tagged release can be put back, and only one older than the release the site
shows now. The site is redeployed from that release's own commit, exactly as it was
published, and the run confirms that the public site reports it. The weekly update
is then paused (capture/pause-update), so it does not publish again before the
cause is found. Nothing on develop changes: the newer work waits there.

To go forward again: fix what was wrong on develop, release it (scripts/release.py,
then the push it prints), and resume the update: python3 scripts/schedule_update.py resume
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import update_site  # noqa: E402
from build import VERSION_FORMAT  # noqa: E402

ROOT = SCRIPTS.parent


def number(version):
    return tuple(int(part) for part in version.split('.'))


def releases():
    """The release versions that exist on GitHub, newest first."""
    listing = subprocess.run(['git', 'ls-remote', '--tags', 'origin', 'refs/tags/v*'], cwd=ROOT, text=True, capture_output=True)
    if listing.returncode:
        raise SystemExit(f'GitHub could not be asked for the releases: {listing.stderr.strip()}')
    found = {match[1] for match in re.finditer(r'refs/tags/v(\d+\.\d+\.\d+)$', listing.stdout, re.M)}
    return sorted(found, key=number, reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--to', metavar='VERSION', help='The release to put back, e.g. 1.7.0')
    args = parser.parse_args()
    marker = update_site.live_marker()
    public = marker.get('version') if marker else None
    known = releases()
    if not args.to:
        print(f"The public site shows release {public or 'that could not be read'}.")
        older = [v for v in known if public is None or number(v) < number(public)]
        print('Releases it can go back to, newest first: '+(', '.join(older[:8]) if older else 'none'))
        print('Put one back with: python3 scripts/rollback.py --to VERSION')
        return
    version = args.to.removeprefix('v')
    if not VERSION_FORMAT.fullmatch(version) or version not in known:
        raise SystemExit(f'There is no release {args.to} on GitHub.')
    if public and number(version) >= number(public):
        raise SystemExit(f'Release {version} is not older than the release the site shows ({public}).')
    subprocess.run(['git', 'fetch', '--quiet', '--tags', 'origin'], cwd=ROOT, capture_output=True)
    try:
        shown = update_site.put_back(version)
    except update_site.Stop as stop:
        raise SystemExit(str(stop))
    update_site.pause_updates(f'Release {version} was put back by hand, replacing {public or "the release before"}')
    print(f'The public site shows release {shown} again. The weekly update is paused.')
    print('When the cause is fixed and released, resume it with: python3 scripts/schedule_update.py resume')


if __name__ == '__main__':
    main()
