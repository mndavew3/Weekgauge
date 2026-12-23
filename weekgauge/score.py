"""The Weekgauge Score, version 1: the fixed jobs of jobs.py run with your setup and with plain Claude Code. Optional; it uses your tokens.

Both use the same jobs, the same model, the same Claude Code and your own sign-in. The plain run switches off everything you added:
settings, CLAUDE.md and rules, hooks, plugins, your own skills and helpers, MCP servers and automatic memory.

Each job is one new chat. It opens with one short message that is not counted, so that the setup is already in Claude's cache when the
job arrives, as it is for every message after the first in a chat of your own."""
import hashlib
import inspect
import json
import math
import shutil
import statistics
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from . import floor, jobs
from .config import DEFAULTS, Trouble
from .grade import claude

# Claude Code as it comes: its own instructions, tools and skills stay; the switches are the ones "floor" uses
PLAIN = {**floor.BARE, 'system': None, 'tools': True, 'skills': True}
TOOLS = 'Read,Edit,Write,Glob,Grep'    # all a job gets, both ways: no shell, no web
END = ' Work only inside the current folder.'
OPENING = 'Reply with the one word OK.'
BUDGET = 3      # dollars: Claude Code's own stop for one chat that runs away
MINUTES = 10    # and ours
ROUNDS = 2      # every job both ways at least this often; the setups take turns going first
DEFAULT_ROUNDS = 3
WARM = 'warm'   # how the opening message is stored: its tokens are counted as used, never scored
COUNTS = (('input', 'inputTokens'), ('cache_write', 'cacheCreationInputTokens'), ('cache_read', 'cacheReadInputTokens'), ('output', 'outputTokens'))


def jobs_version():
    """Changes when a job's question, files or checker, or what every job is told, changes, so that scores from different job sets are not mixed up."""
    seen = hashlib.sha256((TOOLS + END + OPENING + inspect.getsource(jobs)).encode())
    for name, make in jobs.TASKS.items():
        with tempfile.TemporaryDirectory() as d:
            root, task = Path(d).resolve(), make()
            task.build(root)
            for p in sorted(root.rglob('*'), key=lambda p: p.relative_to(root).as_posix()):
                if p.is_file():
                    seen.update((name + p.relative_to(root).as_posix() + p.read_text(encoding='utf-8')).encode())
    return seen.hexdigest()[:12]


def selftest():
    """Every checker must refuse the untouched folder and accept the right answer. Uses no tokens."""
    for name, make in jobs.TASKS.items():
        with tempfile.TemporaryDirectory() as d:
            root, task = Path(d).resolve(), make()
            task.build(root)
            if task.passed(root):
                raise Trouble(f'{name}: passed without any work')
            task.solve(root)
            if not task.passed(root):
                raise Trouble(f'{name}: the right answer was refused')
    return len(jobs.TASKS)


def one_round(rows):
    """rows of (setup, task, passed, standard tokens) for every job both ways -> the score, or None when plain Claude Code passed nothing.
    100 x geometric mean over jobs of (plain tokens / your tokens) x (your jobs passed / plain jobs passed)."""
    by = {(setup, task): (passed, std) for setup, task, passed, std in rows}
    tasks = sorted({task for _, task in by})
    passed = {setup: sum(by[setup, t][0] for t in tasks) for setup in ('yours', 'plain')}
    if not passed['plain']:
        return None
    return 100 * math.exp(statistics.fmean(math.log(by['plain', t][1] / by['yours', t][1]) for t in tasks)) * passed['yours'] / passed['plain']


def latest(db):
    """The newest run with at least two whole rounds, or None. The score is the middle round; low and high are the spread.
    "earlier" holds (moment, score, model) of older whole runs on the same jobs, newest first."""
    found = None
    for run_id, at in db.execute('SELECT run, MIN(at) FROM score GROUP BY run ORDER BY MIN(at) DESC').fetchall():
        rounds, used = {}, 0
        for r in db.execute('SELECT round, setup, task, passed, std, tokens, model, version, jobs, job_count FROM score WHERE run=?', (run_id,)):
            used += r[5]
            if r[2] != WARM:
                rounds.setdefault(r[0], []).append(r)
        whole = [rows for rows in rounds.values() if len(rows) == 2 * rows[0][9]]
        if len(whole) < ROUNDS:
            continue
        every = [r for rows in whole for r in rows]
        scores = [s for s in (one_round([r[1:5] for r in rows]) for rows in whole) if s is not None]
        count = lambda setup: (sum(r[3] for r in every if r[1] == setup), sum(r[1] == setup for r in every))
        one = dict(score=statistics.median(scores) if scores else None, low=min(scores, default=None), high=max(scores, default=None), model=every[0][6],
                    version=every[0][7], jobs=every[0][8], job_count=every[0][9], rounds=len(whole), yours=count('yours'), plain=count('plain'), tokens=used)
        if found is None:
            found = dict(one, at=at, earlier=[])
        elif one['jobs'] == found['jobs'] and one['score'] is not None:
            found['earlier'].append((at, one['score'], one['model']))
    return found


def chat(command, asks, cwd, env):
    """One chat with several messages, each sent after the answer to the one before. Returns Claude Code's result line for each."""
    results = []
    with tempfile.TemporaryFile('w+', encoding='utf-8') as errors:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True, encoding='utf-8', errors='replace')
        timer = threading.Timer(MINUTES * 60, process.kill)
        timer.start()
        try:
            for ask in asks:
                process.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': ask}}) + '\n')
                process.stdin.flush()
                for line in process.stdout:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get('type') == 'result':
                        results.append(d)
                        break
                else:
                    break
            process.stdin.close()
            process.wait()
        except OSError:    # claude went away while we were writing to it
            process.kill()
        finally:
            timer.cancel()
            process.stdout.close()
        if len(results) < len(asks):
            errors.seek(0)
            raise Trouble(f'claude did not finish the chat (ten minutes at most); this round is not scored. {errors.read()[-200:]}')
    return results


def figures(before, after):
    """What the messages between two result lines used. Claude Code counts a chat's tokens from its start, so the difference is taken."""
    def total(result, key):
        return sum(u.get(key) or 0 for u in (result.get('modelUsage') or {}).values()) if result else 0

    if not after.get('modelUsage'):
        raise Trouble('claude reported no token use; this round is not scored')
    used = {name: total(after, key) - total(before, key) for name, key in COUNTS}
    hour = min(((after.get('usage') or {}).get('cache_creation') or {}).get('ephemeral_1h_input_tokens') or 0, used['cache_write'])
    weights = DEFAULTS['weights']    # the same for everybody, whatever your settings say
    main = max(after['modelUsage'], key=lambda m: sum(after['modelUsage'][m].get(k) or 0 for _, k in COUNTS))
    return dict(tokens=sum(used.values()), std=sum(weights[k] * v for k, v in used.items()) + hour * (weights['cache_write_1h'] - weights['cache_write']),
                steps=after.get('num_turns') or 0, usd=(after.get('total_cost_usd') or 0) - ((before or {}).get('total_cost_usd') or 0),
                model=main, ended=after.get('subtype') or '', session=after.get('session_id'))


def call(name, setup, model, folder):
    """One job as one chat, with your setup or plain: (the opening message, the job). MCP servers are off both ways: a job gets no tool beyond reading and writing files."""
    if setup == 'plain':
        flags, env = floor.switches(PLAIN)
    else:
        flags, env = ['--strict-mcp-config'], None
    command = [claude(), '-p', '--model', model, '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--permission-mode', 'acceptEdits', '--no-chrome',
               '--max-budget-usd', str(BUDGET), '--tools', TOOLS, *flags]
    root, task = Path(folder).resolve() / 'job', jobs.TASKS[name]()    # the same path every time, so that Claude's cache can be reused
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    task.build(root)
    first, second = chat(command, (OPENING, task.ask + END), root, env)
    if 'error_max_budget_usd' in (first.get('subtype'), second.get('subtype')):
        raise Trouble(f'{name} ({setup}): stopped by the ${BUDGET} limit for one chat; this round is not scored')
    return dict(figures(None, first), passed=1), dict(figures(first, second), passed=int(task.passed(root)))


def plan(rounds, names):
    """[(round, setup, job)] in the order they run: the setups take turns going first."""
    return [(n, setup, name) for n in range(1, rounds + 1) for setup in (('yours', 'plain') if n % 2 else ('plain', 'yours')) for name in names]


def version_of_claude():
    return subprocess.run([claude(), '--version'], capture_output=True, text=True, timeout=60).stdout.split(' ')[0].strip()


def store(db, run_id, version, jobs_id, job_count, n, setup, name, r, at=None):
    db.execute('INSERT INTO score VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (run_id, at or time.time(), r['model'], version, jobs_id, job_count, n, setup, name,
                                                                          r['passed'], r['tokens'], r['std'], r['steps'], r['usd']))
    db.commit()


def run(db, model, rounds=DEFAULT_ROUNDS, only=None):
    if rounds < ROUNDS and not only:
        raise Trouble(f'--rounds must be {ROUNDS} or more')
    names = [only] if only else list(jobs.TASKS)
    version, jobs_id, run_id, spent = version_of_claude(), jobs_version(), uuid.uuid4().hex[:8], 0
    with tempfile.TemporaryDirectory(prefix='weekgauge-score-') as folder:
        for n, setup, name in plan(1 if only else rounds, names):
            opening, r = call(name, setup, model, folder)
            spent += opening['tokens'] + r['tokens']
            word = 'passed' if r['passed'] else 'FAILED'
            print(f'round {n}  {name:<9}{setup:<7}{word:<8}{r["std"]:>9,.0f} standard tokens  {opening["tokens"] + r["tokens"]:>10,.0f} raw with the opening message', flush=True)
            if not only:
                store(db, run_id, version, jobs_id, len(names), n, setup, WARM, opening)
                store(db, run_id, version, jobs_id, len(names), n, setup, name, r)
    print(f'{spent:,} raw tokens used')
    if only:
        print('a single job is a trial and is not stored')


def said(result):
    """The stored score in two lines of text."""
    if not result:
        return 'No score yet. "score --model MODEL" runs every job with your setup and with plain Claude Code; it uses your tokens.'
    score = ('cannot be scored: plain Claude Code passed no job' if result['score'] is None else
             f'{result["score"]:.0f}  (rounds from {result["low"]:.0f} to {result["high"]:.0f}; plain Claude Code = 100, higher is better)')
    return (f'Weekgauge Score v1: {score}\njobs passed: yours {result["yours"][0]} of {result["yours"][1]}, plain {result["plain"][0]} of {result["plain"][1]}; model {result["model"]}; '
            f'Claude Code {result["version"]}; job set {result["jobs"]}; rounds {result["rounds"]}; {result["tokens"]:,.0f} raw tokens')
