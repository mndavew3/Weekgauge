"""The two blocks at the top of the page: numbers you can compare with other people's, and your own weekly scorecard."""
import datetime
import statistics
import time

from . import score
from .floor import PLAIN, RECENT
from .judge import baseline, compare, state, tool_note
from .measure import BETTER, typical

HISTORY = 'Setup and weight per step, week by week'
# name, figure, what it counts, where the detail is (page section, its title), what lowers it
AREAS = (
    ('Setup', 'card_setup', 'tokens read on the first step of a new chat', 'history', HISTORY,
     'Shorten your CLAUDE.md and rules files, and remove the skills, plugins and MCP servers you do not use.'),
    ('Trips', 'typical_steps', 'steps in a typical prompt', 'trend', 'Week by week',
     'Say which files you mean and what you want back, so Claude needs fewer steps to find out.'),
    ('Weight per step', 'card_weight', 'tokens read per model call', 'history', HISTORY,
     'Start a new chat or compact sooner, and keep whole large files and long command output out of the chat.'),
)
REDOS = {
    'card_redos': ('Redos', 'card_redos', 'redos per 100 messages, from your own query', 'grid', 'Where something changed',
                   'Say what a finished result looks like before Claude starts, and agree on a plan first for anything large.'),
    'interrupted': ('Redos', 'interrupted', 'interruptions per 100 prompts', 'trend', 'Week by week',
                    'Say what a finished result looks like before Claude starts, and agree on a plan first for anything large.'),
}


def numbers(db, stretch=1.4):
    """Setup and weight per step over the last 28 days of records on file: the same definitions as in the weekly scorecard, for everybody.
    With them: a likely range for each, the models and versions behind them, and plain Claude Code's first step if "floor" has measured it."""
    since = (db.execute('SELECT MAX(at) FROM prompt').fetchone()[0] or time.time()) - RECENT
    ranges = {}

    def typical_of(name, query):
        found = db.execute(query, (since,)).fetchall()
        if not found:
            return None
        rows = [(int(at // 86400), 0, n) for at, n in found]     # days are the observations for the range
        ranged = typical(rows, [1], stretch) if len({r[0] for r in rows}) >= 3 else None
        ranges[name] = ranged[1:3] if ranged else None
        return statistics.geometric_mean(n for _, n in found), len(found)

    def behind(column):
        return dict(db.execute(f'SELECT {column}, COUNT(*) FROM step_tool WHERE at > ? GROUP BY 1', (since,)))

    plain = db.execute('SELECT whole, model, at FROM audit WHERE part=? ORDER BY at DESC LIMIT 1', (PLAIN,)).fetchone()
    return dict(score=score.latest(db), setup=typical_of('setup', "SELECT at, tokens FROM floor WHERE kind='new chat' AND at > ?"),
                weight=typical_of('weight', 'SELECT at, read FROM step_read WHERE at > ?'), ranges=ranges,
                models=behind('model'), versions=behind('version'), plain=dict(zip(('tokens', 'model', 'at'), plain)) if plain else None)


def scorecard(weeks, conf, running):
    """The latest full week in four areas, next to the week before it and to the four full weeks before it."""
    full = [w for w in sorted(weeks) if 'typical_prompt' in weeks[w] and w != running]
    if not full:
        return None
    week = full[-1]
    last = (datetime.date.fromisoformat(week) - datetime.timedelta(days=7)).isoformat()
    rows = []
    for title, name, unit, section, heading, lowers in AREAS + (REDOS['card_redos' if 'card_redos' in weeks[week] else 'interrupted'],):
        now, then, usual = weeks[week].get(name), weeks.get(last, {}).get(name), baseline(weeks, week, name, conf)
        against_last = compare(now, then, BETTER[name]) if now and then else ('early' if now else 'missing', None)
        against_usual, shown, before = state(weeks, week, name, conf), now, then
        if name == 'card_setup':
            # with fewer than five new chats in a week there is a figure but no range, so nothing is judged
            few, few_before = (weeks.get(w, {}).get('card_setup_few') for w in (week, last))
            before = then or few_before
            if not now and few:
                shown, unit = few, f'{unit}, from only {few[3]:.0f}: five are needed to judge'
                against_last = against_usual = ('early', None)
            elif now and few_before:
                against_last = ('early', None)
        rows.append(dict(title=title, tokens=name in ('card_setup', 'card_weight'), unit=unit, section=section, heading=heading, lowers=lowers, now=shown[0] if shown else None,
                         last=(before[0] if before else None, *against_last), usual=(usual[0] if usual and now else None, *against_usual)))
    # the areas that got clearly worse, the furthest moved first
    moved = {r['title']: max((p or 0) for _, how, p in (r['last'], r['usual']) if how == 'regressed') for r in rows if 'regressed' in (r['last'][1], r['usual'][1])}
    return dict(week=week, last=last, rows=rows, note=tool_note(weeks[week]), worse=sorted(moved, key=lambda title: -moved[title]))
