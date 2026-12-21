"""Generate the README chart from the same public GoatCounter path as the footer."""
import csv
from datetime import date, datetime, timedelta, timezone
from itertools import accumulate
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

START = date(2026, 12, 5)
DAY = timedelta(days=1)
COUNTER = 'https://thanospol.goatcounter.com/counter/%2F.json'


def count(start, end):
    """Only a counter-shaped 404 with zero hits represents an empty interval."""
    url = f'{COUNTER}?start={start}&end={end}'
    for attempt in range(3):
        time.sleep(0.35 if not attempt else 2 ** attempt)
        try:
            with urlopen(url, timeout=15) as response:
                data = json.load(response)
            break
        except HTTPError as exc:
            if exc.code == 404 and json.load(exc).get('count') == '0':
                return 0
            if (exc.code != 429 and exc.code < 500) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
    value = data['count']
    if not re.fullmatch(r"[0-9]+(?:[.,'’\s][0-9]{3})*", value):
        raise ValueError(f'Invalid visit count for {start} through {end}')
    return int(re.sub('[^0-9]', '', value))


def visits_before(boundary):
    # GoatCounter's hit_list.PathCount uses hour <= end. Both dates parse as
    # midnight UTC, so remove exactly the final 00:00 bucket from each prefix.
    return count(START, boundary) - count(boundary, boundary)


def history(path, today):
    """Keep completed days only. Refresh the tail and recover any missed days."""
    if today <= START:
        raise ValueError('No completed days since tracking began')
    values = []
    if path.exists():
        with path.open(encoding='utf-8', newline='') as stream:
            for row in csv.DictReader(stream):
                if row['date'] != str(START + len(values)*DAY) or not row['visits'].isascii() or not row['visits'].isdigit():
                    raise ValueError('Invalid daily traffic history')
                values.append(int(row['visits']))
    n = (today - START).days
    if len(values) > n:
        raise ValueError('Refusing to overwrite newer data')
    # A disabled counter or missing path must not silently erase the chart.
    latest = visits_before(today)
    if latest <= 0:
        raise ValueError('No archive visits found. Check the public counter.')
    keep = max(0, len(values) - 2)
    if keep and sum(values[:keep]) != visits_before(START + keep*DAY):
        raise ValueError('Earlier counts changed. Rebuild the history from the start.')
    values = values[:keep]
    total = sum(values)
    for i in range(keep, n):
        current = latest if i == n - 1 else visits_before(START + (i + 1)*DAY)
        if current < total:
            raise ValueError('Inconsistent totals from GoatCounter')
        values.append(current - total)
        total = current
    return values


def comparison(values):
    if len(values) < 60:
        return 'Available after 60 days'
    previous, recent = sum(values[-60:-30]), sum(values[-30:])
    if not previous:
        return 'No prior visits'
    return f'{(recent / previous - 1):+.1%}' if recent != previous else '0.0%'


def chart(values):
    """One bar per completed UTC day, including zeros. Keep full trend windows."""
    n = len(values)
    first = max(0, n - 90)
    days = n - first
    last = START + (n-1)*DAY
    ink, muted, teal, gold = '#102c38', '#49636d', '#09877d', '#ffbc69'
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="360" viewBox="0 0 960 360" role="img">',
             f'<title>Greek TT Archive · {sum(values):,} visits through {last} UTC</title>',
             '<desc>Daily page loads with a trailing seven-day average. The linked table contains exact counts.</desc>',
             '<rect width="960" height="360" rx="14" fill="#f5f8f8"/>',
             f'<path fill="{ink}" d="M0 94V14Q0 0 14 0H946Q960 0 960 14V94Z"/>']
    add = parts.append

    def label(x, y, value, size=15, color=muted, weight=400, anchor='start'):
        add(f'<text x="{x:.1f}" y="{y}" text-anchor="{anchor}" fill="{color}" '
            f'font-family="Arial, Helvetica, sans-serif" font-size="{size}" font-weight="{weight}">{value}</text>')

    recent_days = 7 if 7 <= n < 30 else min(n, 30)
    change = ('30 days vs previous 30', comparison(values))
    if n < 60:
        best = START + values.index(max(values))*DAY
        change = (f'Busiest day · {best:%d %b}', f'{max(values):,}')
    for x, title, value in [
        (26, 'Since 5 Dec 2026', f'{sum(values):,}'),
        (346, f'Last {recent_days} days' if n > 1 else 'Last day', f'{sum(values[-recent_days:]):,}'),
        (634, *change)
    ]:
        label(x, 30, title, 16, '#b8d5d9')
        label(x, 71, value, 30 if len(value) < 13 else 20, 'white', 700)
    for x in (318, 606):
        add(f'<path d="M{x} 18v58" stroke="#41616d"/>')
    totals = list(accumulate(values))
    if n > 1:
        points = ' '.join(f'{172+118*i/(n-1):.1f},{70-39*v/max(totals[-1],1):.1f}' for i,v in enumerate(totals))
        add(f'<polyline points="{points}" stroke="#8adfd2" fill="none" stroke-width="2.5"/>')
    add(f'<rect x="26" y="115" width="14" height="14" rx="3" fill="{teal}"/>')
    label(49, 128, 'Daily visits', 16, ink, 600)
    if n >= 7:
        add(f'<path d="M175 122h27" stroke="#af550c" stroke-width="4"/>')
        label(212, 128, '7-day average', 16, ink, 600)
    label(932, 128, f'Through {last:%d %b %Y} UTC', 16, anchor='end')
    means = {i: sum(values[i-6:i+1])/7 for i in range(max(first, 6), n)}
    peak = max(max(values[first:]), max(means.values(), default=0), 1)
    unit = 10 ** max(0, len(str(int(peak/4))) - 1)
    step = next(m*unit for m in (1, 2, 2.5, 3, 4, 5, 8, 10) if m*unit*4 >= peak and int(m*unit) == m*unit)
    pitch = 860/days
    width = min(40, pitch*0.73)

    def center(i):
        return 74 + (i-first+0.5)*pitch

    def y(v):
        return 310 - 154*v/(4*step)

    for i in range(5):
        row = y(i*step)
        label(62, row+5, f'{int(i*step):,}', 14, anchor='end')
        add(f'<path d="M74 {row}H934" stroke="#d3dfe1"/>')
    ticks = {first + round(i*(days-1)/8) for i in range(9)}
    for i in range(first, n):
        x, top = center(i), y(values[i])
        add(f'<rect x="{x-width/2:.2f}" y="{top:.2f}" width="{width:.2f}" height="{310-top:.2f}" '
            f'rx="2" fill="{teal}"><title>{START+i*DAY} · {values[i]:,} visits</title></rect>')
        if i in ticks:
            label(x, 337, (START+i*DAY).strftime('%d %b'), 14, anchor='middle')
    if means:
        points = ' '.join(f'{center(i):.2f},{y(v):.2f}' for i,v in means.items())
        for color, thickness in [('#fff', 6), ('#af550c', 3.5)]:
            add(f'<polyline points="{points}" stroke="{color}" fill="none" stroke-width="{thickness}" stroke-linejoin="round"/>')
        add(f'<circle cx="{center(n-1):.2f}" cy="{y(means[n-1]):.2f}" r="4" fill="{gold}" stroke="#934207" stroke-width="2"/>')
    return '\n'.join(parts + ['</svg>', ''])


def update(folder):
    path = folder / 'visits.csv'
    values = history(path, datetime.now(timezone.utc).date())
    svg = chart(values)
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['date', 'visits'])
        writer.writerows((START + i*DAY, v) for i, v in enumerate(values))
    (folder / 'visits.svg').write_text(svg, encoding='utf-8')


if __name__ == '__main__':
    update(Path(sys.argv[1]))
