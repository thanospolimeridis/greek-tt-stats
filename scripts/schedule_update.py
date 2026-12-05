#!/usr/bin/env python3
"""Run the site update every week by itself, as macOS background jobs. No one starts it or watches it.

    python3 scripts/schedule_update.py show       the jobs as they would be installed; changes nothing
    python3 scripts/schedule_update.py install    install them: the update on Mondays at 07:30 (--weekday, --hour, --minute)
    python3 scripts/schedule_update.py status     whether they are installed, and the last runs
    python3 scripts/schedule_update.py run        start the update now, as the system would
    python3 scripts/schedule_update.py pause      the scheduled update does nothing until resumed
    python3 scripts/schedule_update.py resume
    python3 scripts/schedule_update.py remove     uninstall them

Two launchd agents of the logged-in user are installed.

The update starts every day at the chosen time and runs

    python3 scripts/update_site.py --publish --notify --weekly N

in the checkout of `develop`, with this Python. --weekly makes it do its work once a
week, on the chosen weekday or on the first day after it that it can: a run that
could not finish (the Mac was off, the network or the source did not answer) is
tried again the next day. If the Mac is asleep at that time, the job runs when it
wakes. Each run shows a desktop notification, adds one line to
capture/update-runs.log and writes everything it prints to capture/update-site.log;
when a person is needed, a dialog stays on the screen until it is dismissed.

The watchdog starts every day at noon and uses nothing of the project: no Python,
no file inside it. It shows a dialog when no update has finished for nine days,
which is what happens if the update job cannot even start (this Python or the
project folder was moved or removed).

The first run started by the system makes macOS ask once whether Python may read the
folder the project is in. Use `run` after `install`, while you are at the Mac, to
answer it; an unanswered question would make the unattended run fail.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import backup_capture  # noqa: E402
import refresh  # noqa: E402
import update_site  # noqa: E402
from import_csv import ROOT  # noqa: E402

LABEL = 'io.github.greek-tt-stats.weekly-update'
WATCHDOG = 'io.github.greek-tt-stats.update-watchdog'
DAYS = ('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')
BRANCH = 'develop'
STALE_DAYS = 9


def agent_file(label=LABEL):
    return Path.home()/'Library'/'LaunchAgents'/f'{label}.plist'


def develop_checkout(listing):
    """The folder where `develop` is checked out, from `git worktree list --porcelain`; None if nowhere."""
    folder = None
    for line in listing.splitlines():
        if line.startswith('worktree '):
            folder = Path(line[len('worktree '):])
        elif line == f'branch refs/heads/{BRANCH}':
            return folder
    return None


def job(checkout, python, capture, weekday=1, hour=7, minute=30):
    """The update job: what runs, where, when and where its output goes."""
    tools = [str(Path(python).parent), '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin']
    return {
        'Label': LABEL,
        # launchd counts Sunday as 0 or 7; --weekly counts Monday as 1 and Sunday as 7.
        # Python itself, which macOS has let into the project folder; the run keeps the Mac awake on its own.
        'ProgramArguments': [str(python), str(Path(checkout)/'scripts'/'update_site.py'), '--publish', '--notify',
                             '--weekly', str(weekday or 7)],
        'WorkingDirectory': str(checkout),
        # git, gh and node are found through PATH; launchd starts jobs with a minimal one.
        'EnvironmentVariables': {'PATH': os.pathsep.join(dict.fromkeys(tools)), 'PYTHONUTF8': '1', 'PYTHONUNBUFFERED': '1'},
        # Every day: the script itself does nothing once the week's run has finished.
        'StartCalendarInterval': {'Hour': hour, 'Minute': minute},
        'StandardOutPath': str(Path(capture)/'update-site.log'),
        'StandardErrorPath': str(Path(capture)/'update-site.log'),
        'ProcessType': 'Background',
        # The dialog shown when a person is needed must outlive the run that opened it.
        'AbandonProcessGroup': True,
    }


def watchdog(state, days=STALE_DAYS):
    """A second job with no part in the project: a dialog when no update has finished for too long."""
    stamp = str(Path(state)/'last-ok')
    message = (f'No update of the Greek TT Archive has finished for more than {days} days. '
               'Run "python3 scripts/schedule_update.py status" in the project to see why.')
    check = (f'if [ ! -f "$1" ] || [ -n "$(/usr/bin/find "$1" -mtime +{days})" ]; then '
             '/usr/bin/osascript -e "display alert \\"Greek TT Archive: no update\\" message \\"$2\\" as warning giving up after 3600"; fi')
    return {
        'Label': WATCHDOG,
        'ProgramArguments': ['/bin/sh', '-c', check, 'watchdog', stamp, message],
        'StartCalendarInterval': {'Hour': 12, 'Minute': 0},
        'ProcessType': 'Background',
    }


def make_ready(checkout, python):
    """Bring the develop checkout up to date and confirm its update script accepts what the job passes.

    The job names its options once, at install time. A checkout that is behind would
    run an older script that rejects them, and an unattended run would fail unseen.
    Returns a reason when the checkout is not ready, else None.
    """
    for command in (['git', 'fetch', '--quiet', 'origin', BRANCH], ['git', 'merge', '--quiet', '--ff-only', f'origin/{BRANCH}']):
        done = subprocess.run(command, cwd=checkout, text=True, capture_output=True)
        if done.returncode:
            return f"{' '.join(command)} failed in {checkout}: {done.stderr.strip()}"
    usage = subprocess.run([str(python), str(Path(checkout)/'scripts'/'update_site.py'), '--help'], cwd=checkout, text=True, capture_output=True)
    if usage.returncode or not all(option in usage.stdout for option in ('--publish', '--notify', '--weekly')):
        return f'the update script in {checkout} does not accept --publish --notify --weekly; {BRANCH} needs the current scripts first'
    return None


def launchctl(*args):
    return subprocess.run(['launchctl', *args], text=True, capture_output=True)


def domain():
    return f'gui/{os.getuid()}'


def load(label, definition):
    """Write a job file and have launchd load it, replacing an earlier copy. Returns launchd's complaint, or ''."""
    target = agent_file(label)
    target.parent.mkdir(parents=True, exist_ok=True)
    launchctl('bootout', f'{domain()}/{label}')
    target.write_bytes(plistlib.dumps(definition))
    loaded = launchctl('bootstrap', domain(), str(target))
    return loaded.stderr.strip() if loaded.returncode else ''


def seed_heartbeat(log, state, now=None):
    """Give the watchdog a starting point: the time of the last finished run in the run log, or now.

    Runs record their heartbeat themselves, but one installed for the first time has
    nothing to read yet and would warn at once. Returns the time written, or None if
    there already was one.
    """
    stamp = Path(state)/'last-ok'
    if stamp.exists():
        return None
    when = now or dt.datetime.now().astimezone()
    for entry in reversed(last_runs(Path(log), count=10**6)):
        try:
            if entry.get('status') in update_site.FINISHED:
                when = dt.datetime.fromisoformat(entry['at'])
                break
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(when.isoformat(timespec='seconds')+'\n')
    os.utime(stamp, (when.timestamp(), when.timestamp()))
    return when


def last_runs(path, count=5):
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding='utf-8').splitlines()[-count:]:
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['show', 'install', 'status', 'run', 'pause', 'resume', 'remove'])
    parser.add_argument('--weekday', type=int, default=1, choices=range(7), help='0 Sunday, 1 Monday, ... 6 Saturday (default 1)')
    parser.add_argument('--hour', type=int, default=7, choices=range(24))
    parser.add_argument('--minute', type=int, default=30, choices=range(60))
    args = parser.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('This installs macOS launchd jobs. On another system, schedule '
                         '"python3 scripts/update_site.py --publish --weekly 1" daily with its own scheduler.')
    if args.command in ('show', 'install'):
        listing = subprocess.run(['git', 'worktree', 'list', '--porcelain'], cwd=ROOT, text=True, capture_output=True).stdout
        checkout = develop_checkout(listing)
        if checkout is None:
            raise SystemExit(f'No checkout of {BRANCH} was found. Publishing runs from one: add it with '
                             f'"git worktree add <folder> {BRANCH}" and run this again.')
        definitions = {LABEL: job(checkout, sys.executable, refresh.CAPTURE, args.weekday, args.hour, args.minute),
                       WATCHDOG: watchdog(update_site.state_folder())}
        if args.command == 'show':
            for definition in definitions.values():
                sys.stdout.write(plistlib.dumps(definition).decode())
            return
        problem = make_ready(checkout, sys.executable)
        if problem:
            raise SystemExit(f'Not installed: {problem}')
        seed_heartbeat(refresh.CAPTURE/'update-runs.log', update_site.state_folder())
        for label, definition in definitions.items():
            complaint = load(label, definition)
            if complaint:
                raise SystemExit(f'The job file was written to {agent_file(label)}, but launchd did not load it: {complaint}')
        print(f'Installed: the update runs on {DAYS[args.weekday]}s at {args.hour:02d}:{args.minute:02d}, in {checkout}, '
              'and is tried again on the following days if it could not finish.')
        print(f'A watchdog shows a dialog if no update has finished for {STALE_DAYS} days.')
        print('Start it once now with "python3 scripts/schedule_update.py run" and answer the macOS question about folder access.')
    elif args.command in ('pause', 'resume'):
        paused = refresh.CAPTURE/update_site.PAUSE
        if args.command == 'pause':
            paused.parent.mkdir(parents=True, exist_ok=True)
            paused.write_text(f'Paused by hand on {dt.datetime.now().astimezone().isoformat(timespec="seconds")}\n')
            print(f'Paused: the scheduled update does nothing while {paused} exists. Resume with: python3 scripts/schedule_update.py resume')
        else:
            existed = paused.exists()
            paused.unlink(missing_ok=True)
            print('Resumed: the next scheduled start runs the update.' if existed else 'It was not paused.')
    elif args.command == 'remove':
        existed = False
        for label in (LABEL, WATCHDOG):
            launchctl('bootout', f'{domain()}/{label}')
            existed = agent_file(label).exists() or existed
            agent_file(label).unlink(missing_ok=True)
        print('Removed.' if existed else 'It was not installed.')
    elif args.command == 'run':
        started = launchctl('kickstart', f'{domain()}/{LABEL}')
        if started.returncode:
            raise SystemExit(f'Not started: {started.stderr.strip() or "the job is not installed"}')
        print(f'Started. Follow it in {refresh.CAPTURE/"update-site.log"}; a notification shows the outcome.')
        print("It does nothing if this week's update has already run.")
    else:
        target = agent_file()
        if not target.exists():
            print('The update job is not installed.')
        else:
            definition = plistlib.loads(target.read_bytes())
            when, arguments = definition['StartCalendarInterval'], definition['ProgramArguments']
            loaded = launchctl('print', f'{domain()}/{LABEL}').returncode == 0
            if '--weekly' in arguments:
                day = DAYS[int(arguments[arguments.index('--weekly')+1]) % 7]
                schedule = f"on {day}s at {when['Hour']:02d}:{when['Minute']:02d}, tried again on the following days if it could not finish"
            else:
                schedule = f"every {DAYS[when['Weekday']]} at {when['Hour']:02d}:{when['Minute']:02d}, with no second try (an older install; run install again)"
            print(f"Update job: installed, {schedule}, in {definition['WorkingDirectory']}"
                  + ('.' if loaded else ', but launchd has not loaded it; run "install" again.'))
        guard = agent_file(WATCHDOG).exists() and launchctl('print', f'{domain()}/{WATCHDOG}').returncode == 0
        print('Watchdog: '+('installed.' if guard else 'not installed; run "install" to add it.'))
        paused = refresh.CAPTURE/update_site.PAUSE
        if paused.exists():
            print(f'PAUSED: {paused.read_text(encoding="utf-8").strip() or "the pause file exists"}. Resume with: python3 scripts/schedule_update.py resume')
        runs = last_runs(refresh.CAPTURE/'update-runs.log')
        print('Last runs:' if runs else 'No run recorded yet.')
        for entry in runs:
            print(f"  {entry.get('at', '?')}  {update_site.describe(entry)}")
        print(backup_capture.status(update_site.state_folder()))


if __name__ == '__main__':
    main()
