"""--share: a copy of the figures that is safe to show to strangers.

It works from a list of what is allowed, and builds everything anew from that: numbers, dates, public model names, version numbers, and words
that are written in this program. Whatever is not on the list never gets in, so a new kind of private text cannot slip through."""
import re

from .floor import STEPS
from .measure import CARD, JUDGED, PARTS, TOTALS, tool_changes

MODEL = re.compile(r'claude-(?:\d{1,2}-){0,2}(?:opus|sonnet|haiku|fable)(?:-\d{1,2}){0,2}(?:-\d{8})?')
VERSION = re.compile(r'\d{1,4}\.\d{1,4}\.\d{1,5}')
PART_NAMES = {*PARTS.values(), *(name for name, _ in STEPS)}
STATES = {'improved', 'regressed', 'up', 'down', 'noise', 'early', 'missing'}


def model(name):
    return name if MODEL.fullmatch(str(name)) else 'another model'


def version(name):
    return name if VERSION.fullmatch(str(name)) else 'another version'


def figures(v):
    """(value, low, high, n) as plain numbers, and no note."""
    return tuple(None if x is None else float(x) for x in v[:4]) + ('',)


def weeks(given):
    out, before = {}, None
    for week in sorted(given):
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', week):
            continue
        m = out[week] = {k: figures(v) for k, v in given[week].items() if k in JUDGED or k in TOTALS or k in CARD}
        for k, v in given[week].items():
            kind, _, name = k.partition(':')
            if kind in ('model', 'version') and name:
                key = f'{kind}:{(model if kind == "model" else version)(name)}'
                m[key] = figures((v[0] + m.get(key, (0,))[0], None, None, v[3]))
        if 'typical_prompt' in m:
            if before:
                m.update(tool_changes(out[before], m, before))
            before = week
    return out


def letter(n):
    return f'project {chr(65 + n)}' if n < 26 else f'project {n + 1}'


def changes(given):
    return [(float(t), f'change {n}') for n, (t, _) in enumerate(given, 1)]


def before_after(given):
    return [dict(at=float(i['at']), label=f'change {n}', others=['another change'] if i['others'] else [],
                 measures={k: (tuple(map(float, old)), tuple(map(float, new)), what, percent) for k, (old, new, what, percent) in i['measures'].items() if k in JUDGED and what in STATES})
            for n, i in enumerate(given, 1)]


def floors(given):
    out = []
    pairs = lambda d: {k: [(float(t), float(v)) for t, v in d[k]] for k in ('new chat', 'after compaction') if k in d}
    for n, f in enumerate(given['folders']):
        what, *rest = f['moved']
        out.append(dict(name=letter(n), prompts=int(f['prompts']), steps=int(f['steps']), points=pairs(f['points']), lines=pairs(f['lines']),
                        kind='after compaction' if f['kind'] == 'after compaction' else 'new chat', moved=(what if what in STATES else 'missing', *(None if x is None else float(x) for x in rest)),
                        figures={k: (tuple(map(float, v)), what) for k, (v, what) in f['figures'].items() if k in JUDGED and what in STATES},
                        parts=[dict(part=p['part'] if p['part'] in PART_NAMES else 'another part', tokens=float(p['tokens']), how='measured' if p['how'] == 'measured' else 'estimated') for p in f['parts']]))
    return dict(folders=out, first=float(given['first']), last=float(given['last']))


def numbers(given):
    """The "Compare" block: figures, counts, a date, public model names and version numbers, and nothing else."""
    pair = lambda p: (float(p[0]), int(p[1])) if p else None

    def counted(found, public):
        out = {}
        for name, n in found.items():
            out[public(name)] = out.get(public(name), 0) + int(n)
        return out

    s = given['score']
    if s:     # figures, a public model name, a version number and the job set's code
        s = dict(score=None if s['score'] is None else float(s['score']), low=None if s['low'] is None else float(s['low']),
                 high=None if s['high'] is None else float(s['high']), model=model(s['model']), version=version(s['version']),
                 jobs=s['jobs'] if re.fullmatch(r'[0-9a-f]{12}', str(s['jobs'])) else 'another', job_count=int(s['job_count']), rounds=int(s['rounds']),
                 yours=tuple(map(int, s['yours'])), plain=tuple(map(int, s['plain'])), tokens=float(s['tokens']), at=float(s.get('at') or 0),
                 earlier=[(float(a), float(v), model(m)) for a, v, m in s.get('earlier', [])])
    plain = given['plain']
    return dict(score=s, setup=pair(given['setup']), weight=pair(given['weight']),
                ranges={k: tuple(map(float, given['ranges'][k])) for k in ('setup', 'weight') if given['ranges'].get(k)},
                models=counted(given['models'], model), versions=counted(given['versions'], version),
                plain=dict(tokens=float(plain['tokens']), model=model(plain['model']), at=float(plain['at'])) if plain else None)


def bench(given):
    return [dict(day=r['day'], model=model(r['model']), version=version(r['version']), **{k: r[k] + 0 for k in ('tasks', 'passed', 'std', 'steps', 'tokens')}) for r in given]
