"""Where things are, and the settings a user can change. Standard library only."""
import csv
import datetime
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
DEFAULTS = {
    'week_start_day': 'monday',
    'week_start_hour': 0,
    'timezone': None,           # None = the computer's own local time; or a name such as "Europe/Paris"
    'records': None,            # None = found automatically
    'skip_folders': [],         # chats started in these folders are not counted as your prompts (test drivers, scratch work)
    'min_prompts': 50,          # a week with fewer prompts gets totals only
    'min_days': 3,              # a week with fewer days is not used as a yardstick
    'stretch': 1.4,             # every range is widened by this; "weekgauge check" measures the right value for you
    'mix': None,                # None = learned once from your own prompts, then frozen
    'weights': {'input': 1, 'cache_write': 1.25, 'cache_write_1h': 2, 'cache_read': 0.1, 'output': 5},
    'sources': {},              # optional: "changes" and "message_labels", see examples/
    'redos': None,              # optional: {"sqlite": path, "query": "SELECT time, corrections, messages ..."} for the weekly scorecard
}


class Trouble(Exception):
    """A problem the user can fix; shown as one line, without a traceback."""


def data_folder(given=None):
    return Path(given or os.environ.get('WEEKGAUGE_DATA') or Path.home() / '.weekgauge').expanduser()


def load(folder):
    path, conf = folder / 'config.json', dict(DEFAULTS)
    if path.exists():
        try:
            given = json.loads(path.read_text(encoding='utf-8'))
        except ValueError as e:
            raise Trouble(f'{path} is not valid JSON: {e}')
        unknown = [k for k in given if k not in DEFAULTS and not k.startswith('_')]
        if unknown:
            raise Trouble(f'{path} has settings this program does not know: {", ".join(unknown)}')
        conf.update({k: v for k, v in given.items() if not k.startswith('_')})
        conf['weights'] = {**DEFAULTS['weights'], **conf['weights']}
    if str(conf['week_start_day']).lower() not in DAYS:
        raise Trouble('week_start_day must be a day name in English, such as "monday"')
    if not 0 <= int(conf['week_start_hour']) <= 23:
        raise Trouble('week_start_hour must be 0 to 23')
    return conf


def records_folder(conf, given=None):
    """Claude Code keeps its chat records in <config folder>/projects. The config folder is .claude in the home folder
    on every system (%USERPROFILE%\\.claude on Windows) unless CLAUDE_CONFIG_DIR says otherwise."""
    if given or conf['records']:
        path = Path(given or conf['records']).expanduser()
    else:
        path = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude').expanduser() / 'projects'
    if not path.is_dir():
        raise Trouble(f'no Claude Code records at {path}. Give the folder with --records PATH.')
    return path


class Clock:
    """Turns moments into local days and weeks. Wall-clock arithmetic, so a clock change does not move a week."""

    def __init__(self, conf):
        self.start, self.hour, self.zone = DAYS.index(conf['week_start_day'].lower()), int(conf['week_start_hour']), None
        if conf['timezone']:
            try:
                from zoneinfo import ZoneInfo
                self.zone = ZoneInfo(conf['timezone'])
            except Exception:
                raise Trouble(f'time zone {conf["timezone"]!r} is not available here. On Windows, Python needs the "tzdata" package for '
                              'named zones. Set "timezone" to null to use this computer\'s local time.')

    def local(self, t):
        return datetime.datetime.fromtimestamp(t, self.zone).replace(tzinfo=None)

    def day(self, t):
        return self.local(t).date().isoformat()

    def week(self, t):
        d = (self.local(t) - datetime.timedelta(hours=self.hour)).date()
        return self.week_of_day(d)

    def week_of_day(self, d):
        d = datetime.date.fromisoformat(d) if isinstance(d, str) else d
        return (d - datetime.timedelta(days=(d.weekday() - self.start) % 7)).isoformat()

    def parse(self, text, naive='utc'):
        """A time as text or a number -> seconds since 1970. A time with no zone is read as UTC, or as local time if told so."""
        if isinstance(text, (int, float)):
            return float(text) / (1000 if text > 1e11 else 1)
        text = str(text).strip()
        moment = datetime.datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=datetime.timezone.utc if naive == 'utc' else self.zone)
        return moment.timestamp()


def quoted(name):
    return '"' + str(name).replace('"', '""') + '"'


def redo_rows(conf):
    """Rows of (time, corrections, messages) from your own query, or None when it is not set up or cannot run. Read only."""
    s = conf['redos']
    if not s:
        return None
    if not (isinstance(s, dict) and s.get('sqlite') and s.get('query')):
        raise Trouble('"redos" needs "sqlite" (a database file) and "query" (returning time, corrections, messages)')
    path = Path(s['sqlite']).expanduser()
    if not path.exists():
        print(f'note: redos: {path} does not exist; interruptions are shown instead')
        return None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as db:
            rows = db.execute(s['query']).fetchall()
        if rows and len(rows[0]) != 3:
            raise sqlite3.Error('the query must return three columns: time, corrections, messages')
    except (sqlite3.Error, sqlite3.Warning) as e:
        print(f'note: redos could not be read ({e}); interruptions are shown instead')
        return None
    return rows


def source(conf, name, needed):
    """Rows of an optional extra source as dictionaries, or None when it is not set up. Read only."""
    s = conf['sources'].get(name)
    if not s:
        return None
    lacking = [k for k in needed if not s.get(k)]
    if lacking or not (s.get('sqlite') and s.get('table') or s.get('csv')):
        raise Trouble(f'source "{name}" needs "sqlite" and "table", or "csv", and the column names: {", ".join(needed)}')
    path = Path(s.get('sqlite') or s['csv']).expanduser()
    if not path.exists():
        print(f'note: source "{name}": {path} does not exist; shown as not available')
        return None
    try:
        if s.get('sqlite'):
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as db:
                have = {r[1] for r in db.execute(f'PRAGMA table_info({quoted(s["table"])})')}
                if not {s[k] for k in needed} <= have:    # SQLite would quietly read an unknown "column" as plain text
                    raise KeyError(f'table {s["table"]} lacks a named column')
                rows = [dict(zip(needed, r)) for r in db.execute(f'SELECT {", ".join(quoted(s[k]) for k in needed)} FROM {quoted(s["table"])}')]
        else:
            with open(path, encoding='utf-8-sig', newline='') as handle:
                rows = [{k: r[s[k]] for k in needed} for r in csv.DictReader(handle)]
    except (sqlite3.Error, KeyError) as e:
        print(f'note: source "{name}" could not be read ({e}); shown as not available')
        return None
    return rows
