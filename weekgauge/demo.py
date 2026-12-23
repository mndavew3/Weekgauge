"""Makes up chat records in Claude Code's format, so that everything can be tried and tested without anyone's private data.

Planted: from week 7 on, each step carries 45% less conversation (an improvement); from week 11 on, each prompt sets off 1.9 times as many
steps (a regression). Nothing else changes, whatever the record of changes says."""
import csv
import datetime
import json
import random
import time
import uuid
from pathlib import Path

WEEKS, BETTER_FROM, WORSE_FROM, IDLE = 14, 6, 10, 8
WORD = ('please', 'check', 'the', 'table', 'and', 'then', 'update', 'list', 'with', 'new', 'rows', 'for', 'each', 'page', 'so', 'it', 'reads', 'well')


def make(out, clock, planted=True, seed=7):
    """Writes projects/, changes.csv and returns the first day of each week. The last week is the one before the present week."""
    rng, out = random.Random(seed), Path(out)
    last = datetime.date.fromisoformat(clock.week(time.time())) - datetime.timedelta(days=7)
    starts = [last - datetime.timedelta(days=7 * (WEEKS - 1 - n)) for n in range(WEEKS)]
    ident = lambda: str(uuid.UUID(int=rng.getrandbits(128)))
    for w, start in enumerate(starts):
        thin = 0.55 if planted and w >= BETTER_FROM else 1
        many = 1.9 if planted and w >= WORSE_FROM else 1
        for day in range(1, 7):
            for n in range(4):
                chat(out / 'projects' / 'demo-project', ident(), datetime.datetime.combine(start + datetime.timedelta(days=day), datetime.time(9 + rng.randrange(8), rng.randrange(60))),
                     rng, ident, thin, many, clock, 'notes' if n == 3 else 'shop')
    with open(out / 'changes.csv', 'w', encoding='utf-8', newline='') as handle:
        rows = csv.writer(handle)
        rows.writerow(['date', 'what'])
        for w, label in ((BETTER_FROM, 'shortened the instructions file'), (IDLE, 'renamed two commands'), (WORSE_FROM, 'added a review step to every job')):
            rows.writerow([starts[w].isoformat() + f'T{clock.hour:02d}:00:00', label])
    return [s.isoformat() for s in starts]


def chat(folder, session, at, rng, ident, thin, many, clock, where):
    folder.mkdir(parents=True, exist_ok=True)
    now = at.replace(tzinfo=clock.zone).timestamp()
    floor = 16000 if where == 'notes' else 26000
    lines, helpers, context = [], [], floor

    def row(kind, **more):
        stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
        return dict(type=kind, timestamp=stamp, sessionId=session, uuid=ident(), entrypoint='cli', cwd='/demo/' + where, version='1.0.0', **more)

    def step(tool, context, name='demo-model'):
        use = dict(input_tokens=rng.randint(2, 20), cache_creation_input_tokens=rng.randint(300, 2500), cache_read_input_tokens=int(context * thin), output_tokens=rng.randint(80, 900))
        block = [dict(type='text', text='Done.')] if tool is None else [dict(type='tool_use', id='t' + ident(), name=tool[0], input=tool[1])]
        return dict(message=dict(id='m' + ident(), model=name, role='assistant', content=block, usage=use))

    lines.append(row('attachment', attachment=dict(type='skill_listing', content='x' * int((48000 if where == 'shop' else 8000) * (thin if thin == 1 else .2)))))
    lines.append(row('attachment', attachment=dict(type='instructions', content='x' * 16000)))
    for _ in range(rng.randint(7, 11)):
        if context > 70000:
            now += 60
            lines.append(row('system', subtype='compact_boundary'))
            context = floor + 5000
        now += rng.randint(60, 900)
        length = rng.choice((2, 2, 7, 9, 20, 25, 28, 50, 70, 120))
        lines.append(row('user', origin=dict(kind='human'), message=dict(role='user', content=' '.join(rng.choice(WORD) for _ in range(length)))))
        steps = max(1, round(rng.lognormvariate(1.1 + 0.12 * min(length, 80) ** .5, .7) * many))
        for n in range(steps):
            now += rng.randint(3, 25)
            context += rng.randint(300, 1800) / many
            tool = None if n == steps - 1 else rng.choice((('Bash', dict(command='ls')), ('Read', dict(file_path=f'/demo/file{rng.randrange(60)}.txt')), ('Edit', dict(file_path=f'/demo/file{rng.randrange(60)}.txt'))))
            if tool and rng.random() < .02 / many:
                tool = ('Agent', dict(description=f'look through part {rng.choice(WORD)} {rng.choice(WORD)}', subagent_type='general-purpose'))
            made = step(tool, context)
            lines.append(row('assistant', **made))
            if rng.random() < .3:     # the program often writes one step on two lines
                lines.append(row('assistant', **made))
            if tool:
                bad = rng.random() < .03
                lines.append(row('user', message=dict(role='user', content=[dict(type='tool_result', tool_use_id=made['message']['content'][0]['id'], is_error=bad, content='error' if bad else 'ok')])))
                if tool[0] == 'Agent' and not bad:
                    part = []
                    for _ in range(rng.randint(3, 9)):
                        now += rng.randint(2, 9)
                        part.append(row('assistant', isSidechain=True, **step(('Bash', dict(command='ls')), 15000)))
                    helpers.append(part)
        if rng.random() < .03:
            lines.append(row('user', message=dict(role='user', content='[Request interrupted by user]')))
    write = lambda path, rows: path.write_text(''.join(json.dumps(r, separators=(',', ':')) + '\n' for r in rows), encoding='utf-8')
    write(folder / f'{session}.jsonl', lines)
    for part in helpers:
        (folder / session / 'subagents').mkdir(parents=True, exist_ok=True)
        write(folder / session / 'subagents' / f'agent-{ident()[:12]}.jsonl', part)
