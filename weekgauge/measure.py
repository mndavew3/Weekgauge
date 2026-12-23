"""Reads the chat records, works out the weekly figures, and keeps them in weekgauge.db."""
import bisect
import collections
import datetime
import hashlib
import json
import math
import multiprocessing
import os
import re
import sqlite3
import statistics
import time
from pathlib import Path

from .config import Clock, Trouble, redo_rows, source

VERSION = 'weekgauge 1'     # raise the number when a definition changes: weeks are then worked out again where records still exist
KINDS = ('input', 'cache_write', 'cache_write_1h', 'cache_read', 'output')
FIELDS = ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')
KEEP = ('"type":"assistant"', '"type":"user"', '"type": "assistant"', '"type": "user"', '"queued_command"', '"compact_boundary"', '"skill_listing"', '"agent_listing_delta"',
        '"deferred_tools_delta"', '"mcp_instructions_delta"', '"type":"instructions"')
# what Claude Code writes down at the start of a chat about the things it loaded -> the name shown for it
PARTS = {'skill_listing': 'list of skills and commands', 'agent_listing_delta': 'list of helper kinds', 'deferred_tools_delta': 'names of tools loaded on demand',
         'mcp_instructions_delta': 'instructions from MCP servers', 'instructions': 'rules files (CLAUDE.md) and memory'}
LOCAL = re.compile(r'(?:<command-name>)?/(?:compact|model|context|clear|exit)\b')      # typed, but asks Claude for nothing
REDO = re.compile(r'^[\s\W_]*(?:redo|again|retry|re-run|rerun|second try)\b[\s\W_]*', re.I)
LENGTHS = (3, 12, 30, 80, 10**9)     # prompts are sorted by number of words into these groups
MIX_FROM = 300                       # the mix of lengths is frozen once this many prompts have been seen
MIX_SHIFT = 20                       # points of tokens that moved to other models: the week is marked
Z90 = 1.645

# name: (plain words, which way is better, numerator, denominator, scale, numerator is a count of events)
RATIOS = {
    'context_per_step': ('average read per step, main chat only, thousands of tokens', 'low', 'main_raw', 'main_calls', 1e-3, False),
    'helper_share': ('% of standard tokens spent by helpers (agents Claude starts)', None, 'helper_std', 'std', 100, False),
    'unattended_share': ('% of standard tokens in chats nobody typed in', None, 'unattended', 'std', 100, False),
    'reread_share': ('% of all tokens that were read before', None, 'reread', 'raw', 100, False),
    'corrections': ('times you corrected Claude, per 100 messages, from your labelled messages', 'low', 'corrected', 'labelled', 100, True),
    'interrupted': ('times you interrupted Claude, per 100 prompts', 'low', 'interrupted', 'prompts', 100, True),
    'relaunched': ('helper jobs started again under the same title, per 100', 'low', 'relaunched', 'launched', 100, True),
    'failed_calls': ('failed tool calls per 100', 'low', 'failed', 'tools', 100, True),
    'repeat_reads': ('files read again without need, per 100 reads', 'low', 'rereads', 'reads', 100, True),
}
TYPICAL = {
    'typical_prompt': ('typical prompt, thousands of standard tokens', 'low'),
    'typical_steps': ('steps in a typical prompt', 'low'),
    'typical_step': ('cost per step in a typical prompt, thousands of standard tokens', 'low'),
    'graded_prompt': ('typical prompt, adjusted for difficulty, thousands of standard tokens', 'low'),
    'minutes_to_answer': ('minutes until Claude is done with a typical prompt', 'low'),
    'cost_typical_prompt': ('typical prompt, dollars at your price list', 'low'),
}
TOTALS = {
    'prompts': 'prompts on record', 'calls': 'steps on record', 'days': 'days with records', 'helper_jobs': 'helper jobs that ran',
    'big_job_share': '% of prompt cost in the most expensive 5% of prompts', 'tokens_raw': 'raw tokens, millions', 'tokens_standard': 'standard tokens, millions', 'cost_usd': 'dollars at your price list',
    'records': 'steps + prompts on record', 'model_shift': 'points of tokens on other models than the week before',
    'version_changed': 'main Claude Code version differs from the week before (1 = yes)',
    'card_setup_few': 'setup: tokens read on the first step of a new chat, thousands, from too few chats to judge',
}
# the figures only the weekly scorecard needs
CARD = {
    'card_setup': ('setup: tokens read on the first step of a new chat, thousands', 'low'),
    'card_weight': ('weight per step: tokens read per model call, thousands', 'low'),
    'card_redos': ('redos per 100 messages, from your own Redos query', 'low'),
}
WORDS = {**{k: v[0] for k, v in TYPICAL.items()}, **{k: v[0] for k, v in RATIOS.items()}, **{k: v[0] for k, v in CARD.items()}, **TOTALS}
BETTER = {**{k: v[1] for k, v in TYPICAL.items()}, **{k: v[1] for k, v in RATIOS.items()}, **{k: v[1] for k, v in CARD.items()}}
JUDGED = tuple(TYPICAL) + tuple(RATIOS)


def text_of(content):
    if isinstance(content, str):
        return content
    return ' '.join(b.get('text') or '' for b in content or [] if isinstance(b, dict))


def title_of(text):
    """A helper job's title without "again", "retry" and a trailing number."""
    text, before = (text or '').strip().lower(), None
    while text != before:
        text, before = REDO.sub('', text, count=1), text
    return re.sub(r'\d+\s*$', '', text).strip(' \t\n\r.,;:!?-_()[]"\'')


def letters(v):
    """How many characters of text an entry holds, whatever its shape."""
    return len(v) if isinstance(v, str) else sum(map(letters, v.values() if isinstance(v, dict) else v)) if isinstance(v, (dict, list)) else 0


def moment(text):
    return datetime.datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text).timestamp()


def key_of(chat, t):
    return hashlib.sha256(f'{chat}|{t}'.encode()).hexdigest()[:20]


def scan(path, with_text=False):
    """One record file -> its steps (one per message id: a step is written on several lines, and the largest count of each field is
    the finished one) and the messages that started its turns."""
    path = Path(path)
    calls, by_tool, seen_reads, prompts, launches, stops, floors, parts = {}, {}, set(), [], {}, [], [], {}
    fresh = 'new chat'
    entry = first = folder = None
    said = ''
    with open(path, encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if not any(k in line for k in KEEP):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            kind = d.get('type') if isinstance(d, dict) else None
            if kind not in ('assistant', 'user', 'attachment', 'system') or not d.get('timestamp'):
                continue
            t = moment(d['timestamp'])
            entry, folder = entry or d.get('entrypoint'), folder or d.get('cwd')
            first = t if first is None else first
            message = d.get('message') or {}
            if kind == 'system':
                if d.get('subtype') == 'compact_boundary':
                    seen_reads.clear()
                    fresh = 'after compaction'
            elif kind == 'attachment':
                a = d.get('attachment') or {}
                if a.get('type') in PARTS and not calls:
                    parts[a['type']] = parts.get(a['type'], 0) + letters({k: v for k, v in a.items() if k in ('content', 'addedLines', 'addedBlocks')} or {k: v for k, v in a.items() if k != 'type'})
                if a.get('type') == 'queued_command' and (a.get('origin') or {}).get('kind') == 'human':
                    text = text_of(a.get('prompt')).lstrip()
                    if not LOCAL.match(text):
                        prompts.append((t, 'queued', text, said))
            elif kind == 'user':
                content = message.get('content')
                results = [b for b in content if isinstance(b, dict) and b.get('type') == 'tool_result'] if isinstance(content, list) else []
                for b in results:
                    if b.get('is_error'):
                        launches.pop(b.get('tool_use_id'), None)    # it never ran
                        call = by_tool.get(b.get('tool_use_id'))
                        if call and not d.get('toolDenialKind'):
                            call['failed'] += 1
                if results:
                    continue
                text = text_of(content).lstrip()
                origin = (d.get('origin') or {}).get('kind')
                if text.startswith('[Request interrupted'):
                    stops.append(t)
                elif LOCAL.match(text) or text.startswith('Stop hook feedback'):
                    pass
                elif origin == 'human' or (origin is None and not d.get('isMeta') and text and (text.startswith('<command-message>')
                        or not text.startswith(('<', 'This session is being continued')))):
                    prompts.append((t, 'human', text, said))
                elif origin:
                    prompts.append((t, 'machine', '', ''))
            else:
                usage, mid = message.get('usage') or {}, message.get('id')
                if with_text and text_of(message.get('content')).strip():
                    said = text_of(message.get('content'))[-600:]
                if not mid or not sum(usage.get(k) or 0 for k in FIELDS):
                    continue
                call = calls.get(mid)
                if call is None:
                    call = calls[mid] = dict(t=t, end=t, model=message.get('model') or 'unknown', version=d.get('version') or 'unknown',
                                             use=dict.fromkeys(FIELDS, 0), hour=0, tools=0, reads=0, failed=0, rereads=0)
                    if fresh:
                        floors.append((t, fresh, call))
                        fresh = None
                call['end'] = max(call['end'], t)
                for k in FIELDS:
                    call['use'][k] = max(call['use'][k], usage.get(k) or 0)
                call['hour'] = max(call['hour'], (usage.get('cache_creation') or {}).get('ephemeral_1h_input_tokens') or 0)
                for b in message.get('content') or []:
                    if not isinstance(b, dict) or b.get('type') != 'tool_use' or b.get('id') in by_tool:
                        continue
                    by_tool[b.get('id')] = call
                    name, given = b.get('name'), b.get('input') or {}
                    call['tools'] += 1
                    if name in ('Agent', 'Task') and title_of(given.get('description')):
                        launches[b.get('id')] = (t, title_of(given.get('description')), given.get('subagent_type') or '')
                    elif name == 'Read':
                        key = (given.get('file_path'), given.get('offset'), given.get('limit'), given.get('pages'))
                        call['reads'] += 1
                        call['rereads'] += key in seen_reads
                        seen_reads.add(key)
                    elif name in ('Edit', 'Write', 'NotebookEdit'):
                        seen_reads = {k for k in seen_reads if k[0] != given.get('file_path')}
    helper = 'subagents' in path.parts
    chat = path.parts[path.parts.index('subagents') - 1] if helper else path.stem
    # programs that drive Claude Code (claude -p, the SDK) name themselves "sdk-..."; everything else is a person at a keyboard
    return dict(path=str(path), chat=chat, helper=helper, typed=not (entry or '').startswith('sdk'), folder=folder or '', first=first,
                calls=calls, prompts=prompts if with_text else [(t, w, x, '') for t, w, x, _ in prompts], launches=launches, stops=stops, parts=parts,
                floors=[(t, kind, sum(c['use'][k] for k in FIELDS[:3])) for t, kind, c in floors])


def read_all(records, conf, with_text=False):
    files = sorted((p for p in Path(records).rglob('*.jsonl') if p.name != 'journal.jsonl'), key=lambda p: -p.stat().st_size)
    if with_text or len(files) < 20:
        chats = [scan(p, with_text) for p in files]
    else:
        with multiprocessing.Pool(min(8, os.cpu_count() or 2)) as pool:
            chats = pool.map(scan, [str(p) for p in files], chunksize=1)
    skip = [Path(f).expanduser() for f in conf['skip_folders']]
    for c in chats:
        here = Path(c['folder'])
        c['typed'] = c['typed'] and not any(here == s or s in here.parents for s in skip)
    return sorted((c for c in chats if c['first'] is not None), key=lambda c: (c['first'], c['path']))


def turns_of(chats):
    """{chat: [(time, who, text, said before)]}, each message once. A message queued during a turn is sometimes written twice."""
    typed = {c['chat'] for c in chats if not c['helper'] and c['typed']}
    said = {}
    for c in chats:
        if not c['helper'] and c['chat'] in typed:
            for t, who, text, before in c['prompts']:
                said.setdefault((t, who, text), (c['chat'], before))
    turns = collections.defaultdict(list)
    for (t, who, text), (chat, before) in said.items():
        turns[chat].append((t, who, text, before))
    for chat, items in turns.items():
        items.sort()
        last, kept = {}, []
        for item in items:
            t, who, text, _ = item
            old = last.get(text)
            if who == 'machine' or not old or old[1] == who or t - old[0] > 600:
                kept.append(item)
            last[text] = (t, who)
        turns[chat] = kept
    return turns


def gather(chats, conf, clock, prices):
    """-> {week: {(chat, day): counts}}, {week: [prompt rows]}, {week: [minutes rows]}. A copy of a step or prompt counts once."""
    cells = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    spent, answers, jobs, seen = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(dict), set()
    weight, typed = conf['weights'], {c['chat'] for c in chats if not c['helper'] and c['typed']}
    for chat in chats:
        used = set()
        for mid, c in chat['calls'].items():
            if mid in seen:
                continue
            seen.add(mid)
            use, week = c['use'], clock.week(c['t'])
            hour = min(c['hour'], use['cache_creation_input_tokens'])
            kinds = dict(zip(KINDS, (use['input_tokens'], use['cache_creation_input_tokens'] - hour, hour, use['cache_read_input_tokens'], use['output_tokens'])))
            raw, std = sum(kinds.values()), sum(weight[k] * v for k, v in kinds.items())
            price = prices.get(c['model'])
            usd = sum(price[k] * v for k, v in kinds.items()) / 1e6 if price else 0
            x = cells[week][chat['chat'], clock.day(c['t'])]
            x['model', c['model']] += raw
            x['version', c['version']] += 1
            for k, v in (('calls', 1), ('raw', raw), ('std', std), ('usd', usd), ('unpriced', 0 if price else raw), ('reread', kinds['cache_read']),
                         ('tools', c['tools']), ('reads', c['reads']), ('unattended', 0 if chat['chat'] in typed else std), ('failed', c['failed']), ('rereads', c['rereads'])):
                x[k] += v
            if chat['helper']:
                x['helper_std'] += std
                x['helpers'] += week not in used
                used.add(week)
            else:
                x['main_calls'] += 1
                x['main_raw'] += raw
                answers[chat['chat']].append((c['t'], c['end']))
            # a helper's spend belongs to the prompt that was open when the helper started
            spent[chat['chat']].append((chat['first'] if chat['helper'] else c['t'], week, std, raw, usd, not chat['helper']))
        jobs[chat['chat']].update(chat['launches'])
        if chat['typed'] and not chat['helper']:
            for t in chat['stops']:
                cells[clock.week(t)][chat['chat'], clock.day(t)]['interrupted'] += 1
    for chat, launches in jobs.items():
        earlier = {}
        for t, title, kind in sorted(launches.values()):
            x = cells[clock.week(t)][chat, clock.day(t)]
            x['launched'] += 1
            x['relaunched'] += t - earlier.setdefault((title, kind), t) >= 60    # twins launched together are no second try
    prompts, minutes = collections.defaultdict(list), collections.defaultdict(list)
    folders = {c['chat']: c['folder'] for c in chats if not c['helper']}
    for chat, items in turns_of(chats).items():
        costs, steps, human = sorted(spent[chat]), sorted(answers[chat]), [i for i in items if i[1] != 'machine']
        starts, begins, edges = [c[0] for c in costs], [s[0] for s in steps], [i[0] for i in items]
        for n, (t, who, text, _) in enumerate(human):
            week, until = clock.week(t), human[n + 1][0] if n + 1 < len(human) else math.inf
            cells[week][chat, clock.day(t)]['prompts'] += 1
            mine = [c for c in costs[bisect.bisect_left(starts, t):bisect.bisect_left(starts, until)] if c[1] == week]
            if mine:    # none: the next message came before any step was taken, and that one carries the cost
                prompts[week].append(dict(key=key_of(chat, t), at=t, chat=key_of(chat, clock.day(t)), words=len(text.split()),
                                          std=sum(c[2] for c in mine), steps=len(mine), raw=sum(c[3] for c in mine), usd=sum(c[4] for c in mine),
                                          folder=folders.get(chat, ''), main=sum(c[5] for c in mine)))
            k = bisect.bisect_right(edges, t)
            turn = steps[bisect.bisect_left(begins, t):bisect.bisect_left(begins, edges[k] if k < len(edges) else math.inf)]
            if who == 'human' and turn and clock.week(turn[-1][0]) == week:
                minutes[week].append((key_of(chat, clock.day(t)), 0, max(turn[-1][1] - t, 1) / 60))
    return cells, prompts, minutes


def ratio(cells, top, bottom, scale, events, stretch):
    """Sum over sum, with its 90% range; each chat-day is one observation. For counted events the range is never narrower than chance
    alone allows, so that a week with none of them is not taken for a certain zero."""
    a, b = [c[top] for c in cells], [c[bottom] for c in cells]
    if not sum(b):
        return None
    r, n = sum(a) / sum(b), len(cells)
    se = math.sqrt(sum((x - r * y) ** 2 for x, y in zip(a, b)) * n / max(n - 1, 1)) / sum(b)
    if events:
        se = max(se, math.sqrt(sum(a) + 1) / sum(b))
    return scale * r, scale * max(r - Z90 * stretch * se, 0), scale * (r + Z90 * stretch * se), sum(b)


def group_of(words):
    return bisect.bisect_left(LENGTHS, words)


def typical(rows, mix, stretch):
    """rows of (chat-day, group, value) -> geometric mean in the fixed mix of groups, with its 90% range; None when a group is too thin."""
    groups = collections.defaultdict(list)
    for cluster, g, value in rows:
        if value > 0:
            groups[g].append((cluster, math.log(value)))
    shares = {g: s for g, s in enumerate(mix) if s > 0}
    if not shares or min(len(groups[g]) for g in shares) < 5:
        return None
    centre, pull, whole = 0.0, collections.Counter(), sum(shares.values())
    for g, share in shares.items():
        mean = statistics.fmean(v for _, v in groups[g])
        centre += share / whole * mean
        for cluster, v in groups[g]:
            pull[cluster] += share / whole * (v - mean) / len(groups[g])
    n = len(pull)
    se = stretch * math.sqrt(sum(v * v for v in pull.values()) * n / max(n - 1, 1))
    return math.exp(centre), math.exp(centre - Z90 * se), math.exp(centre + Z90 * se), sum(len(groups[g]) for g in shares)


def price_list(folder):
    """prices.json: {"model id": {"input": dollars per million tokens, "output": ..., "cache_write": ..., "cache_write_1h": ..., "cache_read": ...}}"""
    path = folder / 'prices.json'
    if not path.exists():
        return {}
    try:
        prices = {m: p for m, p in json.loads(path.read_text(encoding='utf-8')).items() if not m.startswith('_')}
        for m, p in prices.items():
            if set(KINDS) - set(p):
                raise Trouble(f'{path}: {m} needs {", ".join(KINDS)}')
        return prices
    except (ValueError, AttributeError, TypeError) as e:
        raise Trouble(f'{path} is not a valid price list: {e}')


SCHEMA = '''
CREATE TABLE IF NOT EXISTS week_value (week_start TEXT, measure TEXT, value REAL, low REAL, high REAL, n INTEGER, note TEXT, version TEXT,
  computed_at REAL, PRIMARY KEY (week_start, measure));
CREATE TABLE IF NOT EXISTS prompt (key TEXT PRIMARY KEY, week_start TEXT, at REAL, chat TEXT, words INTEGER, std REAL, steps INTEGER, raw REAL, usd REAL,
  folder TEXT, main INTEGER);
CREATE TABLE IF NOT EXISTS floor (key TEXT, at REAL, folder TEXT, kind TEXT, tokens REAL, PRIMARY KEY (key, kind));
CREATE TABLE IF NOT EXISTS part (key TEXT, at REAL, folder TEXT, part TEXT, letters INTEGER, PRIMARY KEY (key, part));
CREATE TABLE IF NOT EXISTS message_label (week_start TEXT, at REAL, folder TEXT, corrected INTEGER);
CREATE TABLE IF NOT EXISTS audit (run TEXT, at REAL, folder TEXT, model TEXT, part TEXT, without REAL, whole REAL);
CREATE TABLE IF NOT EXISTS own_change (id INTEGER PRIMARY KEY, at REAL, label TEXT);
CREATE TABLE IF NOT EXISTS grade (key TEXT PRIMARY KEY, grade INTEGER, model TEXT, at REAL);
CREATE TABLE IF NOT EXISTS bench (run TEXT, at REAL, model TEXT, version TEXT, task TEXT, passed INTEGER, tokens REAL, std REAL, steps INTEGER, usd REAL);
CREATE TABLE IF NOT EXISTS setting (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS score (run TEXT, at REAL, model TEXT, version TEXT, jobs TEXT, job_count INTEGER, round INTEGER, setup TEXT, task TEXT,
  passed INTEGER, tokens REAL, std REAL, steps INTEGER, usd REAL);
CREATE TABLE IF NOT EXISTS step_read (key TEXT PRIMARY KEY, at REAL, read INTEGER);
CREATE TABLE IF NOT EXISTS step_tool (key TEXT PRIMARY KEY, at REAL, model TEXT, version TEXT);
'''


def connect(folder):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / 'weekgauge.db', timeout=60)
    db.executescript(SCHEMA)
    return db


def setting(db, key, value=None):
    if value is not None:
        db.execute('INSERT OR REPLACE INTO setting VALUES (?,?)', (key, json.dumps(value)))
        db.commit()
    row = db.execute('SELECT value FROM setting WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else None


def shares(groups, size):
    count = collections.Counter(groups)
    total = sum(count.values())
    return [round(count[g] / total, 4) if count[g] >= 0.02 * total else 0 for g in range(size)] if total else [0] * size


def the_mix(db, conf, prompts):
    """How your prompts divide over the five lengths. Learned once and then kept, so that every week is measured in the same mix."""
    if conf['mix']:
        return conf['mix']
    kept = setting(db, 'mix')
    if kept:
        return kept
    groups = [group_of(p['words']) for rows in prompts.values() for p in rows]
    mix = shares(groups, len(LENGTHS))
    if len(groups) >= MIX_FROM:
        setting(db, 'mix', mix)
    return mix


def graded(rows, grades, db, stretch):
    """The typical prompt with difficulty held equal: grades 1-2, 3 and 4-5 in a fixed mix, from the prompts that were graded."""
    have = [(p['chat'], (0, 0, 1, 2, 2)[grades[p['key']] - 1], p['std'] / 1e3) for p in rows if p['key'] in grades]
    mix = setting(db, 'grade_mix')
    return typical(have, mix, stretch) if have and mix else None


def reads_of(chats):
    """[(key, time, tokens read, chat, model, version)] for every step of the chats you typed in and their helpers. A copy of a step counts once."""
    typed, out = {c['chat'] for c in chats if not c['helper'] and c['typed']}, {}
    for c in chats:
        if c['chat'] in typed:
            for mid, call in c['calls'].items():
                read = sum(call['use'][k] for k in FIELDS[:3])
                if read:
                    out.setdefault(mid, (key_of('step', mid), call['t'], read, c['chat'], call['model'], call['version']))
    return list(out.values())


def compute(db, folder, records, conf):
    clock, prices = Clock(conf), price_list(folder)
    chats = read_all(records, conf)
    cells, prompts, minutes = gather(chats, conf, clock, prices)
    mine = [c for c in chats if c['typed'] and not c['helper']]
    folders = {c['chat']: c['folder'] for c in mine}
    extra = dict(labels=[], reads=reads_of(chats), floors=[(key_of(c['chat'], t), t, c['folder'], kind, n) for c in mine for t, kind, n in c['floors'] if n],
                 parts=[(key_of(c['chat'], c['first']), c['first'], c['folder'], k, n) for c in mine for k, n in c['parts'].items()])
    with_chat = bool(conf['sources'].get('message_labels', {}).get('session'))
    labels = source(conf, 'message_labels', ('time', 'label') + (('session',) if with_chat else ()))
    if labels is not None:
        s = conf['sources']['message_labels']
        for r in labels:
            try:
                t = clock.parse(r['time'], s.get('time_without_zone', 'utc'))
            except (ValueError, TypeError):
                continue
            x = cells[clock.week(t)]['labels', clock.day(t)]
            x['labelled'] += 1
            wrong = s.get('correction', 'correction') in re.split(r'[,;\s]+', str(r['label'] or ''))
            x['corrected'] += wrong
            if with_chat and r['session'] in folders:
                extra['labels'].append((clock.week(t), t, folders[r['session']], int(wrong)))
    mix, stretch = the_mix(db, conf, prompts), conf['stretch']
    redos = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for at, wrong, total in redo_rows(conf) or []:
        try:
            t = clock.parse(at, 'utc')
            x = redos[clock.week(t)][clock.day(t)]
            x['corrected'] += wrong or 0
            x['messages'] += total or 0
        except (ValueError, TypeError, OverflowError):
            continue
    starts = collections.defaultdict(list)    # what a new chat of yours read on its first step
    for _, t, _, kind, n in extra['floors']:
        if kind == 'new chat':
            starts[clock.week(t)].append((clock.day(t), 0, n / 1e3))
    steps = collections.defaultdict(list)     # what each model call read
    for _, t, n, chat, _, _ in extra['reads']:
        steps[clock.week(t)].append((chat, 0, n / 1e3))
    grades = dict(db.execute('SELECT key, grade FROM grade'))
    out, before = {}, None
    for week in sorted(cells):
        x, sums = list(cells[week].values()), collections.Counter()
        for c in x:
            sums.update(c)
        if not sums['calls']:
            continue
        m = out[week] = {k: (v, None, None, sums['calls'], '') for k, v in (
            ('prompts', sums['prompts']), ('calls', sums['calls']), ('days', len({d for (_, d), c in cells[week].items() if c['calls']})),
            ('helper_jobs', sums['helpers']), ('records', sums['calls'] + sums['prompts']),
            ('tokens_raw', sums['raw'] / 1e6), ('tokens_standard', sums['std'] / 1e6))}
        for kind in ('model', 'version'):
            found = {k[1]: v for k, v in sums.items() if isinstance(k, tuple) and k[0] == kind}
            for name, v in found.items():
                m[f'{kind}:{name}'] = (100 * v / sum(found.values()), None, None, sums['calls'], '')
        priced = prices and sums['unpriced'] <= 0.01 * sums['raw']
        if priced:
            m['cost_usd'] = (sums['usd'], None, None, sums['calls'], '')
        if sums['prompts'] < conf['min_prompts']:
            continue
        rows, found = prompts[week], {}
        for name, (_, _, top, bottom, scale, events) in RATIOS.items():
            found[name] = ratio(x, top, bottom, scale, events, stretch)
        for name, value in (('typical_prompt', lambda p: p['std'] / 1e3), ('typical_steps', lambda p: p['steps']),
                            ('typical_step', lambda p: p['std'] / 1e3 / p['steps'])) + ((('cost_typical_prompt', lambda p: p['usd']),) if priced else ()):
            found[name] = typical([(p['chat'], group_of(p['words']), value(p)) for p in rows], mix, stretch)
        found['minutes_to_answer'] = typical(minutes[week], [1], stretch)
        found['graded_prompt'] = graded(rows, grades, db, stretch)
        found['card_setup'] = typical(starts[week], [1], stretch)
        if not found['card_setup'] and starts[week]:      # one to four new chats: worth showing, not worth judging
            m['card_setup_few'] = (statistics.geometric_mean(n for _, _, n in starts[week]), None, None, len(starts[week]), '')
        found['card_weight'] = typical(steps[week], [1], stretch)
        found['card_redos'] = ratio(list(redos[week].values()), 'corrected', 'messages', 100, True, stretch) if week in redos else None
        dear = sorted((p['std'] for p in rows), reverse=True)
        big = max(round(len(dear) / 20), 1)
        m['big_job_share'] = (100 * sum(dear[:big]) / sum(dear), None, None, big, '') if sum(dear) else (0, None, None, big, '')
        m.update({k: (*v, '') for k, v in found.items() if v})
        if before:
            m.update(tool_changes(out[before], m, before))
        before = week
    return out, prompts, extra


def tool_changes(old, new, since):
    """What changed in the tool itself since the last week with figures: models used and the main version."""
    part = lambda m, kind: {k[len(kind) + 1:]: v[0] for k, v in m.items() if k.startswith(kind + ':')}
    a, b = part(old, 'model'), part(new, 'model')
    moves = sorted(((b.get(k, 0) - a.get(k, 0), k) for k in {*a, *b}), key=lambda x: (-abs(x[0]), x[1]))
    main = [max(sorted(part(m, 'version').items()), key=lambda kv: kv[1])[0] for m in (old, new)]
    n = new['calls'][0]
    return {'model_shift': (sum(abs(d) for d, _ in moves) / 2, None, None, n, ', '.join(f'{k} {d:+.0f}' for d, k in moves[:3])),
            'version_changed': (int(main[0] != main[1]), None, None, n, f'{main[0]} to {main[1]}')}


def store(db, conf, weeks, prompts, extra):
    """A closed week is rewritten only from at least as many records as the stored one had, so it outlives the deletion of old chats."""
    marks = [conf['week_start_day'].lower(), int(conf['week_start_hour']), conf['timezone']]
    old = setting(db, 'week')
    if old and old != marks:
        raise Trouble(f'this data folder was made with weeks from {old[0]} {old[1]}:00 ({old[2] or "local time"}). '
                      'Weeks that start at another moment cannot be mixed with them: use a new folder (--data).')
    setting(db, 'week', marks)
    now, done = time.time(), collections.Counter()
    for week, m in weeks.items():
        row = db.execute("SELECT value FROM week_value WHERE week_start=? AND measure='records'", (week,)).fetchone()
        if row and m['records'][0] < row[0]:
            done['kept'] += 1
            continue
        done['written'] += 1
        db.execute('DELETE FROM week_value WHERE week_start=?', (week,))
        db.executemany('INSERT INTO week_value VALUES (?,?,?,?,?,?,?,?,?)', [(week, k, *v, VERSION, now) for k, v in m.items()])
        db.execute('DELETE FROM prompt WHERE week_start=?', (week,))
        db.executemany('INSERT OR REPLACE INTO prompt VALUES (?,?,?,?,?,?,?,?,?,?,?)', [
            (p['key'], week, p['at'], p['chat'], p['words'], p['std'], p['steps'], p['raw'], p['usd'], p['folder'], p['main']) for p in prompts[week]])
        db.execute('DELETE FROM message_label WHERE week_start=?', (week,))
        db.executemany('INSERT INTO message_label VALUES (?,?,?,?)', [r for r in extra['labels'] if r[0] == week])
    db.executemany('INSERT OR REPLACE INTO floor VALUES (?,?,?,?,?)', extra['floors'])
    db.executemany('INSERT OR REPLACE INTO part VALUES (?,?,?,?,?)', extra['parts'])
    db.executemany('INSERT OR REPLACE INTO step_read VALUES (?,?,?)', [r[:3] for r in extra['reads']])
    db.executemany('INSERT OR REPLACE INTO step_tool VALUES (?,?,?,?)', [(r[0], r[1], *r[4:6]) for r in extra['reads']])
    db.commit()
    return done


def load(db):
    weeks = collections.defaultdict(dict)
    for week, k, *v in db.execute('SELECT week_start, measure, value, low, high, n, note FROM week_value ORDER BY week_start'):
        weeks[week][k] = tuple(v)
    return dict(weeks)


def changes_of(db, conf, clock):
    """Your own recorded changes, from the "change" command and from the optional source: [(time, label)]."""
    found = [(t, label) for t, label in db.execute('SELECT at, label FROM own_change')]
    for r in source(conf, 'changes', ('time', 'label')) or []:
        try:
            found.append((clock.parse(r['time'], conf['sources']['changes'].get('time_without_zone', 'utc')), str(r['label'])))
        except (ValueError, TypeError):
            print(f'note: a change was left out, its time could not be read: {r["time"]!r}')
    return sorted(found)
