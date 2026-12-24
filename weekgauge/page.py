"""One self-contained web page: no outside files, no network, no libraries."""
import datetime
import html
import math
import sys

from .floor import PARTS_NOTE
from .judge import WORD, against_start, baseline, state, tool_note, verdict
from .measure import BETTER, JUDGED, TYPICAL, WORDS

PY = 'py' if sys.platform == 'win32' else 'python3'    # the command this computer's reader would type

ARROW = {'improved': '&#10003;', 'regressed': '&#10007;', 'up': '&#8593;', 'down': '&#8595;', 'noise': '&#8776;', 'early': '&#8943;', 'missing': '&#8211;'}
CHARTS = ('typical_prompt', 'graded_prompt', 'typical_steps', 'typical_step', 'context_per_step', 'cost_typical_prompt', 'corrections', 'interrupted',
          'relaunched', 'failed_calls', 'repeat_reads', 'minutes_to_answer')
CSS = '''
:root{--page:#f9f9f9;--card:#fff;--ink:#191919;--soft:#666;--grid:#e7e7e7;--axis:#c2c2c2;--line:#257de0;--other:#f47230;--good:#006c10;--goodbg:#dff3e1;--bad:#b3261e;--badbg:#fbe3e1}
@media(prefers-color-scheme:dark){:root{--page:#0b0b0b;--card:#191919;--ink:#efefef;--soft:#9c9c9c;--grid:#303030;--axis:#474747;--line:#338ced;--other:#e76624;--good:#53c556;--goodbg:#12331a;--bad:#ff8a80;--badbg:#421a1a}}
*{box-sizing:border-box}body{margin:0;padding:24px;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1360px;margin:auto}h1{font-size:24px;margin:0}h2{font-size:18px;margin:32px 0 4px}p{margin:4px 0 12px;max-width:85ch}.soft{color:var(--soft)}
.card{background:var(--card);border:1px solid var(--grid);border-radius:8px;padding:16px;overflow-x:auto}.big{font-size:22px;font-weight:600}.was{font-size:20px;color:var(--line)}.now{color:var(--good)}
table{border-collapse:separate;border-spacing:2px;font-size:13px;width:100%}th{font-weight:500;color:var(--soft);text-align:left;padding:4px 6px;white-space:nowrap}
th.m{vertical-align:top;font-size:13px;white-space:normal;min-width:190px;color:var(--ink)}td{padding:5px 6px;border-radius:4px;white-space:nowrap;vertical-align:top}td b{font-size:14px;font-weight:600}
td i{font-style:normal;font-size:12px}td small{display:block;white-space:normal;line-height:1.3;color:var(--soft)}.improved{background:var(--goodbg)}.improved small{color:var(--good);font-weight:600}.regressed{background:var(--badbg)}
.regressed small{color:var(--bad);font-weight:600}.up,.down{outline:1px solid var(--axis)}
.charts{display:grid;grid-template-columns:repeat(auto-fill,minmax(400px,1fr));gap:16px}.card h3{font-size:14px;margin:0 0 6px;font-weight:600}
svg{display:block;width:100%;height:auto;overflow:visible}svg text{fill:var(--soft);font:11px system-ui,sans-serif}
.hit{fill:transparent}.hit:hover{fill:var(--line);fill-opacity:.08}#tip{position:fixed;display:none;background:var(--ink);color:var(--page);padding:6px 9px;border-radius:6px;font-size:12px;white-space:pre-line;pointer-events:none;max-width:320px;z-index:9}
.chip{font-size:12px;padding:1px 6px;border-radius:4px}.chip.improved{color:var(--good)}.chip.regressed{color:var(--bad)}
ol{margin:6px 0;padding-left:24px}
.numbers{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}.huge{font-size:34px;font-weight:700;line-height:1.2}.numbers p{margin:6px 0 0}a{color:var(--line)}
'''
JS = '''const tip=document.getElementById('tip');document.querySelectorAll('[data-tip]').forEach(e=>{e.addEventListener('pointermove',v=>{tip.textContent=e.dataset.tip;
tip.style.display='block';tip.style.left=Math.min(v.clientX+14,innerWidth-tip.offsetWidth-8)+'px';tip.style.top=Math.min(v.clientY+14,innerHeight-tip.offsetHeight-8)+'px'});
e.addEventListener('pointerleave',()=>tip.style.display='none')});'''


def number(v):
    return f'{v:,.0f}' if abs(v) >= 100 else f'{v:.1f}' if abs(v) >= 10 else f'{v:.2f}'


def signed(p):
    return '' if p is None else f'{p:+.0f}%'


def grid(weeks, shown, conf, running):
    head = ''.join(f'<th>{w[5:]}{"*" if w == running else ""}</th>' for w in shown)
    body = ''
    for name in JUDGED + (('card_redos',) if any('card_redos' in weeks[w] for w in shown) else ()):
        if not any(name in weeks[w] for w in shown):
            body += f'<tr><th class="m">{html.escape(WORDS[name])}</th><td colspan="{len(shown)}"><small>{ARROW["missing"]} {WORD["missing"]}</small></td></tr>'
            continue
        cells = ''
        for w in shown:
            what, percent = state(weeks, w, name, conf)
            v = weeks[w].get(name)
            tip = WORD[what] if v is None else f'{WORDS[name]}\nweek from {w}: {number(v[0])} (90% range {number(v[1])} to {number(v[2])})\n{WORD[what]} {signed(percent)}'
            cells += (f'<td class="{what}" data-tip="{html.escape(tip)}">' + (f'<b>{number(v[0])}</b>' if v else '')
                      + (f' <i>{signed(percent)}</i>' if what in ('improved', 'regressed', 'up', 'down') else '') + f'<small>{ARROW[what]} {WORD[what]}</small></td>')
        body += f'<tr><th class="m">{html.escape(WORDS[name])}</th>{cells}</tr>'
    return f'<table><thead><tr><th>week from</th>{head}</tr></thead><tbody>{body}</tbody></table>'


def nice(top):
    step = 10 ** math.floor(math.log10(top or 1))
    return next(step * k for k in (1, 1.5, 2, 3, 4, 5, 7.5, 10) if step * k >= top)


def chart(weeks, shown, name, conf, changes, clock):
    """A line over the weeks, the band of its 90% ranges, the range it is judged against, and numbered marks for your changes."""
    have = [w for w in shown if name in weeks[w]]
    if len(have) < 2:
        return ''
    W, H, L, R, T, B = 460, 230, 40, 12, 26, 36
    x = {w: L + (W - L - R) * (i + .5) / len(shown) for i, w in enumerate(shown)}
    base = {w: baseline(weeks, w, name, conf) for w in have}
    top = nice(max([weeks[w][name][2] for w in have] + [b[2] for b in base.values() if b]))
    y = lambda v: T + (H - T - B) * (1 - v / top)
    out = [f'<line x1="{L}" x2="{W - R}" y1="{y(top * k / 4):.1f}" y2="{y(top * k / 4):.1f}" stroke="var(--{"grid" if k else "axis"})"/>'
           f'<text x="{L - 6}" y="{y(top * k / 4) + 4:.1f}" text-anchor="end">{top * k / 4:g}</text>' for k in range(5)]
    half = (W - L - R) / len(shown) / 2
    for w in have:
        if base[w]:
            out.append(f'<rect x="{x[w] - half:.1f}" width="{2 * half:.1f}" y="{y(base[w][2]):.1f}" height="{max(y(base[w][1]) - y(base[w][2]), 1):.1f}" fill="var(--soft)" fill-opacity=".16"/>')
    runs = [[have[0]]]      # the line breaks where weeks are missing
    for a, b in zip(have, have[1:]):
        near = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days == 7
        runs[-1].append(b) if near else runs.append([b])
    for part in runs:
        band = [f'{x[w]:.1f},{y(weeks[w][name][2]):.1f}' for w in part] + [f'{x[w]:.1f},{y(weeks[w][name][1]):.1f}' for w in reversed(part)]
        out.append(f'<polygon points="{" ".join(band)}" fill="var(--line)" fill-opacity=".18"/>')
    for n, (t, _) in enumerate(changes, 1):
        w = clock.week(t)
        if w in x:
            into = (clock.local(t).date() - datetime.date.fromisoformat(w)).days / 7
            at = x[w] - half + 2 * half * min(max(into, 0), 1)
            out.append(f'<line x1="{at:.1f}" x2="{at:.1f}" y1="{T - 8}" y2="{H - B}" stroke="var(--ink)" stroke-dasharray="3 3"/><text x="{at:.1f}" y="{T - 12}" text-anchor="middle">{n}</text>')
    out += [f'<polyline points="{" ".join(f"{x[w]:.1f},{y(weeks[w][name][0]):.1f}" for w in part)}" fill="none" stroke="var(--line)" stroke-width="2"/>' for part in runs]
    before = None
    for i, w in enumerate(shown):
        if len(shown) <= 8 or (len(shown) - 1 - i) % 2 == 0:
            out.append(f'<text x="{x[w]:.1f}" y="{H - 6}" text-anchor="middle">{w[5:]}</text>')
        if tool_note(weeks[w]):
            out.append(f'<text x="{x[w]:.1f}" y="{H - B + 13}" text-anchor="middle">&#9671;</text>')
        if w not in have:
            continue
        what, percent = state(weeks, w, name, conf)
        v = weeks[w][name]
        out.append(f'<circle cx="{x[w]:.1f}" cy="{y(v[0]):.1f}" r="4" fill="var(--line)" stroke="var(--card)" stroke-width="2"/>')
        if what in ('improved', 'regressed'):
            out.append(f'<text style="fill:var(--{"good" if what == "improved" else "bad"})" x="{x[w]:.1f}" y="{y(v[2]) - 5:.1f}" text-anchor="middle">{ARROW[what]}{" " + signed(percent) if what != before else ""}</text>')
        before = what
        tip = f'week from {w}\n{number(v[0])} (90% range {number(v[1])} to {number(v[2])})\n{WORD[what]} {signed(percent)}'
        if base[w]:
            tip += f'\nfour weeks before: {number(base[w][0])} ({number(base[w][1])} to {number(base[w][2])})'
        if tool_note(weeks[w]):
            tip += '\n' + tool_note(weeks[w])
        out.append(f'<rect class="hit" x="{x[w] - half:.1f}" y="{T}" width="{2 * half:.1f}" height="{H - T - B}" data-tip="{html.escape(tip)}"/>')
    way = {'low': 'lower is better', 'high': 'higher is better'}.get(BETTER[name], '')
    return f'<div class="card"><h3>{html.escape(WORDS[name])}</h3><svg viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(WORDS[name])} by week">{"".join(out)}</svg><div class="soft" style="font-size:12px">{way}</div></div>'


def before_after_block(items, clock):
    if not items:
        return ('<p>No changes recorded. Record one with <code>weekgauge change "what you changed"</code>, or name your own table in config.json. '
                'Each one then gets a before and after here.</p>')
    rows = ''
    for n, item in enumerate(items, 1):
        top = nice(max([max(v[0][2], v[1][2]) for k, v in item['measures'].items() if k == 'typical_prompt'] or [1]))
        rows += f'<tr><th class="m">{n}. {html.escape(item["label"])}<br><span class="soft">{clock.day(item["at"])}</span></th>'
        if 'typical_prompt' in item['measures']:
            old, new, what, percent = item['measures']['typical_prompt']
            bar = ''
            for i, (word, v) in enumerate((('before', old), ('after', new))):
                yy, sx = 14 + 24 * i, lambda q: 52 + 300 * q / top
                bar += (f'<text x="0" y="{yy + 4}">{word}</text><line x1="{sx(v[1]):.1f}" x2="{sx(v[2]):.1f}" y1="{yy}" y2="{yy}" stroke="var(--line)" stroke-width="6" stroke-opacity=".3" stroke-linecap="round"/>'
                        f'<circle cx="{sx(v[0]):.1f}" cy="{yy}" r="4.5" fill="var(--line)" stroke="var(--card)" stroke-width="2"/><text x="{sx(v[2]) + 9:.1f}" y="{yy + 4}">{number(v[0])}</text>')
            rows += f'<td><svg viewBox="0 0 420 48" style="width:420px" role="img" aria-label="before {number(old[0])}, after {number(new[0])}">{bar}</svg></td><td class="{what}"><b>{signed(percent)}</b><small>{ARROW[what]} {WORD[what]}</small></td>'
            for k in ('typical_steps', 'typical_step'):
                _, _, w2, p2 = item['measures'][k] if k in item['measures'] else (0, 0, 'missing', None)
                rows += f'<td class="{w2}"><b>{signed(p2)}</b><small>{ARROW[w2]} {WORD[w2]}</small></td>'
        else:
            rows += '<td colspan="4">not available: too few prompts in the 14 days before or after</td>'
        rows += f'<td>{html.escape("; ".join(item["others"])) or "none"}</td></tr>'
    return ('<table><thead><tr><th>change</th><th>typical prompt, thousands of standard tokens</th><th>typical prompt</th><th>steps</th><th>cost per step</th>'
            f'<th>other changes within 14 days</th></tr></thead><tbody>{rows}</tbody></table>')


def thousands(v):
    return f'{v / 1e3:,.0f} thousand' if v >= 9500 else f'{v / 1e3:.1f} thousand'


def floor_chart(f, first, last, changes, clock):
    W, H, L, R, T, B = 460, 210, 40, 12, 26, 24
    top = nice(max(v for kind in f['points'].values() for _, v in kind) / 1e3)
    x, y = (lambda t: L + (W - L - R) * (t - first) / (last - first)), (lambda v: T + (H - T - B) * (1 - v / 1e3 / top))
    out = [f'<line x1="{L}" x2="{W - R}" y1="{y(top * k * 250):.1f}" y2="{y(top * k * 250):.1f}" stroke="var(--{"grid" if k else "axis"})"/>'
           f'<text x="{L - 6}" y="{y(top * k * 250) + 4:.1f}" text-anchor="end">{top * k / 4:g}</text>' for k in range(5)]
    for k in range(5):
        t = first + (last - first) * k / 4
        out.append(f'<text x="{x(t):.1f}" y="{H - 6}" text-anchor="{("start", "middle", "middle", "middle", "end")[k]}">{clock.day(t)[5:]}</text>')
    for n, (t, _) in enumerate(changes, 1):
        if first <= t <= last:
            out.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{T - 8}" y2="{H - B}" stroke="var(--ink)" stroke-dasharray="3 3"/><text x="{x(t):.1f}" y="{T - 12}" text-anchor="middle">{n}</text>')
    for kind, colour in (('new chat', 'other'), ('after compaction', 'line')):
        points = f['points'].get(kind, [])
        out += [f'<circle cx="{x(t):.1f}" cy="{y(v):.1f}" r="3" fill="var(--{colour})" fill-opacity=".35"/>' for t, v in points]
        line = f['lines'].get(kind, [])
        out.append(f'<polyline points="{" ".join(f"{x(t):.1f},{y(v):.1f}" for t, v in line)}" fill="none" stroke="var(--{colour})" stroke-width="2"/>')
        out += [f'<circle cx="{x(t):.1f}" cy="{y(v):.1f}" r="9" class="hit" data-tip="{html.escape(f["name"])}, {kind}\nweek of {clock.day(t)}: middle value {thousands(v)} tokens"/>' for t, v in line]
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="floor of {html.escape(f["name"])} over time, thousands of tokens">{"".join(out)}</svg>'


def floor_block(floors, changes, clock):
    """The three things that come first: your floor, what the parts of it cost, and folder against folder."""
    cards = ''
    for f in floors['folders'][:6]:
        if not f['points']:
            continue
        what, percent, old, new = f['moved']
        said = f'{thousands(new)} tokens'
        if old and what == 'early':      # too few reads to judge, so no percentage is shown
            said += f' (28 days before: {thousands(old)})'
        elif old:
            said += f', {signed(percent)} against the 28 days before ({thousands(old)})'
        read = ('Read right after a compaction, last 28 days. Not the Setup number.' if f['kind'] == 'after compaction'
                else 'Read at the start of new chats in this folder, last 28 days.')
        cards += (f'<div class="card"><h3>{html.escape(f["name"])}</h3><p><b>{said}</b> <span class="chip {what}">{ARROW[what]} {WORD[what]}</span><br><span class="soft">{read}</span></p>'
                  + floor_chart(f, floors['first'], floors['last'], changes, clock) + '</div>')
    legend = '<p class="soft"><span style="color:var(--line)">&#9679;</span> right after a compaction (when Claude shortens a long chat) &nbsp; <span style="color:var(--other)">&#9679;</span> start of a new chat &nbsp; line: the middle value of each week. Dashed lines are changes you recorded. In thousands of tokens.</p>'
    parts = ''
    for f in floors['folders'][:4]:
        for n, p in enumerate(f['parts']):
            parts += (f'<tr><th class="m">{"" if n else html.escape(f["name"])}</th><td>{html.escape(p["part"])}</td><td><b>{number(p["tokens"] / 1e3)}</b></td><td>{p["how"]}</td><td>{f["steps"]:,.0f}</td>'
                      f'<td><b>{number(p["tokens"] * f["steps"] / 1e6)}</b></td></tr>')
    rows = ''
    for f in floors['folders'][:12]:
        cells = ''
        for name in ('typical_prompt', 'typical_steps', 'typical_step', 'corrections'):
            v, what = f['figures'].get(name, (None, 'missing'))
            word = {'up': 'above the other folders', 'down': 'below the other folders', 'noise': 'no clear difference', 'early': 'nothing to compare with'}.get(what, WORD['missing'] if name == 'corrections' else 'too few prompts')
            cells += f'<td class="{what}">' + (f'<b>{number(v[0])}</b> <i>({number(v[1])} to {number(v[2])})</i>' if v else '') + f'<small>{ARROW[what]} {word}</small></td>'
        rows += f'<tr><th class="m">{html.escape(f["name"])}</th><td><b>{number(f["moved"][3] / 1e3) if f["points"] else "-"}</b></td><td>{f["prompts"]:,}</td>{cells}</tr>'
    none = '<div class="card">Not available: no chats with a compaction or a first step on record.</div>'
    return f'''<section id="floor"><h2>1. Your floor, and how you changed it</h2><p>Before Claude does any work it reads its own instructions, your rules files, its memory, and the lists of tools and skills. That is the floor. Claude reads all of it again at every step. There is one card for each folder you start Claude Code in. A read after a compaction also holds a summary of the chat so far, so it is larger than the floor and can move when your setup has not.</p><p>A card goes by the reads right after a compaction when it has at least three of them in 28 days, and by new chats otherwise. Setup, at the top of the page, counts only the first step of a new chat, so a card read after compaction is a different number and is usually larger.</p>{legend}
<div class="charts">{cards or none}</div>
</section><section id="parts"><h2>2. What each added part costs at every step</h2><p>You pay for a skill, tool or rule at every step, even when Claude never uses it. The last column multiplies that by the steps you took in the last 28 days. {PARTS_NOTE}</p>
<div class="card">{f"<table><thead><tr><th>folder</th><th>part</th><th>size of the part, thousands of tokens</th><th>how we know</th><th>steps in 28 days</th><th>read again in 28 days, millions of tokens</th></tr></thead><tbody>{parts}</tbody></table>" if parts else "Not available: these records do not say what was loaded. The optional command weekgauge floor measures it."}</div>
</section><section id="folders"><h2>3. Folder against folder</h2><p>Each folder you start Claude Code in has its own rules, memory and tools. This compares each one with all the others together, over the last 28 days. The work differs too, so treat a gap as a reason to take a look. The floor is read as on that folder's card, so it is not the Setup number. Cost per step is in thousands of standard tokens.</p>
<div class="card"><table><thead><tr><th>folder</th><th>floor, thousands</th><th>prompts</th><th>typical prompt, thousands of standard tokens</th><th>steps in it</th><th>cost per step</th><th>labelled corrections per 100</th></tr></thead><tbody>{rows}</tbody></table></div></section>'''


# what the two ways of comparing are called in the weekly scorecard
SAID = {'improved': 'better', 'regressed': 'worse', 'noise': 'no real change', 'early': 'no comparison yet', 'missing': 'not available'}


def pair_of(was, now, missing='no figure'):
    """Last week's value, smaller, then this week's: blue and green, with one key under "Compare"."""
    return f'<span class="was">{was or missing}</span> <span class="soft" style="font-size:20px">→</span> <span class="now">{now}</span>'


def number_card(title, pair, of, explain, ranged=None, beside='', after='', week=None):
    value = thousands(pair[0]) if pair else 'not available'
    count = f'The typical value over {pair[1]:,} {of} in the last 28 days of records. ' if pair else ''
    if week and week['now'] is not None:
        then = week['last'][0]
        count = f'Over the last 28 days of records the typical value is {value}, from {pair[1]:,} {of}. ' if pair else ''
        count += 'This week has fewer than five new chats, too few to judge. ' if 'from only' in week['unit'] else ''
        value = pair_of(None if then is None else thousands(then * 1e3).replace(' thousand', ''), thousands(week['now'] * 1e3))
    likely = f' Likely range: {thousands(ranged[0])} to {thousands(ranged[1])}.' if ranged else ''
    return f'<div class="card"><h3>{title}</h3><div class="huge">{value}{beside}</div><p class="soft">{count}{explain} Lower is better.{likely}</p>{after}</div>'


def reference(plain, clock):
    """What stands beside Setup: plain Claude Code's first step where "floor" has measured it, else how to get it."""
    if not plain:
        return '', ('<p class="soft">No reference yet. To get one, run <code>' + PY + ' -m weekgauge floor --model MODEL</code>: it measures what plain Claude Code reads '
                    'on its first step. It uses your tokens (12 short runs).</p>')
    return (f' <span class="soft" style="font-size:20px">plain: {thousands(plain["tokens"])}</span>',
            f'<p class="soft">Plain is Claude Code with its own instructions, tools and skills and nothing of yours, asked a one-word question. Measured {clock.day(plain["at"])} '
            f'with {html.escape(plain["model"])} by the floor command. Another model or version can read a different amount.</p>')


def score_card(s, before=None):
    """The Weekgauge Score: stored by the optional "score" command, or how to get it."""
    if not s:
        value, more = 'not run yet', ('Your setup against plain Claude Code on the same three small jobs. To get it, run <code>' + PY + ' -m weekgauge score --model MODEL</code>. '
                                      'That is 18 short chats and it uses your tokens. On the PC we tried, they took about 2.2 million raw tokens. Higher is better; plain Claude Code is 100.')
    else:
        value = 'cannot be scored' if s['score'] is None else (pair_of(f'{before[1]:.0f}' if before else None, f'{s["score"]:.0f}', 'no run yet')
                                                        + ' <span class="soft" style="font-size:20px">plain: 100</span>')
        spread = f' The middle of {s["rounds"]} rounds, which went from {s["low"]:.0f} to {s["high"]:.0f}. A gap between two scores that is inside this spread is not a real difference.' if s['score'] is not None else ''
        more = (f'Your setup against plain Claude Code on the same {s["job_count"]} small jobs. Higher is better. Neither side has MCP servers, skills, helpers or your projects\' own files.{spread} Jobs passed: yours {s["yours"][0]} of {s["yours"][1]}, '
                f'plain {s["plain"][0]} of {s["plain"][1]}. Model {html.escape(s["model"])}, Claude Code {html.escape(s["version"])}, job set {html.escape(s["jobs"])}. '
                f'The run used {s["tokens"] / 1e6:.1f} million raw tokens. Version 1: nobody else has checked it yet.')
        more += f' The earlier run used model {html.escape(before[2])}.' if before and before[2] != s['model'] else ''
    return f'<div class="card"><h3>Score</h3><div class="huge">{value}</div><p class="soft">{more}</p></div>'


def behind(numbers):
    """The models and Claude Code versions the two numbers were read from."""
    models, versions = numbers['models'], numbers['versions']
    if not models:
        return '<p>Models and Claude Code versions behind Setup and Weight per step: not on record yet. Run "update".</p>'
    calls = sum(models.values())
    named = ', '.join(f'{html.escape(name)} {100 * n / calls:.0f}%' if 100 * n >= calls else f'{html.escape(name)} under 1%'
                      for name, n in sorted(models.items(), key=lambda kv: (-kv[1], kv[0])))
    order = sorted(versions, key=lambda v: [int(x) if x.isdigit() else -1 for x in v.split('.')])
    public = [v for v in order if v[0].isdigit()] or order
    spread = public[0] if len(versions) == 1 else f'{public[0]} to {public[-1]} ({len(versions)} versions), most calls on {max(versions, key=versions.get)}'
    return f'<p>Behind Setup and Weight per step, by share of model calls: {named}. Claude Code version {html.escape(spread)}.</p>'


def area_card(row):
    show = (lambda v: thousands(v * 1e3)) if row['tokens'] else number
    then, how, percent = row['last']
    usual, against, moved = row['usual']
    value = show(row['now']) if row['now'] is not None else 'not available'
    value = pair_of(None if then is None else show(then).replace(' thousand', ''), value)
    before = f'The week before: {show(then)}. ' if then is not None else 'No figure for the week before. '
    four = f'Four weeks before: {show(usual)}, {SAID.get(against, against)}{" " + signed(moved) if against in ("improved", "regressed") else ""}.' if usual is not None else f'Against the four weeks before: {SAID.get(against, against)}.'
    return (f'<div class="card"><h3>{row["title"]}</h3><div class="huge">{value}</div><div class="soft">{html.escape(row["unit"])}</div>'
            f'<p><span class="chip {how}"><b>{ARROW[how]} {SAID[how]} {signed(percent) if how in ("improved", "regressed") else ""}</b></span> against the week before</p>'
            f'<p class="soft">{before}{four}<br>Detail: <a href="#{row["section"]}">{html.escape(row["heading"])}</a></p><p>{html.escape(row["lowers"])}</p></div>')


def top_blocks(numbers, card, clock):
    """What comes before everything else: the numbers to compare with other people, then your own week."""
    out = ''
    if numbers:
        beside, about = reference(numbers['plain'], clock)
        rows = {r['title']: r for r in card['rows']} if card else {}
        key = (f'<p><b style="color:var(--line)">Last week: blue</b>&emsp;<b class="now">This week: green</b> <span class="soft">(weeks from {card["last"]} '
               f'and {card["week"]}, the latest full one)</span></p>') if card else ''
        s, before = numbers['score'], None
        if s and s.get('at'):
            before = next((e for e in s.get('earlier', []) if clock.week(e[0]) != clock.week(s['at'])), None)
        out += ('<section id="compare"><h2>Compare</h2>' + key + '<p>Same definition for everybody, not adjusted for difficulty, though the kind of work you do still moves '
                'Setup and Weight per step. The score compares your setup with plain Claude Code on fixed jobs. Nothing here says that a Setup or a Weight number is good.</p><div class="numbers">'
                + score_card(numbers['score'], before) + number_card('Setup', numbers['setup'], 'new chats', 'Tokens read on the first step of a new chat.', numbers['ranges'].get('setup'), beside, about, week=rows.get('Setup'))
                + number_card('Weight per step', numbers['weight'], 'model calls', 'Tokens read per model call.', numbers['ranges'].get('weight'),
                              after='<p class="soft">There is no reference figure for this number.</p>', week=rows.get('Weight per step'))
                + f'</div>{behind(numbers)}</section>')
    if card:
        note = f' Note: {html.escape(card["note"])}, so some of this may come from Claude Code itself.' if card['note'] else ''
        worse = card['worse']
        start = (f'Of the four areas below, got worse: {", ".join(worse)}. Start with {worse[0]}: what lowers it is at the bottom of its box.' if worse
                 else 'Of the four areas below, none got clearly worse, against the week before or against the four weeks before.')
        out += (f'<section id="yours"><h2>Your week</h2><p><b>{start}</b></p><p>The week from {card["week"]}, the latest full one. Better or worse appears only when the two ranges do not overlap. '
                f'Trips holds your mix of short and long prompts the same.{note}</p><div class="numbers">{"".join(map(area_card, card["rows"]))}</div></section>')
    return out


def history_block(weeks, shown, conf, changes, clock, running):
    """Setup and weight per step week by week: the same figures, ranges and rule as the two boxes of those names."""
    rows = ''
    for w in shown:
        cells = ''
        for name in ('card_setup', 'card_weight'):
            v, few = weeks[w].get(name), weeks[w].get('card_setup_few') if name == 'card_setup' else None
            of = 'new chats' if name == 'card_setup' else 'model calls'
            if v:
                what, percent = state(weeks, w, name, conf)
                spread = f'({number(v[1])} to {number(v[2])})' if v[2] - v[1] > 1e-6 * v[0] else '(no range: too little to tell)'
                cells += (f'<td class="{what}"><b>{thousands(v[0] * 1e3)}</b> <i>{spread}, {v[3]:,.0f} {of}</i>'
                          f'<small>{ARROW[what]} {SAID[what]} {signed(percent) if what in ("improved", "regressed") else ""}</small></td>')
            elif few:
                cells += f'<td><b>{thousands(few[0] * 1e3)}</b> <i>from only {few[3]:.0f} new chat{"s" if few[3] != 1 else ""}</i><small>five are needed to judge</small></td>'
            else:
                cells += f'<td><small>{WORD["missing"]}</small></td>'
        rows += f'<tr><th>{w}{"*" if w == running else ""}</th>{cells}</tr>'
    charts = ''.join(chart(weeks, shown, n, conf, changes, clock) for n in ('card_setup', 'card_weight'))
    return (f'<section id="history"><h2>Setup and weight per step, week by week</h2><p>The same two definitions as the boxes above, one week at a time. Better or worse is against the four full weeks before. {"* = week still running." if running in shown else ""}</p>'
            f'<div class="charts">{charts}</div><div class="card" style="margin-top:12px"><table><thead><tr><th>week from</th><th>Setup</th><th>Weight per step</th></tr></thead><tbody>{rows}</tbody></table></div></section>')


def build(weeks, conf, clock, changes, items, bench, running, count, floors, numbers=None, card=None):
    full = [w for w in sorted(weeks) if 'typical_prompt' in weeks[w]]
    shown = full[-count:]
    if not shown:
        return None
    closed = [w for w in shown if w != running] or shown
    word, why = verdict(weeks, closed[-1], conf, running)
    this, start = weeks[closed[-1]], against_start(weeks, closed[-1], 'typical_prompt', conf)
    tiles = ''.join(f'<div class="card"><div class="soft">{label}</div><div class="big">{value}</div></div>' for label, value in (
        ('typical prompt, thousands of standard tokens', number(this['typical_prompt'][0])), ('share taken by the most expensive 5% of prompts', f'{this["big_job_share"][0]:.0f}%'),
        ('the whole week, millions of standard tokens', number(this['tokens_standard'][0]))))
    since = f'<p>Against your first four full weeks on record ({start[2]} to {start[3]}): {signed(start[1])}, {WORD[start[0]]}. A lasting gain fades from the comparison with the four weeks before; it stays in this one.</p>' if start else ''
    marked = [w for w in shown if tool_note(weeks[w])]
    notes = ''.join(f'<li>week from {w}: {html.escape(tool_note(weeks[w]))}</li>' for w in marked)
    missing = [WORDS[n] for n in JUDGED if not any(n in weeks[w] for w in shown)]
    tests = ''.join(f'<tr><td>{html.escape(r["day"])}</td><td>{html.escape(r["model"])}</td><td>{html.escape(r["version"])}</td><td>{r["passed"]} of {r["tasks"]}</td>'
                    f'<td>{number(r["std"] / 1e3)}</td><td>{r["steps"]}</td></tr>' for r in bench)
    key = ', '.join(f'{ARROW[k]} {WORD[k]}' for k in ('improved', 'regressed', 'up', 'down', 'noise', 'early', 'missing'))
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Weekgauge</title><style>{CSS}</style></head><body><main>
<h1>Weekgauge</h1><p class="soft">What one prompt sets off in Claude Code, week by week. Your weeks start {conf["week_start_day"].capitalize()} {int(conf["week_start_hour"]):02d}:00.</p>
{top_blocks(numbers, card, clock)}
{history_block(weeks, shown, conf, changes, clock, running) if card else ""}
{floor_block(floors, changes, clock)}
<section id="week"><h2>Your latest full week</h2>
<div class="card"><div class="big">Typical prompt verdict, week from {closed[-1]}: {word}</div><p>{html.escape(why[0].upper() + why[1:])}. {html.escape("Note: " + tool_note(weeks[closed[-1]]) + ", so some of this may come from Claude Code itself.") if tool_note(weeks[closed[-1]]) else ""}</p><p class="soft">This verdict is about one thing: what a typical prompt cost in standard tokens, against the four full weeks before. The four areas at the top count other things, so one of them can read worse while this reads more efficient, or the other way round.</p>{since}</div><div class="charts" style="margin-top:12px">{tiles}</div>
</section><section id="grid"><h2>Where something changed</h2><p>Each week is compared with the four full weeks before it. A box turns green or red only when the change is bigger than the normal ups and downs. After a change that lasts, the next few weeks show it too, until the four weeks before them include it. {"* = week still running." if running in shown else ""}</p>
<p class="soft">{key}</p><div class="card">{grid(weeks, shown, conf, running)}</div>
</section><section id="trend"><h2>Week by week</h2><p>The blue line is the week, and the blue band is how far off it could be. Grey shows where the four full weeks before it were. Dashed lines with a number are changes you recorded. A &#9671; under a week means your mix of models or the version of Claude Code changed.</p>
<div class="charts">{"".join(chart(weeks, shown, n, conf, changes, clock) for n in CHARTS)}</div>
</section><section id="changes"><h2>Before and after your own changes</h2><p>The 14 days before each change, next to the 14 days after it. Something else may have caused the difference.</p><div class="card">{before_after_block(items, clock)}</div>
</section><section id="rest"><h2>Changes in Claude Code itself</h2><div class="card">{f"<ol>{notes}</ol>" if notes else "None seen in these weeks."}</div>
<h2>Fixed test jobs</h2><div class="card">{f"<table><thead><tr><th>day</th><th>model</th><th>version</th><th>passed</th><th>standard tokens, thousands</th><th>steps</th></tr></thead><tbody>{tests}</tbody></table>" if tests else "Not available: never run. See weekgauge bench."}</div>
<h2>Not available here</h2><div class="card">{html.escape("; ".join(missing)) or "Every figure is available."}</div></section>
</main><div id="tip"></div><script>{JS}</script></body></html>'''


def not_yet(need):
    """The page shown before any week has enough prompts, so a first click never ends in an error."""
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Weekgauge</title><style>:root{color-scheme:light dark}body{font:1.1rem/1.5 system-ui,sans-serif;max-width:36rem;margin:3rem auto;padding:0 1rem}</style>'
            '<h1>Not enough to show yet</h1>'
            f'<p>Weekgauge needs one week with {need} or more prompts, with at least 5 of each usual length, before it can show figures.</p>'
            '<p>Keep using Claude Code as usual, then open Weekgauge again. Running it by hand? Run update first.</p></html>')
