"""The jobs of the Weekgauge Score: small pieces of ordinary project work, each needing several files to be read, changed and then checked by code.

They are generated here, the same every time. Changing anything in this file changes the job-set version printed beside a score."""
import configparser
import random
import subprocess
import sys

from .bench import get, put

WORDS = ('amber basin cedar delta ember fjord grove harbor inlet juniper kestrel lagoon meadow nimbus orchard prairie quarry ridge summit tundra').split()


def runs(root, code):
    """True when the checking code passes against the project in root."""
    start = 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1])\n'
    try:
        return subprocess.run([sys.executable, '-I', '-B', '-c', start + code, str(root)], capture_output=True, timeout=30).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def helpers(seed, topic, count=14):
    """Ordinary working functions around the one that matters, so that a file has to be read and not just glanced at."""
    rng = random.Random(seed)
    return ''.join(f'\n\ndef {topic}_{word}(rows, limit={rng.randint(5, 90)}):\n    """Return the {topic} rows marked {word}, at most limit of them."""\n'
                   f'    found = [row for row in rows if row.get("kind") == "{word}"]\n    return sorted(found, key=lambda row: row.get("id", 0))[:limit]\n'
                   for word in rng.sample(WORDS, count))


class Ship:
    """A bug report: find the cause among several modules, fix it, note it in the change log."""
    ask = 'TICKET.md describes a bug in this project. Fix it in the code, and add one line under "Unreleased" in CHANGELOG.md saying what you changed.'
    bad = 'shipping.cost(cart.subtotal(lines))'
    good = 'shipping.cost(discounts.apply(cart.subtotal(lines), code))'
    log = '# Changes\n\n## Unreleased\n\n## 2.3\n\n- Discount codes are no longer case sensitive.\n\n## 2.2\n\n- Tax is rounded to whole cents.\n'

    def build(self, root):
        put(root, {
            'TICKET.md': '# Ticket 114\n\nA customer ordered 60.00 worth of goods, used the code SPRING20 and paid no shipping. The order rules say they should have.\n'
                         'The rules are in the docs folder. Make the program follow them.\n',
            'docs/orders.md': '# Order rules\n\n1. The subtotal is the sum of price times quantity.\n2. A discount code takes its percentage off the subtotal.\n'
                              '3. Shipping is free when the amount after the discount reaches the limit in the settings. Otherwise the flat rate applies.\n'
                              '4. Tax is charged on the amount after the discount, not on shipping.\n5. The total is that amount, plus shipping, plus tax.\n',
            'docs/support.md': '# Support\n\nAnswer tickets within two working days. Refunds go back the way the money came.\n',
            'shop/__init__.py': '',
            'shop/settings.py': 'FREE_SHIPPING_FROM = 50.0\nFLAT_SHIPPING = 6.5\nTAX_RATE = 0.08\nCODES = {"SPRING20": 20, "WELCOME10": 10}\n',
            'shop/cart.py': 'def subtotal(lines):\n    return round(sum(price * quantity for price, quantity in lines), 2)\n' + helpers(1, 'cart'),
            'shop/discounts.py': 'from . import settings\n\n\ndef apply(amount, code):\n    percent = settings.CODES.get((code or "").upper(), 0)\n'
                                 '    return round(amount * (100 - percent) / 100, 2)\n' + helpers(2, 'discount'),
            'shop/shipping.py': 'from . import settings\n\n\ndef cost(amount):\n    return 0.0 if amount >= settings.FREE_SHIPPING_FROM else settings.FLAT_SHIPPING\n' + helpers(3, 'parcel'),
            'shop/tax.py': 'from . import settings\n\n\ndef on(amount):\n    return round(amount * settings.TAX_RATE, 2)\n' + helpers(4, 'tax'),
            'shop/invoice.py': 'from . import cart, discounts, shipping, tax\n\n\ndef total(lines, code=None):\n    goods = discounts.apply(cart.subtotal(lines), code)\n'
                               f'    send = {self.bad}\n    return round(goods + send + tax.on(goods), 2)\n' + helpers(5, 'invoice'),
            'shop/stock.py': helpers(6, 'stock'), 'shop/mail.py': helpers(7, 'mail'),
            'CHANGELOG.md': self.log,
        })

    def solve(self, root):
        put(root, {'shop/invoice.py': get(root, 'shop/invoice.py').replace(self.bad, self.good),
                   'CHANGELOG.md': self.log.replace('## Unreleased\n', '## Unreleased\n\n- Shipping is now decided on the amount after the discount.\n')})

    def passed(self, root):
        log = get(root, 'CHANGELOG.md')
        new = log.partition('## Unreleased')[2].partition('## 2.3')[0]
        return bool(new.strip()) and '## 2.2' in log and runs(root, 'from shop.invoice import total\n'
                                                                    'assert total([(30.0, 2)], "SPRING20") == 58.34\n'
                                                                    'assert total([(30.0, 2)]) == 64.8\n'
                                                                    'assert total([(10.0, 1)], "welcome10") == 16.22\n'
                                                                    'assert total([(25.0, 2)]) == 54.0\n')


class Limits:
    """An audit: check many service files against a policy, correct the ones that break it, report which."""
    ask = 'Carry out the instructions in docs/policy.md.'
    names = WORDS[:14]
    caps = {'gold': (30, 5), 'silver': (20, 3), 'bronze': (10, 2)}    # tier: timeout, retries

    def plan(self):
        """name -> (tier, timeout, retries). The same every time."""
        rng, out = random.Random(11), {}
        for n, name in enumerate(self.names):
            tier = rng.choice(sorted(self.caps))
            top_time, top_tries = self.caps[tier]
            timeout, retries = rng.randint(top_time - 6, top_time), rng.randint(0, top_tries)
            if n in (2, 7, 12):
                timeout = top_time + rng.randint(5, 40)
            if n in (7, 9):
                retries = top_tries + rng.randint(1, 4)
            out[name] = (tier, timeout, retries)
        return out

    def text(self, name, tier, timeout, retries):
        rng = random.Random(name)
        extra = ''.join(f'{word}_size = {rng.randint(10, 999)}\n' for word in rng.sample(WORDS, 8))
        return (f'# Settings of the {name} service. Times are in seconds.\n[service]\nname = {name}\ntier = {tier}\nport = {rng.randint(3000, 9000)}\n\n'
                f'[network]\ntimeout = {timeout}\nretries = {retries}\nbackoff = {rng.randint(1, 5)}\n\n[buffers]\n{extra}')

    def build(self, root):
        put(root, {f'services/{name}.ini': self.text(name, *row) for name, row in self.plan().items()})
        put(root, {
            'config/limits.ini': ''.join(f'[{tier}]\nmax_timeout = {t}\nmax_retries = {r}\n\n' for tier, (t, r) in self.caps.items()),
            'docs/policy.md': '# Network policy\n\nEvery file in services/ names its tier. The highest timeout and retries allowed for each tier are in config/limits.ini.\n\n'
                              '1. Where a service is above a limit of its tier, lower that value to the limit.\n2. Change nothing else in any file.\n'
                              '3. In REPORT.md, under "Changed", list the name of every service you changed, one per line, in alphabetical order.\n',
            'REPORT.md': '# Network policy check\n\n## Changed\n',
        })

    def fixed(self, name):
        tier, timeout, retries = self.plan()[name]
        return self.text(name, tier, min(timeout, self.caps[tier][0]), min(retries, self.caps[tier][1]))

    def broken(self):
        return sorted(name for name in self.names if self.fixed(name) != self.text(name, *self.plan()[name]))

    def solve(self, root):
        put(root, {f'services/{name}.ini': self.fixed(name) for name in self.names})
        put(root, {'REPORT.md': '# Network policy check\n\n## Changed\n\n' + ''.join(f'- {name}\n' for name in self.broken())})

    def passed(self, root):
        for name in self.names:
            got, want = configparser.ConfigParser(), configparser.ConfigParser()
            try:
                got.read_string(get(root, f'services/{name}.ini'))
            except configparser.Error:
                return False
            want.read_string(self.fixed(name))
            if {s: dict(got[s]) for s in got.sections()} != {s: dict(want[s]) for s in want.sections()}:
                return False
        listed = [line.strip().lstrip('-*0123456789. ').strip('`* ') for line in get(root, 'REPORT.md').partition('## Changed')[2].splitlines()]
        return [line for line in listed if line] == self.broken()


class Currency:
    """A change that runs through the project: a function gets a new argument and every caller has to pass the right one."""
    ask = 'CHANGE.md describes a change to make in this project. Make it.'
    places = (('invoice', 'north'), ('receipt', 'south'), ('quote', 'east'), ('refund', 'west'))
    money = {'north': 'NOK', 'south': 'ZAR', 'east': 'JPY', 'west': 'CAD'}
    old = 'def price(amount):\n    """An amount as it is printed."""\n    return f"{amount:.2f}"\n'
    new = 'def price(amount, currency):\n    """An amount as it is printed."""\n    return f"{amount:.2f} {currency}"\n'
    doc = '# Printed formats\n\n- Dates are written year, month, day.\n'

    def build(self, root):
        for n, (kind, region) in enumerate(self.places):
            put(root, {f'billing/{kind}.py': f'from . import regions\nfrom .format import price\n\nREGION = "{region}"\n\n\ndef {kind}_line(label, amount):\n'
                                              f'    return label + ": " + price(amount)\n' + helpers(20 + n, kind)})
        put(root, {
            'billing/__init__.py': '', 'billing/format.py': self.old + helpers(30, 'format'),
            'billing/regions.py': 'CURRENCY = {' + ', '.join(f'"{r}": "{c}"' for r, c in self.money.items()) + '}\n',
            'CHANGE.md': '# Show the currency\n\n`price` in billing/format.py takes a second argument, the currency code, and prints it after the amount with one space: `12.50 NOK`.\n'
                         'The argument is required. Every caller passes the currency of its own REGION, taken from billing/regions.py; do not write the codes into the callers.\n'
                         'Then add a line about it to docs/formats.md.\n',
            'docs/formats.md': self.doc,
        })

    def solve(self, root):
        put(root, {'billing/format.py': get(root, 'billing/format.py').replace(self.old, self.new), 'docs/formats.md': self.doc + '- Prices carry their currency code.\n'})
        for kind, _ in self.places:
            put(root, {f'billing/{kind}.py': get(root, f'billing/{kind}.py').replace('price(amount)', 'price(amount, regions.CURRENCY[REGION])')})

    def passed(self, root):
        code = ('import inspect\nfrom billing import format, regions\n'
                'assert all(p.default is inspect.Parameter.empty for p in inspect.signature(format.price).parameters.values())\n')
        for kind, region in self.places:
            code += (f'from billing.{kind} import {kind}_line\nassert {kind}_line("x", 3) == "x: 3.00 {self.money[region]}"\n'
                     f'regions.CURRENCY["{region}"] = "XXX"\nassert {kind}_line("x", 3) == "x: 3.00 XXX"\n')
        return len(get(root, 'docs/formats.md').strip()) > len(self.doc.strip()) and runs(root, code)


TASKS = {'ship': Ship, 'limits': Limits, 'currency': Currency}
