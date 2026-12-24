"""The command line: python3 -m weekgauge <command>. Run it with --help for the list."""
import argparse
import csv
import json
import math
import statistics
import sys
import time
import webbrowser
from contextlib import closing
from pathlib import Path

from . import bench, card, demo, floor, grade, jobs, judge, page, score, share
from .config import DAYS, DEFAULTS, Clock, Trouble, data_folder, load as load_config, records_folder
from .measure import JUDGED, TOTALS, WORDS, Z90, changes_of, compute, connect, group_of, load, setting, store, typical


def show(weeks, conf, count, running):
    full = [w for w in sorted(weeks) if 'typical_prompt' in weeks[w]][-count:]
    if not full:
        print(f'No week has enough prompts for figures yet: {conf["min_prompts"]} or more, with at least 5 of each usual length.')
        return
    print(f'{"week from":<70}' + ''.join(f'{w[5:] + ("*" if w == running else ""):>10}' for w in full))
    for k in JUDGED + tuple(TOTALS):
        if k == 'records' or not any(k in weeks[w] for w in full):
            continue
        print(f'{WORDS[k][:69]:<70}' + ''.join(f'{page.number(weeks[w][k][0]) if k in weeks[w] else "-":>10}' for w in full))
    print()
    for w in full:
        print(f'{w}{" (so far)" if w == running else ""}: {": ".join(judge.verdict(weeks, w, conf, running))}')
        if judge.tool_note(weeks[w]):
            print(f'            Claude Code changed: {judge.tool_note(weeks[w])}')
    missing = [WORDS[k] for k in JUDGED if not any(k in weeks[w] for w in full)]
    if missing:
        print('\nNot available: ' + '; '.join(missing))


def one(weeks, conf, week):
    if week not in weeks:
        raise Trouble(f'no records for the week from {week}')
    print(f'Week from {week}\n{": ".join(judge.verdict(weeks, week, conf, Clock(conf).week(time.time())))}.')
    if judge.tool_note(weeks[week]):
        print(f'Claude Code changed: {judge.tool_note(weeks[week])}')
    print()
    for k in JUDGED:
        v, (what, percent) = weeks[week].get(k), judge.state(weeks, week, k, conf)
        text = f'{page.number(v[0]):>10}  ({page.number(v[1])} to {page.number(v[2])})' if v else f'{"-":>10}'
        print(f'  {WORDS[k]:<76}{text:<34} {judge.WORD[what]} {page.signed(percent)}')


def check(db, conf, mix, save):
    """Splits each week into halves that ought to be equal, and sees whether the ranges are honest about it."""
    gaps, weeks, clock = [], {}, Clock(conf)
    for week, at, chat, words, std in db.execute('SELECT week_start, at, chat, words, std FROM prompt'):
        weeks.setdefault(week, []).append((clock.day(at), chat, group_of(words), std))
    for week, rows in sorted(weeks.items()):
        days = sorted({r[0] for r in rows})
        for half in (days[::2], days[:len(days) // 2]):
            a, b = (typical([r[1:] for r in rows if (r[0] in half) == side], mix, 1) for side in (True, False))
            if a and b:
                gaps.append(math.log(a[0] / b[0]) / math.hypot(*(math.log(v[2] / v[1]) / 2 / Z90 for v in (a, b))))
    if len(gaps) < 8:
        raise Trouble(f'only {len(gaps)} comparisons are possible yet; at least 8 are needed (about four busy weeks)')
    right = max(1.0, round(math.sqrt(statistics.fmean(g * g for g in gaps)), 2))
    print(f'{len(gaps)} pairs of halves. The gaps between them ask for a "stretch" of {right}; the setting is {conf["stretch"]}.')
    if save:
        path = save / 'config.json'
        given = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        path.write_text(json.dumps({**given, 'stretch': right}, indent=2) + '\n', encoding='utf-8')
        print(f'saved in {path}; the next update uses it')


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    ap = argparse.ArgumentParser(prog='weekgauge', description='What one prompt sets off in Claude Code, week by week. Reads the chat records on this computer. Only grade, floor, bench run and score use the network, through your own claude command.')
    ap.add_argument('--data', metavar='FOLDER', help='where Weekgauge keeps its own files (default: $WEEKGAUGE_DATA, else .weekgauge in your home folder)')
    ap.add_argument('--records', metavar='FOLDER', help='the "projects" folder of Claude Code (default: found automatically)')
    sub = ap.add_subparsers(dest='command', metavar='command', required=True)
    p = sub.add_parser('init', help='write a config file you can edit')
    p.add_argument('--week-start', choices=DAYS, default='monday')
    p.add_argument('--hour', type=int, default=0)
    p.add_argument('--timezone')
    p = sub.add_parser('update', help='read the records and store the weekly figures; run it at least once a month')
    p.add_argument('--page', action='store_true', help='also write the page')
    p = sub.add_parser('weeks', help='the stored weeks side by side')
    p.add_argument('-n', type=int, default=6)
    p = sub.add_parser('week', help='one week in full')
    p.add_argument('day', metavar='YYYY-MM-DD')
    p = sub.add_parser('page', help='write the page with the graphs')
    p.add_argument('--out', metavar='FILE')
    p.add_argument('--weeks', type=int, default=12)
    p.add_argument('--open', action='store_true')
    p = sub.add_parser('change', help='record a change you made, to see a before and after')
    p.add_argument('label')
    p.add_argument('--at', metavar='YYYY-MM-DD[THH:MM]', help='local time (default: this moment)')
    p = sub.add_parser('export', help='every stored figure as CSV')
    p.add_argument('file')
    p = sub.add_parser('check', help='test whether the ranges hold up on your own weeks')
    p.add_argument('--save', action='store_true')
    p = sub.add_parser('grade', help='OPTIONAL: ask Claude how difficult some of your prompts were (sends their text, uses your tokens)')
    p.add_argument('--model', required=True)
    p.add_argument('--weeks', type=int, default=6)
    p.add_argument('--per-week', type=int, default=60)
    p = sub.add_parser('bench', help='OPTIONAL: run the same six small jobs each time and check the answers (uses your tokens)')
    p.add_argument('what', choices=('selftest', 'run', 'report'))
    p.add_argument('--model')
    p.add_argument('--only', choices=tuple(bench.TASKS))
    p = sub.add_parser('floor', help='OPTIONAL: measure what each part of your setup costs at every step (uses your tokens)')
    p.add_argument('--model', required=True)
    p.add_argument('--folder', default='.', help='the folder to start Claude Code in (default: this one)')
    p = sub.add_parser('score', help='OPTIONAL: the Weekgauge Score, three fixed jobs with your setup and with plain Claude Code (--model runs it and uses your tokens)')
    p.add_argument('--model', help='run the score with this model; without it, show the stored score')
    p.add_argument('--rounds', type=int, default=score.DEFAULT_ROUNDS, help='how often to run every job both ways (default: %(default)s; at least 2)')
    p.add_argument('--only', choices=tuple(jobs.TASKS), help='one job both ways, as a trial that is not stored')
    p = sub.add_parser('demo', help='make up records and a config in a folder, to try everything without private data')
    p.add_argument('folder')
    for name in ('update', 'weeks', 'week', 'page', 'export'):
        sub.choices[name].add_argument('--share', action='store_true', help='leave out everything private: folders become "project A", your change labels become "change 1"')
    args = ap.parse_args()

    if args.command == 'demo':
        out = Path(args.folder).expanduser().resolve()
        if out.exists() and any(out.iterdir()):
            raise Trouble(f'{out} is not empty')
        demo.make(out, Clock(DEFAULTS))
        (out / 'data').mkdir()
        (out / 'data' / 'config.json').write_text(json.dumps({'records': str(out / 'projects'), 'sources': {'changes': {
            'csv': str(out / 'changes.csv'), 'time': 'date', 'label': 'what', 'time_without_zone': 'local'}}}, indent=2), encoding='utf-8')
        print(f'Made-up records are in {out}. Next:\n  {Path(sys.executable).name} -m weekgauge --data "{out / "data"}" update --page')
        return
    folder = data_folder(args.data)
    if folder.exists() and not folder.is_dir():
        raise Trouble(f'--data must be a folder, not a file: {folder}')
    if args.command == 'init':
        path = folder / 'config.json'
        if path.exists():
            raise Trouble(f'{path} is there already; edit it instead')
        given = {'week_start_day': args.week_start, 'week_start_hour': args.hour, 'timezone': args.timezone, 'skip_folders': [], 'sources': {}}
        Clock({**DEFAULTS, **given})
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(given, indent=2) + '\n', encoding='utf-8')
        return print(f'wrote {path}')
    conf = load_config(folder)
    clock = Clock(conf)
    with closing(connect(folder)) as db:
        handle(args, folder, conf, clock, db)


def handle(args, folder, conf, clock, db):
    """Every command that reads or writes the stored figures."""
    running = clock.week(time.time())

    if args.command == 'change':
        db.execute('INSERT INTO own_change (at, label) VALUES (?,?)', (clock.parse(args.at, 'local') if args.at else time.time(), args.label))
        db.commit()
        return print('recorded')
    if args.command == 'bench':
        if args.what == 'selftest':
            return print(f'{bench.selftest()} checkers each refuse undone work and accept the right answer')
        if args.what == 'run':
            if not args.model:
                raise Trouble('name the model with --model, and keep to the same one, or runs cannot be compared')
            bench.run(db, conf, args.model, args.only)
        for r in bench.runs(db, clock):
            print(f'{r["day"]}  {r["model"]:<28}{r["version"]:<10}{r["passed"]} of {r["tasks"]} passed  {r["std"] / 1e3:>8,.0f} thousand standard tokens  {r["steps"]} steps')
        return
    if args.command == 'score':
        if args.only and not args.model:
            raise Trouble('name the model with --model')
        if args.model:
            score.run(db, args.model, args.rounds, args.only)
        return None if args.only else print(score.said(score.latest(db)))
    if args.command == 'floor':
        return floor.audit(db, args.folder, args.model)
    if args.command == 'grade':
        n = grade.run(db, conf, records_folder(conf, args.records), args.model, args.weeks, args.per_week)
        return print(f'{n} prompts graded. Run "update" to use the grades.')
    if args.command == 'update':
        weeks, prompts, extra = compute(db, folder, records_folder(conf, args.records), conf)
        done = store(db, conf, weeks, prompts, extra)
        print(f'{done["written"]} weeks written, {done["kept"]} kept as they were (their old records are gone)\n')
    weeks = load(db)
    if not weeks:
        if (args.command == 'page' or getattr(args, 'page', False)) and not getattr(args, 'share', False):
            out = Path(getattr(args, 'out', None) or folder / 'weekgauge.html').resolve()
            out.write_text(page.not_yet(conf['min_prompts']), encoding='utf-8')
            print(f'wrote {out}')
            if getattr(args, 'open', False):
                webbrowser.open(out.as_uri())
            return
        raise Trouble('nothing is stored yet; run "update" first')
    mix, shared = conf['mix'] or setting(db, 'mix'), getattr(args, 'share', False)
    if shared:
        weeks = share.weeks(weeks)
    if args.command == 'week':
        one(weeks, conf, clock.week_of_day(args.day))
    elif args.command == 'check':
        if not mix:
            raise Trouble('fewer than 300 prompts have been seen; too early to check')
        check(db, conf, mix, folder if args.save else None)
    elif args.command == 'export':
        with open(args.file, 'w', encoding='utf-8', newline='') as handle:
            rows = csv.writer(handle)
            rows.writerow(['week_start', 'measure', 'meaning', 'value', 'range_low', 'range_high', 'n', 'note', 'judged', 'change_percent'])
            for w in sorted(weeks):
                for k, (v, low, high, n, note) in weeks[w].items():
                    what, percent = judge.state(weeks, w, k, conf) if k in JUDGED else ('', None)
                    rows.writerow([w, k, WORDS.get(k, ''), v, low, high, n, note, judge.WORD.get(what, ''), percent])
        print(f'wrote {args.file}')
    elif args.command == 'page' or getattr(args, 'page', False):
        changes = changes_of(db, conf, clock)
        items = judge.before_after(db, conf, changes, mix) if mix else []
        tests, floors = bench.runs(db, clock), floor.gathered(db, conf, clock, mix)
        numbers = card.numbers(db, conf['stretch'])
        if shared:
            changes, items, tests, floors, numbers = share.changes(changes), share.before_after(items), share.bench(tests), share.floors(floors), share.numbers(numbers)
        text = page.build(weeks, conf, clock, changes, items, tests, running, getattr(args, 'weeks', 12), floors, numbers, card.scorecard(weeks, conf, running))
        if not text:
            if shared:
                raise Trouble('no week has enough prompts for figures yet')
            text = page.not_yet(conf['min_prompts'])
        out = Path(getattr(args, 'out', None) or folder / ('weekgauge-share.html' if shared else 'weekgauge.html')).resolve()
        out.write_text(text, encoding='utf-8')
        print(f'wrote {out}')
        if getattr(args, 'open', False):
            webbrowser.open(out.as_uri())
    else:
        show(weeks, conf, getattr(args, 'n', 6), running)


if __name__ == '__main__':
    try:
        main()
    except Trouble as e:
        sys.exit(f'Weekgauge: {e}')
    except BrokenPipeError:     # the output was piped to a program that stopped reading
        sys.stderr.close()
