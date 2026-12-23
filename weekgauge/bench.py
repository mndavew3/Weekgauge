"""Optional: six small fixed jobs, the same every time, passed or failed by code. Off until you run it; it uses your tokens.

Each job runs "claude -p" in a new temporary folder with your normal settings, so it measures your setup as it is: your CLAUDE.md, hooks
and plugins all take part, and your hooks really run. MCP servers and the browser link are left off, because they could give Claude a command
line or the web. Claude may only read, search and write files there; it gets no shell and no web tool.
That folder is not a sealed sandbox. One job's checker runs the small Python file Claude repaired."""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from .grade import claude
from .config import Trouble

END = ' Work only inside the current folder.'
REPLY = ' End your reply with one line: ANSWER: followed by '


def put(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding='utf-8')


def get(root, name):
    return (root / name).read_text(encoding='utf-8', errors='replace') if (root / name).is_file() else ''


def answer(root):
    return get(root, 'answer.txt').strip().strip('`"\'').replace('\\', '/')


class Find:
    ask = 'Which file defines the function settle_ledger? ' + REPLY + 'its path, relative to this folder.'

    def build(self, root):
        rng = random.Random(1)
        for n in range(40):
            put(root, {f'part{n % 5}/mod{n:02d}.py': ''.join(f'def job_{n}_{k}(x):\n    # settle_ledger is called elsewhere\n    return x + {rng.randint(1, 99)}\n\n' for k in range(6))})
        put(root, {'part3/mod23.py': get(root, 'part3/mod23.py') + 'def settle_ledger(rows):\n    return sum(rows)\n'})

    def solve(self, root):
        put(root, {'answer.txt': 'part3/mod23.py\n'})

    def passed(self, root):
        return answer(root).endswith('part3/mod23.py')


class Fix:
    ask = 'The function middle in stats.py gives wrong results for lists with an even number of items; it should return the median. Fix it. Keep its name.'
    right = 'def middle(values):\n    v = sorted(values)\n    n = len(v)\n    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2\n'

    def build(self, root):
        put(root, {'stats.py': 'def middle(values):\n    v = sorted(values)\n    return v[len(v) // 2]\n'})

    def solve(self, root):
        put(root, {'stats.py': self.right})

    def passed(self, root):
        test = 'import sys; sys.path.insert(0, sys.argv[1]); import stats as s; assert s.__file__.startswith(sys.argv[1]); assert s.middle([4,1,3,2])==2.5 and s.middle([3,1,2])==2 and s.middle([10,20])==15'
        try:
            return subprocess.run([sys.executable, '-I', '-B', '-c', test, str(root)], capture_output=True, timeout=30).returncode == 0
        except subprocess.TimeoutExpired:
            return False


class Rename:
    ask = 'Rename the function old_total to grand_total everywhere in the Python files here, calls included. Do not change old_total_tax.'

    def build(self, root):
        put(root, {f'm{n}.py': ('def old_total(x):\n    return x\n' if n == 0 else 'from m0 import old_total\n\n') + f'\n\ndef use{n}(x):\n    old_total_tax = {n}\n    return old_total(x) + old_total_tax\n' for n in range(6)})

    def solve(self, root):
        for p in root.glob('*.py'):
            p.write_text(re.sub(r'\bold_total\b', 'grand_total', p.read_text(encoding='utf-8')), encoding='utf-8')

    def passed(self, root):
        text = ''.join(get(root, f'm{n}.py') for n in range(6))
        return not re.search(r'\bold_total\b', text) and len(re.findall(r'\bgrand_total\b', text)) == 12 and len(re.findall(r'\bold_total_tax\b', text)) == 12


class Count:
    ask = 'How many lines in app.log are ERROR lines from the service named mailer? ' + REPLY + 'the number.'

    def build(self, root):
        rng, self.n, lines = random.Random(2), 0, []
        for n in range(600):
            level, name = rng.choice(('INFO', 'WARN', 'ERROR')), rng.choice(('mailer', 'mailer-test', 'store', 'login'))
            self.n += (level, name) == ('ERROR', 'mailer')
            lines.append(f'line {n:04d} {level} [{name}] request took {rng.randint(1, 900)} ms\n')
        put(root, {'app.log': ''.join(lines)})

    def solve(self, root):
        put(root, {'answer.txt': str(self.n)})

    def passed(self, root):
        return answer(root) == str(self.n)


class Absent:
    ask = 'What value is the setting retry_budget given in this project? ' + REPLY + 'the value, or the word absent if it is not set anywhere.'

    def build(self, root):
        put(root, {f'conf/part{n}.ini': f'[part{n}]\nretry_limit = {n}\nbudget_total = {n * 7}\n' for n in range(12)})

    def solve(self, root):
        put(root, {'answer.txt': 'absent\n'})

    def passed(self, root):
        return answer(root).lower().rstrip('.') == 'absent'


class Differ:
    ask = 'Which keys have different values in left.json and right.json? ' + REPLY + 'their names, sorted, with commas between them.'

    def build(self, root):
        left = {f'key_{n:03d}': n * 3 for n in range(90)}
        put(root, {'left.json': json.dumps(left, indent=1), 'right.json': json.dumps({**left, 'key_017': 1, 'key_044': 2, 'key_081': 5}, indent=1)})

    def solve(self, root):
        put(root, {'answer.txt': 'key_017\nkey_044\nkey_081\n'})

    def passed(self, root):
        return re.split(r'[,\s]+', answer(root)) == ['key_017', 'key_044', 'key_081']


TASKS = {'find': Find, 'fix': Fix, 'rename': Rename, 'count': Count, 'absent': Absent, 'differ': Differ}


def selftest():
    """Every checker must refuse the untouched folder and accept the right answer. Uses no tokens."""
    for name, make in TASKS.items():
        with tempfile.TemporaryDirectory() as d:
            root, task = Path(d).resolve(), make()
            task.build(root)
            if task.passed(root):
                raise Trouble(f'{name}: passed without any work')
            task.solve(root)
            if not task.passed(root):
                raise Trouble(f'{name}: the right answer was refused')
    return len(TASKS)


def command(model):
    """The claude command each job runs. --tools limits only the built-in tools, so MCP servers and the browser are switched off apart."""
    return [claude(), '-p', '--model', model, '--output-format', 'json', '--permission-mode', 'acceptEdits', '--max-budget-usd', '1',
            '--strict-mcp-config', '--no-chrome', '--tools', 'Read,Edit,Write,Glob,Grep']


def one(name, model, weights):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as d:
        root, task = Path(d).resolve(), TASKS[name]()
        task.build(root)
        try:
            r = subprocess.run(command(model), input=task.ask + END, cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=600)
            got = json.loads(r.stdout)
        except subprocess.TimeoutExpired:
            raise Trouble(f'{name}: no answer within ten minutes; the run was stopped and not stored')
        except ValueError:
            raise Trouble(f'{name}: claude gave no result: {(r.stderr or r.stdout)[:200]}')
        found = re.findall(r'(?m)^\W*ANSWER\W*[:=]\W*(.+?)\W*$', str(got.get('result') or ''))
        if found:
            put(root, {'answer.txt': found[-1]})
        used = list((got.get('modelUsage') or {}).values())
        if not used:
            raise Trouble(f'{name}: claude reported no token use; the run was not stored')
        total = {k: sum(u.get(f) or 0 for u in used) for k, f in (('input', 'inputTokens'), ('cache_write', 'cacheCreationInputTokens'),
                                                                  ('cache_read', 'cacheReadInputTokens'), ('output', 'outputTokens'))}
        hour = min((((got.get('usage') or {}).get('cache_creation') or {}).get('ephemeral_1h_input_tokens') or 0), total['cache_write'])
        std = sum(weights[k] * v for k, v in total.items()) + hour * (weights['cache_write_1h'] - weights['cache_write'])
        return dict(task=name, passed=int(task.passed(root)), tokens=sum(total.values()), std=std, steps=got.get('num_turns') or 0, usd=got.get('total_cost_usd'))


def run(db, conf, model, only=None):
    version = subprocess.run([claude(), '--version'], capture_output=True, text=True, timeout=60).stdout.split(' ')[0].strip()
    run_id, rows = uuid.uuid4().hex[:8], []
    for name in [only] if only else TASKS:
        rows.append(one(name, model, conf['weights']))
        print(f'{name:<8}{"passed" if rows[-1]["passed"] else "FAILED"}  {rows[-1]["tokens"]:>10,.0f} raw tokens  {rows[-1]["steps"]} steps', flush=True)
    if only:
        return print('a single job is a trial and is not stored')
    db.executemany('INSERT INTO bench VALUES (?,?,?,?,?,?,?,?,?,?)', [(run_id, time.time(), model, version, *(r[k] for k in ('task', 'passed', 'tokens', 'std', 'steps', 'usd'))) for r in rows])
    db.commit()


def runs(db, clock):
    return [dict(day=clock.day(at), model=model, version=version, tasks=n, passed=p, std=std, steps=steps, tokens=tokens) for at, model, version, n, p, std, steps, tokens in
            db.execute('SELECT MIN(at), model, version, COUNT(*), SUM(passed), SUM(std), SUM(steps), SUM(tokens) FROM bench GROUP BY run ORDER BY 1')]
