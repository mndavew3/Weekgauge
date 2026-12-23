"""One rule for every figure: a week counts as different only when its 90% range does not overlap the range of the four full weeks before it."""
import datetime
import math
import statistics

from .measure import BETTER, MIX_SHIFT, TYPICAL, Z90, group_of, typical

WORD = {'improved': 'improved', 'regressed': 'regressed', 'up': 'went up', 'down': 'went down', 'noise': 'within noise',
        'early': 'no comparison yet', 'missing': 'not available'}
DAYS_EACH_SIDE = 14
DISAGREE = 20       # percent: when total tokens or the share of big jobs moved this far the other way, no verdict is given


def is_full(m, conf):
    return m['days'][0] >= conf['min_days'] and m['prompts'][0] >= conf['min_prompts']


def together(values, name):
    """Several weeks as one figure with its range."""
    n = len(values)
    if name in TYPICAL or name in ('card_setup', 'card_weight'):
        centre = statistics.fmean(math.log(v[0]) for v in values)
        half = math.sqrt(sum((math.log(v[2] / v[1]) / 2) ** 2 for v in values)) / n
        return math.exp(centre), math.exp(centre - half), math.exp(centre + half)
    centre, half = statistics.fmean(v[0] for v in values), math.sqrt(sum((v[2] - v[0]) ** 2 for v in values)) / n
    return centre, max(centre - half, 0), centre + half


def before(weeks, week, name, conf):
    """The four full weeks before, all within six weeks; [] when there are not four."""
    first = (datetime.date.fromisoformat(week) - datetime.timedelta(weeks=6)).isoformat()
    full = [w for w in sorted(weeks) if first <= w < week and name in weeks[w] and is_full(weeks[w], conf)][-4:]
    return full if len(full) == 4 else []


def baseline(weeks, week, name, conf):
    full = before(weeks, week, name, conf)
    return together([weeks[w][name] for w in full], name) if full else None


def against_start(weeks, week, name, conf):
    """Against the first four full weeks on record. A lasting gain fades from the four-week comparison; it stays in this one."""
    full = [w for w in sorted(weeks) if name in weeks[w] and is_full(weeks[w], conf)][:4]
    if len(full) < 4 or week <= full[-1] or name not in weeks[week]:
        return None
    return (*compare(weeks[week][name], together([weeks[w][name] for w in full], name), BETTER[name]), full[0], full[-1])


def compare(new, old, better):
    """-> (state, change in percent or None)."""
    percent = 100 * (new[0] / old[0] - 1) if old[0] else None
    if new[1] <= old[2] and new[2] >= old[1]:
        return 'noise', percent
    rose = new[0] > old[0]
    if better is None:
        return ('up' if rose else 'down'), percent
    return ('improved' if rose == (better == 'high') else 'regressed'), percent


def state(weeks, week, name, conf):
    if name not in weeks.get(week, {}):
        return 'missing', None
    old = baseline(weeks, week, name, conf)
    return compare(weeks[week][name], old, BETTER[name]) if old else ('early', None)


def tool_note(m):
    """The warning beside a week in which Claude Code itself changed: the change in cost may be the tool's doing."""
    parts = []
    if m.get('model_shift', [0])[0] >= MIX_SHIFT:
        parts.append(f'models changed ({m["model_shift"][4]})')
    if m.get('version_changed', [0])[0]:
        parts.append(f'version {m["version_changed"][4]}')
    return '; '.join(parts)


def verdict(weeks, week, conf, running=None):
    """-> (word, sentence) for the week as a whole: the typical prompt, held back when a sign of quality got worse."""
    if week == running:
        return 'NO VERDICT YET', 'the week has not ended, and a half week can be far off'
    if 'typical_prompt' not in weeks[week]:
        return "CAN'T SAY", f'too few prompts on record for figures ({weeks[week]["prompts"][0]:.0f})'
    what, percent = state(weeks, week, 'typical_prompt', conf)
    if what == 'early':
        return "CAN'T SAY", 'fewer than four full weeks on record in the six weeks before it'
    text = f'a typical prompt used {abs(percent):.0f}% {"more" if percent > 0 else "less"} than in the four full weeks before'
    if what == 'noise':
        return "CAN'T SAY", text + ', which is within noise'
    worse = [n for n in ('corrections', 'interrupted', 'relaunched') if state(weeks, week, n, conf)[0] == 'regressed']
    if what == 'improved' and worse:
        return "CAN'T SAY", text + f', but this got worse: {", ".join(worse)}'
    for name, words in (('tokens_standard', 'the whole week'), ('big_job_share', 'the share of the few biggest jobs')):
        old = statistics.fmean(weeks[w][name][0] for w in before(weeks, week, 'typical_prompt', conf))
        move = 100 * (weeks[week][name][0] / old - 1) if old else 0
        if abs(move) > DISAGREE and (move > 0) != (percent > 0):
            return "CAN'T SAY", text + f', but {words} went the other way ({move:+.0f}%)'
    return ('MORE efficient' if what == 'improved' else 'LESS efficient'), text


def before_after(db, conf, changes, mix):
    """For each recorded change: the typical prompt in the 14 days before and the 14 days after it, by the same rule."""
    rows = db.execute('SELECT at, chat, words, std, steps FROM prompt ORDER BY at').fetchall()
    out = []
    for t, label in changes:
        span = DAYS_EACH_SIDE * 86400
        item = dict(at=t, label=label, others=[l for u, l in changes if (u, l) != (t, label) and abs(u - t) < span], measures={})
        for name, value in (('typical_prompt', lambda r: r[3] / 1e3), ('typical_steps', lambda r: r[4]), ('typical_step', lambda r: r[3] / 1e3 / r[4])):
            old, new = (typical([(r[1], group_of(r[2]), value(r)) for r in rows if a <= r[0] < b], mix, conf['stretch'])
                        for a, b in ((t - span, t), (t, t + span)))
            if old and new:
                item['measures'][name] = (old, new, *compare(new, old, 'low'))
        out.append(item)
    return out
