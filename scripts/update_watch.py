#!/usr/bin/env python3
"""Tell the owner by e-mail when the weekly update needs a person, even while the Mac is shut or away.

The scheduled update leaves its outcome in the repository variable WEEKLY_UPDATE_STATUS
(scripts/update_site.py, report_to_github): when its run ended, its status, and when a run last
finished its work. Run daily by .github/workflows/update-watch.yml, this script opens one issue,
which GitHub e-mails to the owner, when

- the last run stopped for a person to look (exit status 2, "Please look"), or failed or could
  not run in a way the next run does not try again by itself: whenever the Mac shows its dialog, or
- no run has finished its work for more than 9 days (the Mac's own watchdog waits as long), or
- GitHub has never heard from the update.

It closes that issue once a later run has finished. The issue says only what the variable holds;
why the run stopped is on the Mac: python3 scripts/schedule_update.py status.

    python3 scripts/update_watch.py            (in the workflow: GH_TOKEN, GH_REPO, STATUS, OWNER set)
    python3 scripts/update_watch.py --dry-run  say what it would do, change nothing
"""
import argparse
import datetime as dt
import json
import os
import subprocess

TITLE = 'The weekly update needs a look'
STALE_DAYS = 9
RUNBOOK = '.claude/skills/update-incident/SKILL.md'


def when(text):
    try:
        moment = dt.datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.timezone.utc)


def verdict(status, now):
    """What the variable says: (True, why) when a person is needed, (False, how it stands) when not."""
    try:
        state = json.loads(status) if status else None
    except ValueError:
        state = None
    if not isinstance(state, dict):
        return True, 'GitHub has never heard from the weekly update, or what it left cannot be read.'
    at, last_ok = when(state.get('at')), when(state.get('last_ok'))
    if state.get('status') == 'stopped':
        return True, f"The last scheduled run, which ended {state.get('at')}, stopped for a person to look."
    if state.get('status') == 'failed' or (state.get('status') == 'not_run' and not state.get('retry')):
        return True, f"The last scheduled run, which ended {state.get('at')}, failed or could not run ({state.get('status')!r})."
    if last_ok is None or now-last_ok > dt.timedelta(days=STALE_DAYS):
        since = f"since {state.get('last_ok')}" if last_ok else 'as far as GitHub knows'
        return True, (f'No run of the weekly update has finished its work {since}; '
                      f"the last one GitHub heard of ended {state.get('at')} as {state.get('status')!r}.")
    return False, f"The last run ended {state.get('at') if at else 'at an unknown time'} as {state.get('status')!r}."


def body(why, owner):
    return (f'@{owner} {why}\n\n'
            'Why it stopped is on the Mac that runs the update: `python3 scripts/schedule_update.py status` '
            f'and `capture/update-site.log`. The runbook is `{RUNBOOK}`.\n\n'
            'This issue closes by itself once a later run has finished.')


def gh(*args):
    return subprocess.run(['gh', *args], text=True, capture_output=True, check=True, timeout=120).stdout


def open_issues():
    listed = json.loads(gh('issue', 'list', '--state', 'open', '--search', f'in:title "{TITLE}"', '--json', 'number,title'))
    return [item['number'] for item in listed if item.get('title') == TITLE]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='Say what would be done; open or close nothing')
    args = parser.parse_args()
    needed, why = verdict(os.environ.get('STATUS', ''), dt.datetime.now(dt.timezone.utc))
    print(why)
    if args.dry_run:
        print('Would open an issue.' if needed else 'Would close any open issue.')
        return
    issues = open_issues()
    if needed and not issues:
        gh('issue', 'create', '--title', TITLE, '--body', body(why, os.environ.get('OWNER', '')))
        print('Opened an issue.')
    elif not needed:
        for number in issues:
            gh('issue', 'close', str(number), '--comment', f'Back to normal. {why}')
            print(f'Closed issue #{number}.')


if __name__ == '__main__':
    main()
