#!/usr/bin/env python3
"""Refuse a state of the archive that lost or changed what an earlier release published.

    python3 scripts/check_no_loss.py                     the working tree against the last release before HEAD
    python3 scripts/check_no_loss.py --base v1.7.1       against a named release (any Git ref)
    python3 scripts/check_no_loss.py --base v1.7.0 --head v1.7.1

This check is independent of the code that collects and promotes data: it compares
two states of the published inputs and nothing else, so a mistake anywhere upstream,
or a hand edit, cannot get past it. CI runs it on every push (scripts/check_all.sh),
and publishing waits for CI. The rules, relative to the base:

- Results (singles, doubles, team fixtures) are never removed or changed, except the
  records listed in data/accepted-source-changes.json.
- Athletes, clubs and competitions are never removed. An athlete or club keeps its
  name; a competition may take over changed listing fields.
- The collector's own ranking lists (imports/rankings.csv) never change.
- In the ranking history, every list stays. A list older than its category's newest
  never changes. The newest list of a category is the source's live view and may
  change, but it may not lose more than a tenth of its athletes.
- No league table (competition and group) disappears from the standings.

Exit status 0 when nothing was lost, 1 when something was (each problem is printed),
2 when the comparison could not be made.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ('matches', 'doubles', 'fixtures')
KEPT = {'players': ('name',), 'clubs': ('name',), 'events': ()}
ACCEPTED = 'data/accepted-source-changes.json'
HISTORY = 'imports/ranking-history'
STANDINGS = 'imports/standings/standings.csv'
SHRINK = 0.1  # the share of its athletes the newest ranking list of a category may lose


class Unavailable(Exception):
    """The comparison cannot be made: a ref or a file it needs is missing."""


def git(*args, root=None):
    try:
        done = subprocess.run(['git', *args], cwd=root or ROOT, capture_output=True)
    except OSError as exc:
        raise Unavailable(f"git {' '.join(args)} could not run: {exc}") from None
    if done.returncode:
        raise Unavailable(f"git {' '.join(args)} failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


class State:
    """The published inputs at one Git ref, or in the working tree when ref is None."""

    def __init__(self, ref=None, root=None):
        self.ref, self.root = ref, Path(root or ROOT)

    def text(self, path):
        if self.ref is None:
            target = self.root/path
            return target.read_text(encoding='utf-8') if target.exists() else None
        try:
            return git('show', f'{self.ref}:{path}', root=self.root).decode('utf-8')
        except Unavailable:
            return None

    def files(self, folder):
        if self.ref is None:
            return sorted(p.relative_to(self.root).as_posix() for p in (self.root/folder).glob('*') if p.is_file())
        listing = git('ls-tree', '--name-only', f'{self.ref}:{folder}', root=self.root).decode('utf-8') if self.text(folder+'/provenance.json') else ''
        return sorted(f'{folder}/{name}' for name in listing.splitlines() if name)

    def rows(self, path):
        """Rows by id, without empty cells: a column that is empty throughout may be left out of a file."""
        text = self.text(path)
        if text is None:
            return {}
        return {row['id']: {k: v for k, v in row.items() if v not in ('', None)} for row in csv.DictReader(io.StringIO(text))}

    def accepted(self):
        text = self.text(ACCEPTED)
        if not text:
            return set()
        return {record['id'] for record in json.loads(text).get('records', []) if isinstance(record, dict) and record.get('id')}

    def ranking_lists(self):
        """The ranking history as {(category, date): {row id: row}}."""
        lists = {}
        for path in self.files(HISTORY):
            if Path(path).name.startswith('rankings-') and path.endswith('.csv'):
                for ident, row in self.rows(path).items():
                    lists.setdefault((row['category'], row['date']), {})[ident] = row
        return lists


def compare(base, head):
    """Every way head lost or changed what base published, in sentences."""
    problems, accepted = [], head.accepted()
    if base.text('imports/provenance.json') is None:
        raise Unavailable(f'{base.ref or "the working tree"} holds no published archive')
    for kind in RESULTS:
        before, after = base.rows(f'imports/{kind}.csv'), head.rows(f'imports/{kind}.csv')
        for ident, row in before.items():
            if ident in accepted:
                continue
            if ident not in after:
                problems.append(f'{kind}: {ident} was removed')
            elif after[ident] != row:
                changed = sorted(field for field in set(row) | set(after[ident]) if row.get(field) != after[ident].get(field))
                problems.append(f"{kind}: {ident} changed ({', '.join(changed)})")
    for kind, fixed in KEPT.items():
        before, after = base.rows(f'imports/{kind}.csv'), head.rows(f'imports/{kind}.csv')
        for ident, row in before.items():
            if ident not in after:
                problems.append(f'{kind}: {ident} was removed')
                continue
            for field in fixed:
                if row.get(field) != after[ident].get(field):
                    problems.append(f'{kind}: {ident} changed its {field}')
    before, after = base.rows('imports/rankings.csv'), head.rows('imports/rankings.csv')
    for ident, row in before.items():
        if after.get(ident) != row:
            problems.append(f"rankings: {ident} {'was removed' if ident not in after else 'changed'}")
    problems += compare_history(base.ranking_lists(), head.ranking_lists())
    tables = lambda state: {(r['event_id'], r['group_id']) for r in state.rows(STANDINGS).values()}  # noqa: E731
    for event, group in sorted(tables(base)-tables(head)):
        problems.append(f'standings: the table of {event}, group {group}, was removed')
    return problems


def compare_history(before, after):
    problems, newest = [], {}
    for category, date in before:
        newest[category] = max(newest.get(category, date), date)
    for (category, date), rows in sorted(before.items()):
        now = after.get((category, date))
        if now is None:
            problems.append(f'ranking history: the {category} list of {date} was removed')
        elif date == newest[category]:
            lost = len(set(rows)-set(now))
            if lost > SHRINK*len(rows):
                problems.append(f'ranking history: the {category} list of {date} lost {lost} of its {len(rows)} athletes')
        else:
            # A list is cited again to its dated request once a newer one appears; its rows stay as they are.
            strip = lambda table: {i: {k: v for k, v in r.items() if k != 'source_id'} for i, r in table.items()}  # noqa: E731
            if strip(rows) != strip(now):
                changed = len(set(rows) ^ set(now)) + sum(strip(rows)[i] != strip(now)[i] for i in set(rows) & set(now))
                problems.append(f'ranking history: the {category} list of {date}, which a newer list has replaced, changed ({changed} row(s))')
    return problems


def last_release(ref='HEAD', root=None, own=False):
    """The newest release tag that is an ancestor of ref.

    A release tag on ref itself counts only with own: a commit is never compared with
    itself, but changes not yet committed on top of a release are compared with it.
    """
    mine = set() if own else set(git('tag', '--points-at', ref, root=root).decode().split())
    tags = git('tag', '--merged', ref, '--list', 'v[0-9]*', '--sort=-v:refname', root=root).decode().split()
    for tag in tags:
        if tag not in mine:
            return tag
    if tags:
        return tags[0]  # the first release: there is nothing older to compare it with
    raise Unavailable(f'no release before {ref} was found; fetch the tags (git fetch --tags), or name the base with --base')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', help='The release to compare with (default: the last release before HEAD)')
    parser.add_argument('--head', help='The state to check (default: the working tree)')
    args = parser.parse_args()
    try:
        # Uncommitted changes to the published inputs are compared with HEAD's own release too.
        dirty = args.head is None and bool(git('status', '--porcelain', '--', 'imports', ACCEPTED).strip())
        base_ref = args.base or last_release(own=dirty)
        problems = compare(State(base_ref), State(args.head))
    except (Unavailable, ValueError, KeyError) as exc:
        print(f'No-loss check not made: {exc}', file=sys.stderr)
        raise SystemExit(2)
    if problems:
        print(f'{len(problems)} published record(s) or list(s) lost or changed since {base_ref}:', file=sys.stderr)
        for problem in problems[:50]:
            print('  '+problem, file=sys.stderr)
        if len(problems) > 50:
            print(f'  ... and {len(problems)-50} more', file=sys.stderr)
        raise SystemExit(1)
    print(f'Nothing published since {base_ref} was lost or changed.')


if __name__ == '__main__':
    main()
