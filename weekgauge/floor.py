"""The floor: what Claude carries before any work is done, per folder. And the optional audit of what each part of it costs."""
import collections
import concurrent.futures
import json
import os
import re
import statistics
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from .config import Trouble
from .grade import claude
from .judge import compare
from .measure import PARTS, group_of, ratio, typical

DAY = 86400
RECENT, SHOWN = 28 * DAY, 84 * DAY
PARTS_NOTE = ('"Estimated" means we counted the characters in the chat record and divided by four. Anything the record does not mention is left out. "Measured" comes from '
              'the optional command "weekgauge floor". It starts Claude with almost nothing, then adds one part at a time.')
# The audit starts with next to nothing and changes one thing from each run to the next, so the differences add up to the whole.
PLAIN = 'built-in skills and commands'      # the step at which a run is plain Claude Code, with nothing of yours added
BARE = dict(system='Answer briefly.', tools=False, skills=False, sources='', rules=False, hooks=False, servers=False, memory=False, here=False)
STEPS = (
    ('bare minimum (cannot be removed)', {}),
    ("Claude Code's own instructions", dict(system=None)),
    ('built-in tools', dict(tools=True)),
    (PLAIN, dict(skills=True)),
    ('your own skills, helpers and plugins', dict(sources='user')),
    ('your own CLAUDE.md and rules', dict(rules=True)),
    ('your own MCP servers', dict(servers=True)),
    ('being in this folder (git state, its MCP servers)', dict(here=True)),
    ("this folder's settings, CLAUDE.md and skills", dict(sources='user,project,local')),
    ('hooks (what they add at the start and to a prompt)', dict(hooks=True)),
    ('automatic memory', dict(memory=True)),
)


def switches(state):
    """The flags and environment that leave only the parts named in `state` switched on. Sign-in is not touched."""
    command, env = [], dict(os.environ)
    if state['system']:
        command += ['--system-prompt', state['system']]
    if not state['tools']:
        command += ['--tools', '']
    if not state['skills']:
        command += ['--disable-slash-commands']
    command += ['--setting-sources', state['sources']]
    if not state['hooks']:
        command += ['--settings', '{"disableAllHooks": true}']
    if not state['servers']:
        command += ['--strict-mcp-config']
    if not state['rules']:
        env['CLAUDE_CODE_DISABLE_CLAUDE_MDS'] = '1'
    if not state['memory']:
        env['CLAUDE_CODE_DISABLE_AUTO_MEMORY'] = '1'
    return command, env


def first_step(folder, model, state):
    """Tokens Claude read on its first step, for a one-word question, with only the parts named in `state` switched on."""
    flags, env = switches(state)
    command = [claude(), '-p', '--model', model, '--output-format', 'stream-json', '--verbose', '--no-session-persistence', '--max-budget-usd', '1',
               '--permission-mode', 'dontAsk', *flags]     # never asks, and never takes a looser default from your settings
    with tempfile.TemporaryDirectory() as empty:
        try:
            r = subprocess.run(command, input='Reply with the one word OK.', cwd=folder if state['here'] else empty, env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
        except subprocess.TimeoutExpired:
            raise Trouble('claude did not answer within five minutes; nothing was stored')
    for line in r.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        use = (d.get('message') or {}).get('usage') if d.get('type') == 'assistant' else None
        size = sum(use.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')) if use else 0
        if size:
            return size
    raise Trouble(f'claude gave no token count: {(r.stderr or r.stdout)[:200]}')


def audit(db, folder, model):
    folder = str(Path(folder).expanduser().resolve())
    if not Path(folder).is_dir():
        raise Trouble(f'{folder} is not a folder')
    states, state = [], dict(BARE)
    for _, change in STEPS:
        state = {**state, **change}
        states.append(state)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:    # the last one twice: the gap is the noise
        sizes = list(pool.map(lambda s: first_step(folder, model, s), states + [state]))
    run, before = uuid.uuid4().hex[:8], 0
    for (part, _), size in zip(STEPS, sizes):
        print(f'{part:<56}{size - before:>+10,} tokens at every step')
        db.execute('INSERT INTO audit VALUES (?,?,?,?,?,?,?)', (run, time.time(), folder, model, part, before, size))
        before = size
    db.commit()
    print(f'{"everything":<56}{before:>10,}   (a second run read {sizes[-1]:,}: differences of that size mean nothing)')


def short_names(folders):
    """The last part of each path; two parts where the last is shared."""
    parts = {f: [p for p in re.split(r'[\\/]+', f) if p] or ['(unknown)'] for f in folders}
    last = collections.Counter(p[-1] for p in parts.values())
    return {f: p[-1] if last[p[-1]] == 1 else '/'.join(p[-2:]) for f, p in parts.items()}


def gathered(db, conf, clock, mix, until=None):
    """Everything the first three parts of the page show, busiest folder first. "Now" is the newest prompt on record."""
    until = until or db.execute('SELECT MAX(at) FROM prompt').fetchone()[0] or time.time()
    recent = db.execute('SELECT folder, chat, words, std, steps, main FROM prompt WHERE at > ? AND at <= ?', (until - RECENT, until)).fetchall()
    count = collections.Counter(r[0] for r in recent)
    names, out = short_names(count), []
    labels = db.execute('SELECT folder, at, corrected FROM message_label WHERE at > ? AND at <= ?', (until - RECENT, until)).fetchall()
    for folder, prompts in count.most_common(12):
        f = dict(name=names[folder], prompts=prompts, steps=sum(r[5] for r in recent if r[0] == folder), points={}, lines={}, figures={}, parts=[])
        for t, kind, n in db.execute('SELECT at, kind, tokens FROM floor WHERE folder=? AND at > ? AND at <= ? ORDER BY at', (folder, until - SHOWN, until)):
            f['points'].setdefault(kind, []).append((t, n))
        for kind, points in f['points'].items():
            weeks = collections.defaultdict(list)
            for t, n in points:
                weeks[clock.week(t)].append((t, n))
            f['lines'][kind] = [(statistics.fmean(t for t, _ in w), statistics.median(n for _, n in w)) for _, w in sorted(weeks.items())]
        # judged on compactions where there are enough of them, else on new chats
        f['kind'], f['moved'] = 'new chat', ('missing', None, None, 0)
        for kind in ('new chat', 'after compaction'):
            points = f['points'].get(kind, [])
            new, old = [p for p in points if p[0] > until - RECENT], [p for p in points if until - 2 * RECENT < p[0] <= until - RECENT]
            if len(new) >= (3 if kind == 'after compaction' else 1):
                middle = [statistics.median(n for _, n in part) if part else None for part in (old, new)]
                a, b = (typical([(clock.day(t), 0, n) for t, n in part], [1], conf['stretch']) for part in (old, new))
                f['kind'], f['moved'] = kind, (compare(b, a, 'low')[0] if a and b else 'early', 100 * (middle[1] / middle[0] - 1) if old else None, *middle)
        if not f['moved'][3]:
            f['points'] = {}
        for name, value in (('typical_prompt', lambda r: r[3] / 1e3), ('typical_steps', lambda r: r[4]), ('typical_step', lambda r: r[3] / 1e3 / r[4])):
            here, rest = (typical([(r[1], group_of(r[2]), value(r)) for r in recent if (r[0] == folder) == side], mix or [0], conf['stretch']) for side in (True, False))
            if here:
                f['figures'][name] = (here, compare(here, rest, None)[0] if rest else 'early')
        cells = {side: collections.defaultdict(collections.Counter) for side in (True, False)}
        for where, t, wrong in labels:
            x = cells[where == folder][where, clock.day(t)]
            x['n'] += 1
            x['wrong'] += wrong
        here, rest = (ratio(list(cells[side].values()), 'wrong', 'n', 100, True, conf['stretch']) for side in (True, False))
        if here:
            f['figures']['corrections'] = (here, compare(here, rest, None)[0] if rest else 'early')
        found = db.execute('SELECT part, whole - without FROM audit WHERE run = (SELECT run FROM audit WHERE folder=? ORDER BY at DESC LIMIT 1)', (folder,)).fetchall()
        if found:
            f['parts'] = [dict(part=p, tokens=n, how='measured') for p, n in found]
        else:
            sizes = collections.defaultdict(list)
            for part, n in db.execute('SELECT part, letters FROM part WHERE folder=? AND at > ? AND at <= ?', (folder, until - RECENT, until)):
                sizes[part].append(n)
            f['parts'] = sorted((dict(part=PARTS[p], tokens=statistics.median(n) / 4, how='estimated') for p, n in sizes.items()), key=lambda p: -p['tokens'])
        out.append(f)
    return dict(folders=out, first=until - SHOWN, last=until)
