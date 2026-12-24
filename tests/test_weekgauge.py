"""Run from the top folder:  python3 -m unittest discover -s tests -v     (made-up records only; no network, no tokens)"""
import contextlib
import csv
import io
import json
import sqlite3
import statistics
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from weekgauge import bench, card, demo, floor, grade, jobs, judge, measure, score, share     # noqa: E402
from weekgauge.__main__ import main                          # noqa: E402
from weekgauge.config import DEFAULTS, Clock, Trouble, load, records_folder, source     # noqa: E402


def run(*words):
    out = io.StringIO()
    with mock.patch.object(sys, 'argv', ['weekgauge', *map(str, words)]), contextlib.redirect_stdout(out):
        main()
    return out.getvalue()


class Planted(unittest.TestCase):
    """14 made-up weeks with one improvement and one regression."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.top = Path(cls.tmp.name).resolve() / 'demo'
        run('demo', cls.top)
        cls.data = cls.top / 'data'
        cls.said = run('--data', cls.data, 'update', '--page')
        cls.conf = load(cls.data)
        cls.db = measure.connect(cls.data)
        cls.weeks = measure.load(cls.db)
        cls.starts = sorted(cls.weeks)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.tmp.cleanup()

    def state(self, n, name='typical_prompt'):
        return judge.state(self.weeks, self.starts[n], name, self.conf)[0]

    def test_improvement_is_found_in_its_week_and_in_the_right_part(self):
        self.assertEqual(self.state(demo.BETTER_FROM), 'improved')
        self.assertEqual(self.state(demo.BETTER_FROM, 'typical_step'), 'improved')
        self.assertEqual(self.state(demo.BETTER_FROM, 'typical_steps'), 'noise')

    def test_regression_is_found_in_its_week_and_in_the_right_part(self):
        self.assertEqual(self.state(demo.WORSE_FROM), 'regressed')
        self.assertEqual(self.state(demo.WORSE_FROM, 'typical_steps'), 'regressed')
        self.assertEqual(self.state(demo.WORSE_FROM, 'typical_step'), 'noise')

    def test_quiet_weeks_are_within_noise_and_early_ones_are_not_judged(self):
        self.assertEqual([self.state(n) for n in (0, 3, 4, 5, 9)], ['early', 'early', 'noise', 'noise', 'noise'])

    def test_the_words_of_the_verdict(self):
        say = lambda n, **more: judge.verdict(self.weeks, self.starts[n], self.conf, **more)[0]
        self.assertEqual((say(demo.BETTER_FROM), say(demo.WORSE_FROM), say(5)), ('MORE efficient', 'LESS efficient', "CAN'T SAY"))
        self.assertEqual(say(demo.WORSE_FROM, running=self.starts[demo.WORSE_FROM]), 'NO VERDICT YET')

    def test_no_verdict_when_the_whole_week_went_the_other_way(self):
        week = self.starts[demo.BETTER_FROM]
        weeks = {**self.weeks, week: {**self.weeks[week], 'tokens_standard': (1e6, None, None, 1, '')}}
        self.assertEqual(judge.verdict(weeks, week, self.conf)[0], "CAN'T SAY")

    def test_a_lasting_gain_stays_visible_against_the_first_weeks(self):
        self.assertEqual(judge.against_start(self.weeks, self.starts[13], 'typical_step', self.conf)[0], 'improved')
        self.assertEqual(self.state(13, 'typical_step'), 'noise')

    def test_before_and_after(self):
        changes = measure.changes_of(self.db, self.conf, Clock(self.conf))
        items = judge.before_after(self.db, self.conf, changes, measure.setting(self.db, 'mix'))
        self.assertEqual([i['measures']['typical_prompt'][2] for i in items], ['improved', 'noise', 'regressed'])

    def test_page_names_every_state_and_loads_nothing(self):
        text = (self.data / 'weekgauge.html').read_text(encoding='utf-8')
        for word in ('improved', 'regressed', 'within noise', 'not available', 'no comparison yet', 'renamed two commands'):
            self.assertIn(word, text)
        for outside in ('http://', 'https://', '<link', 'src=', '@import', 'fetch('):
            self.assertNotIn(outside, text)

    def test_database_holds_no_prompt_text(self):
        self.assertNotIn('please', '\n'.join(self.db.iterdump()))

    def test_missing_sources_are_said_to_be_missing(self):
        self.assertIn('corrected', run('--data', self.data, 'weeks').split('Not available:')[1])

    def test_floor_by_folder(self):
        clock = Clock(self.conf)
        got = floor.gathered(self.db, self.conf, clock, measure.setting(self.db, 'mix'))
        self.assertEqual([f['name'] for f in got['folders']], ['shop', 'notes'])
        shop, notes = got['folders']
        self.assertEqual(shop['kind'], 'after compaction')
        self.assertGreater(shop['moved'][3], notes['moved'][3])
        self.assertEqual(shop['figures']['typical_step'][1], 'up')
        self.assertNotIn('corrections', shop['figures'])
        size = {p['part']: p['tokens'] for p in shop['parts']}
        self.assertAlmostEqual(size['list of skills and commands'], 48000 * .2 / 4, delta=1)

    def test_floor_drop_is_found_when_it_happens(self):
        clock = Clock(self.conf)
        at = clock.parse(self.starts[demo.BETTER_FROM] + 'T00:00', 'local') + 27 * 86400
        got = floor.gathered(self.db, self.conf, clock, measure.setting(self.db, 'mix'), until=at)
        self.assertEqual(got['folders'][0]['moved'][0], 'improved')

    def test_share_lets_nothing_private_through(self):
        copy = self.top / 'shared'
        run('--data', copy, '--records', self.top / 'projects', 'update')
        db = measure.connect(copy)
        at = db.execute('SELECT MAX(at) FROM prompt').fetchone()[0]
        db.execute("UPDATE prompt SET folder='/users/SECRET/' || folder")
        db.execute("UPDATE floor SET folder='/users/SECRET/' || folder")
        db.execute("INSERT INTO audit VALUES ('r', 1, '/users/SECRET//demo/shop', 'SECRET', 'SECRET skill', 1, 2)")
        db.execute("INSERT INTO own_change (at, label) VALUES (?, 'SECRET <b>change</b>')", (at - 20 * 86400,))
        db.execute("INSERT INTO own_change (at, label) VALUES (?, 'SECRET two')", (at - 21 * 86400,))
        db.execute("INSERT INTO bench VALUES ('r', 1, 'SECRET-model', 'SECRET', 'find', 1, 1, 1, 1, 1)")
        db.executemany("INSERT INTO score VALUES ('s', 1, 'SECRET-model', 'SECRET', 'SECRET', 1, ?, ?, 'SECRET', 1, 1, 1, 1, 1)", [(n, setup) for n in (1, 2) for setup in ('yours', 'plain')])
        week = self.starts[-1]
        db.execute("INSERT INTO week_value VALUES (?, 'model:claude-opus-5-SECRET', 60, NULL, NULL, 1, 'SECRET', 'x', 0)", (week,))
        db.execute("INSERT INTO week_value VALUES (?, 'SECRET', 60, NULL, NULL, 1, 'SECRET', 'x', 0)", (week,))
        db.execute("UPDATE week_value SET note='SECRET'")
        db.commit()
        db.close()
        run('--data', copy, 'page', '--share')
        run('--data', copy, 'export', copy / 'out.csv', '--share')
        text = (copy / 'weekgauge-share.html').read_text(encoding='utf-8')
        said = run('--data', copy, 'weeks', '--share') + run('--data', copy, 'week', week, '--share') + (copy / 'out.csv').read_text(encoding='utf-8')
        for private in ('SECRET', 'shop', 'notes', '/users', 'demo-model'):     # both new blocks are in this page
            self.assertNotIn(private, text + said)
        for public in ('project A', 'project B', 'change 1', 'another model', 'another part'):
            self.assertIn(public, text)

    def test_public_model_names(self):
        self.assertEqual([share.model(n) for n in ('claude-opus-5-6', 'claude-3-5-sonnet-20241022', 'claude-opus-5-mine', 'x claude-opus-5')],
                         ['claude-opus-5-6', 'claude-3-5-sonnet-20241022', 'another model', 'another model'])

    def test_export(self):
        path = self.top / 'out.csv'
        run('--data', self.data, 'export', path)
        with open(path, encoding='utf-8', newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertTrue(any(r['judged'] == 'regressed' for r in rows))

    def test_a_week_outlives_its_records(self):
        copy = self.top / 'second'
        run('--data', copy, '--records', self.top / 'projects', 'update')
        (self.top / 'empty').mkdir()
        one = next((self.top / 'projects').rglob('*.jsonl'))
        (self.top / 'empty' / one.name).write_bytes(one.read_bytes())
        self.assertIn('1 kept', run('--data', copy, '--records', self.top / 'empty', 'update'))
        db = measure.connect(copy)
        self.assertEqual(measure.load(db), self.weeks)
        db.close()

    def test_equal_difficulty_figure(self):
        copy = self.top / 'third'
        run('--data', copy, '--records', self.top / 'projects', 'update')
        db = measure.connect(copy)
        db.executemany('INSERT INTO grade VALUES (?,?,?,0)', [(k, 1 if w < 5 else 3 if w < 40 else 5, 'x') for k, w in db.execute('SELECT key, words FROM prompt').fetchall()])
        measure.setting(db, 'grade_mix', [.3, .4, .3])
        run('--data', copy, '--records', self.top / 'projects', 'update')
        weeks = measure.load(db)
        db.close()
        self.assertEqual(judge.state(weeks, self.starts[demo.WORSE_FROM], 'graded_prompt', self.conf)[0], 'regressed')

    def test_another_week_start_is_refused_in_the_same_folder(self):
        copy = self.top / 'fourth'
        copy.mkdir()
        (copy / 'config.json').write_text('{"week_start_day": "monday"}', encoding='utf-8')
        run('--data', copy, '--records', self.top / 'projects', 'update')
        (copy / 'config.json').write_text('{"week_start_day": "friday"}', encoding='utf-8')
        with self.assertRaises(Trouble):
            run('--data', copy, '--records', self.top / 'projects', 'update')


class NothingPlanted(unittest.TestCase):
    def test_few_false_alarms(self):
        """With nothing planted, hardly any week may be called different."""
        called = judged = 0
        for seed in (1, 2, 3):
            with tempfile.TemporaryDirectory() as d:
                conf = dict(DEFAULTS)
                demo.make(d, Clock(conf), planted=False, seed=seed)
                db = measure.connect(Path(d) / 'data')
                weeks = measure.compute(db, Path(d), Path(d) / 'projects', conf)[0]
                db.close()
            for w in weeks:
                for name in measure.JUDGED:
                    what = judge.state(weeks, w, name, conf)[0]
                    judged += what not in ('early', 'missing')
                    called += what not in ('early', 'missing', 'noise')
        self.assertGreater(judged, 200)
        self.assertLess(called / judged, 0.03)


class Numbers(unittest.TestCase):
    def test_scorecard_uses_your_own_query_when_there_is_one(self):
        with tempfile.TemporaryDirectory() as d:
            top = Path(d).resolve() / 'demo'
            run('demo', top)
            data = top / 'data'
            run('--data', data, 'update')
            conf = load(data)
            db = measure.connect(data)
            weeks = measure.load(db)
            got = card.scorecard(weeks, conf, None)
            self.assertEqual([r['title'] for r in got['rows']], ['Setup', 'Trips', 'Weight per step', 'Redos'])
            self.assertEqual(got['rows'][3]['unit'], 'interruptions per 100 prompts')
            worse = card.scorecard({w: weeks[w] for w in sorted(weeks)[:demo.WORSE_FROM + 1]}, conf, None)['worse']
            self.assertIn('Trips', worse)
            week = got['week']
            thin = {**weeks, week: {**{k: v for k, v in weeks[week].items() if k != 'card_setup'}, 'card_setup_few': (21.0, None, None, 3, '')}}
            setup = card.scorecard(thin, conf, None)['rows'][0]
            self.assertEqual((setup['now'], setup['last'][1], setup['usual'][1]), (21.0, 'early', 'early'))
            self.assertIn('from only 3', setup['unit'])
            # "Compare" and "Your week" give one quantity one definition: over the same span they give the same figure
            since = db.execute('SELECT MAX(at) FROM prompt').fetchone()[0] - floor.RECENT
            reads = [n for n, in db.execute('SELECT read FROM step_read WHERE at > ?', (since,))]
            self.assertAlmostEqual(card.numbers(db)['weight'][0], statistics.geometric_mean(reads))
            clock = Clock(conf)
            in_week = [n / 1e3 for t, n in db.execute('SELECT at, read FROM step_read') if clock.week(t) == week]
            self.assertAlmostEqual(weeks[week]['card_weight'][0], statistics.geometric_mean(in_week))
            self.assertGreater(card.numbers(db)['setup'][1], 0)
            mine = sqlite3.connect(top / 'mine.db')
            mine.execute('CREATE TABLE said (at TEXT, wrong INTEGER)')
            mine.executemany('INSERT INTO said VALUES (?,?)', [(w + ' 12:00:00', n == 0) for w in weeks for n in range(20)])
            mine.commit()
            mine.close()
            given = json.loads((data / 'config.json').read_text(encoding='utf-8'))
            given['redos'] = dict(sqlite=str(top / 'mine.db'), query='SELECT at, wrong, 1 FROM said')
            (data / 'config.json').write_text(json.dumps(given), encoding='utf-8')
            run('--data', data, 'update', '--page')
            row = card.scorecard(measure.load(db), conf, None)['rows'][3]
            db.close()
            self.assertEqual((row['unit'], round(row['now'])), ('redos per 100 messages, from your own query', 5))
            self.assertNotIn('mine.db', (data / 'weekgauge.html').read_text(encoding='utf-8'))


class Score(unittest.TestCase):
    def test_the_formula(self):
        rows = [('yours', 'a', 1, 200.0), ('plain', 'a', 1, 100.0), ('yours', 'b', 0, 800.0), ('plain', 'b', 1, 100.0)]
        self.assertAlmostEqual(score.one_round(rows), 100 * (0.5 * 0.125) ** 0.5 * 1 / 2)
        same = [(setup, job, 1, 100.0) for setup in ('yours', 'plain') for job in 'ab']
        self.assertAlmostEqual(score.one_round(same), 100)
        self.assertIsNone(score.one_round([('yours', 'a', 1, 1.0), ('plain', 'a', 0, 1.0)]))

    def test_every_checker_refuses_untouched_files_and_accepts_the_answer(self):
        self.assertEqual(score.selftest(), len(jobs.TASKS))
        self.assertEqual(score.jobs_version(), score.jobs_version())

    def test_the_setups_take_turns_going_first(self):
        self.assertEqual(score.plan(2, ['a', 'b']), [(1, 'yours', 'a'), (1, 'yours', 'b'), (1, 'plain', 'a'), (1, 'plain', 'b'),
                                                     (2, 'plain', 'a'), (2, 'plain', 'b'), (2, 'yours', 'a'), (2, 'yours', 'b')])

    def test_the_stored_score_is_the_middle_round_with_its_spread(self):
        with tempfile.TemporaryDirectory() as d:
            db = measure.connect(Path(d))
            for n, mine in enumerate((400.0, 100.0, 200.0), 1):
                for setup, std in (('yours', mine), ('plain', 100.0)):
                    r = dict(model='m', passed=1, tokens=10, std=std, steps=1, usd=0)
                    score.store(db, 'r', '1.0', 'a' * 12, 1, n, setup, score.WARM, r)
                    score.store(db, 'r', '1.0', 'a' * 12, 1, n, setup, 'ship', r)
                if n == 1:
                    self.assertIsNone(score.latest(db))     # one round is not enough to show a spread
            got = score.latest(db)
            db.close()
        self.assertEqual([round(got[k]) for k in ('score', 'low', 'high', 'rounds')], [50, 25, 100, 3])
        self.assertEqual((got['yours'], got['plain'], got['tokens']), ((3, 3), (3, 3), 120))

    def test_a_trial_and_a_run_with_a_made_up_claude(self):
        commands = []

        def chat(command, asks, cwd, env):
            commands.append((command, env))
            self.assertEqual(asks[0], score.OPENING)
            used = lambda k: {'claude-sonnet-5-6': dict(inputTokens=0, outputTokens=0, cacheReadInputTokens=1000 * k, cacheCreationInputTokens=0)}
            return [dict(subtype='success', num_turns=1, modelUsage=used(k)) for k in (1, 3)]

        with tempfile.TemporaryDirectory() as d, mock.patch.object(score, 'claude', return_value='claude'), mock.patch.object(score, 'chat', side_effect=chat), \
                mock.patch.object(score, 'version_of_claude', return_value='1.2.3'):
            db = measure.connect(Path(d))
            with contextlib.redirect_stdout(io.StringIO()):
                score.run(db, 'claude-sonnet-5-6', only='ship')
                self.assertIsNone(score.latest(db))
                with self.assertRaises(Trouble):
                    score.run(db, 'claude-sonnet-5-6', rounds=1)
                score.run(db, 'claude-sonnet-5-6', rounds=2)
            got = score.latest(db)
            db.close()
        chats = 2 * 2 * len(jobs.TASKS)
        self.assertEqual((got['rounds'], got['model'], got['version'], got['tokens']), (2, 'claude-sonnet-5-6', '1.2.3', chats * 3000))
        self.assertEqual((got['score'], got['yours'][0]), (None, 0))     # the made-up Claude did no work
        for command, env in commands:
            self.assertIn('--strict-mcp-config', command)
            self.assertEqual(command[command.index('--tools') + 1], 'Read,Edit,Write,Glob,Grep')
            if env:     # plain
                self.assertEqual((command[command.index('--setting-sources') + 1], env['CLAUDE_CODE_DISABLE_CLAUDE_MDS']), ('', '1'))
        self.assertEqual(sum(bool(env) for _, env in commands), 1 + 2 * len(jobs.TASKS))


class Records(unittest.TestCase):
    def scan(self, *rows):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'chat.jsonl'
            path.write_text('not json "type":"user"\n' + '\n'.join(json.dumps(r, separators=(',', ':')) for r in rows), encoding='utf-8')
            return measure.scan(path)

    def test_a_step_written_twice_counts_once_with_its_largest_figures(self):
        row = lambda out: dict(type='assistant', timestamp='2026-01-05T10:00:00.000Z', message=dict(id='a', model='m', content=[], usage=dict(input_tokens=1, output_tokens=out)))
        got = self.scan(row(3), row(9), row(5))
        self.assertEqual([c['use']['output_tokens'] for c in got['calls'].values()], [9])

    def test_what_is_a_prompt(self):
        row = lambda text, **more: dict(type='user', timestamp='2026-01-05T10:00:00.000Z', message=dict(content=text), **more)
        got = self.scan(row('do it'), row('/compact'), row('<system-note>'), row('from a program', origin=dict(kind='task')), row('caf\u00e9', origin=dict(kind='human')))
        self.assertEqual([(p[1], p[2]) for p in got['prompts']], [('human', 'do it'), ('machine', ''), ('human', 'caf\u00e9')])

    def test_headless_runs_are_not_prompts(self):
        self.assertFalse(self.scan(dict(type='user', entrypoint='sdk-cli', timestamp='2026-01-05T10:00:00.000Z', message=dict(content='x')))['typed'])


class Settings(unittest.TestCase):
    def test_config_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'projects').mkdir()
            with mock.patch.dict('os.environ', {'CLAUDE_CONFIG_DIR': d}):
                self.assertEqual(records_folder(DEFAULTS), Path(d) / 'projects')
            with self.assertRaises(Trouble):
                records_folder(DEFAULTS, Path(d) / 'nowhere')

    def test_week_start(self):
        clock = Clock({**DEFAULTS, 'week_start_day': 'wednesday', 'week_start_hour': 2})
        at = lambda text: clock.week(clock.parse(text, 'local'))
        self.assertEqual((at('2026-01-07T01:59'), at('2026-01-07T02:00')), ('2025-12-31', '2026-01-07'))

    def test_sources_from_a_database_and_a_broken_one(self):
        with tempfile.TemporaryDirectory() as d:
            db = sqlite3.connect(Path(d) / 'mine.db')
            db.execute('CREATE TABLE message_tag (tagged_at TEXT, tags TEXT)')
            db.execute("INSERT INTO message_tag VALUES ('2026-01-05 10:00:00', 'question,correction')")
            db.commit()
            db.close()
            s = dict(sqlite=str(Path(d) / 'mine.db'), table='message_tag', time='tagged_at', label='tags')
            ask = lambda **more: source({**DEFAULTS, 'sources': {'message_labels': {**s, **more}}}, 'message_labels', ('time', 'label'))
            self.assertEqual(ask()[0]['label'], 'question,correction')
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertIsNone(ask(label='no_such_column'))
                self.assertIsNone(ask(sqlite=str(Path(d) / 'gone.db')))
            self.assertEqual(said.getvalue().count('not available'), 2)
        self.assertIsNone(source(DEFAULTS, 'changes', ('time', 'label')))

    def test_example_config_is_valid(self):
        top = Path(__file__).resolve().parent.parent / 'examples'
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'config.json').write_text((top / 'config-with-database.json').read_text(encoding='utf-8'), encoding='utf-8')
            (Path(d) / 'prices.json').write_text((top / 'prices.example.json').read_text(encoding='utf-8'), encoding='utf-8')
            self.assertIn('changes', load(Path(d))['sources'])
            self.assertEqual(len(measure.price_list(Path(d))), 1)


class Optional(unittest.TestCase):
    def test_floor_audit(self):
        def fake(command, **more):
            size = 40000 - 12000 * ('--disable-slash-commands' in command) - 5000 * (more['env'].get('CLAUDE_CODE_DISABLE_CLAUDE_MDS') == '1')
            lines = [dict(type='system'), dict(type='assistant', message=dict(usage=dict(input_tokens=3, cache_read_input_tokens=size - 3)))]
            return mock.Mock(stdout='\n'.join(map(json.dumps, lines)), stderr='')
        with tempfile.TemporaryDirectory() as d, mock.patch.object(floor, 'claude', return_value='claude'), mock.patch.object(floor.subprocess, 'run', side_effect=fake):
            db = measure.connect(Path(d) / 'data')
            with contextlib.redirect_stdout(io.StringIO()):
                floor.audit(db, d, 'm')
            cost = {p: whole - without for p, without, whole in db.execute('SELECT part, without, whole FROM audit')}
            db.close()
        self.assertEqual((cost['built-in skills and commands'], cost['your own CLAUDE.md and rules'], cost['hooks (what they add at the start and to a prompt)']), (12000, 5000, 0))
        self.assertEqual(sum(cost.values()), 40000)

    def test_checkers(self):
        self.assertEqual(bench.selftest(), 6)

    def test_grader_reply(self):
        reply = lambda text: mock.Mock(stdout=json.dumps(dict(result=text)), stderr='')
        with mock.patch.object(grade, 'claude', return_value='claude'), mock.patch.object(grade.subprocess, 'run', return_value=reply('Here: [1, 5]')):
            self.assertEqual(grade.ask([('a', ''), ('b', '')], 'm'), [1, 5])
            with self.assertRaises(Trouble):
                grade.ask([('a', '')], 'm')


class FirstRunTest(unittest.TestCase):
    def test_page_says_not_enough_yet_instead_of_failing(self):
        import subprocess, sys, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'records').mkdir()
            out = root / 'page.html'
            base = [sys.executable, '-B', '-m', 'weekgauge', '--data', str(root / 'data'), '--records', str(root / 'records'), 'page', '--out', str(out)]
            here = Path(__file__).resolve().parents[1]
            self.assertEqual(subprocess.run(base, cwd=here, capture_output=True).returncode, 0)
            self.assertIn('Not enough to show yet', out.read_text(encoding='utf-8'))
            self.assertNotEqual(subprocess.run(base + ['--share'], cwd=here, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
