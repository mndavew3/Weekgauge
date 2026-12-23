# Weekgauge

If you're interested in making Claude Code more efficient, this repository is probably for you.

An unofficial tool for Claude Code. Not affiliated with or endorsed by Anthropic.

At Lulhaven, we invest in making Claude Code as efficient as possible. But how do you know you've become more efficient? How do you find an unbiased gauge? Where are the numbers? Weekgauge helps quantify the efficiency.

Weekgauge reads the records Claude Code already keeps on your computer and shows you, week by week.

## Numbers you can compare

The top of the page has two numbers. Each has the same definition for everybody. Neither is adjusted for how hard your prompts were, and the kind of work you do still moves them.

| Number | What it is | Better |
|---|---|---|
| **Setup** | Tokens read on the first step of a new chat. | lower |
| **Weight per step** | Tokens read per model call. | lower |

Both come from your records and cost nothing to get. Before you set your number next to someone else's, read [how each number is computed](#how-the-numbers-are-computed).

A third number, a score from identical jobs run with and without your setup, is still being tested.

## Your weekly scorecard

Under the two numbers, four boxes show your latest full week in four areas. Each one says better, worse or no real change, against the week before and against the four full weeks before. It also names the part of the page with more detail, and the line above the boxes names what got worse.

| Area | What is counted | What lowers it |
|---|---|---|
| **Setup** | Tokens read on the first step of a new chat. | Shorter CLAUDE.md and rules files; fewer skills, plugins and MCP servers. |
| **Trips** | Steps in a typical prompt. | Saying which files you mean and what you want back. |
| **Weight per step** | Tokens read per model call. | Starting a new chat or compacting sooner; keeping large files and long output out of the chat. |
| **Redos** | How often you interrupted Claude, per 100 prompts. | Saying what a finished result looks like first; agreeing on a plan for anything large. |

![The two blocks at the top of the page, from one PC](docs/numbers.png)

Interruptions are only a part of the times you had to put Claude right. If you keep your own note of corrections in an SQLite database, the Redos box can use that instead. Add this to `config.json`; the query returns a time, a number of corrections and a number of messages, and a time with no zone is read as UTC:

    "redos": {"sqlite": "~/notes.db", "query": "SELECT sent_at, was_correction, 1 FROM messages"}

The query stays in your own settings file. A page made with `--share` shows only the numbers it gave.

## How the numbers are computed

This is the first version. Nobody else has checked these definitions yet.

**Tokens read** is everything Claude takes in on one call: new input, input saved to the cache and input read from the cache, each token counted once. What Claude writes back isn't counted. These are not the standard tokens used further down the page.

**Setup** is the typical number of tokens read on the first step, over the new chats you typed in. Your first message is part of it.

**Weight per step** is the typical number of tokens read on one model call, over every call in the chats you typed in and in their helpers.

**Typical** means the geometric mean here: a few very large values move it less than they would move a plain average.

**Which days.** "Compare" uses the last 28 days of records. "Your week" uses the same two definitions on one week at a time: the latest full week, the week before it, and the four full weeks before it. A week needs five new chats before its setup is called better or worse. Better or worse appears only when the ranges of the two figures do not overlap. Trips is the steps of a typical prompt, with the mix of short and long prompts held the same.

**When two people's numbers are not comparable**

- **Either number:** when they use different models or different versions of Claude Code. Both change what gets loaded, and the model decides how much room a chat has.
- **Either number:** when they do very different kinds of work, such as short questions in one case and long jobs on large files in the other.
- **Setup:** when one mostly starts Claude in a folder with large rules files or many tools and the other doesn't, or when one often pastes long text into the first message.
- **Weight per step:** when one lets chats grow long and the other starts new ones often, or one hands much more work to helpers. That is a real difference in habit, but it also follows from the kind of work.
- **Trips and Redos** are for comparing you with yourself, not with other people.

## Real results from one PC

These pictures come from one of our PCs. They were made with `--share`, which leaves out every name, so folders show up as "project A", "project B" and so on. Your numbers will be different.

**What Claude reads before it does any work, per folder.** We call this the floor. In project A it climbed for weeks, then dropped.

![Floor per project over time](docs/floor.png)

**What each added part costs at every step.** A few thousand tokens doesn't sound like much until you multiply it by every step in a month.

![Cost of each added part](docs/parts.png)

**One folder next to another.** The number in brackets is the range the true figure is likely to be in. Here the floors differ, but the cost of a typical prompt doesn't differ clearly.

![Folder comparison](docs/folders.png)

**The weekly trend.** Green and red marks appear only when a change is bigger than the normal ups and downs.

![Weekly trend](docs/trend.png)

## Try it without your own data

You need Python 3.9 or newer. There is nothing else to install.

    git clone https://github.com/mndavew3/Weekgauge
    cd Weekgauge
    python3 -m weekgauge demo demo
    python3 -m weekgauge --data demo/data update --page

Then open `demo/data/weekgauge.html`. On Windows, type `py` instead of `python3`.

The demo uses made-up records with one improvement and one step backwards hidden in them, so you can see how each one looks:

![The full page, made from made-up records](docs/demo-page.png)

## Use it on your own records

    python3 -m weekgauge init --week-start monday --hour 0
    python3 -m weekgauge update --page

That writes `weekgauge.html` in a folder called `.weekgauge` in your home folder. Open it in your browser.

| Command | What it does |
|---|---|
| `init` | Writes a settings file with the day and hour your week starts. |
| `update --page` | Reads your records, saves the figures and writes the page. |
| `weeks` or `week 2026-01-05` | Shows the figures as text. |
| `change "removed six skills"` | Notes a change you made, so the page can show before and after. Add `--at 2026-01-05T14:00` for an earlier one. |
| `page --open` | Writes the page again and opens it. |
| `page --share` | Writes a page with nothing private on it. Works with `update`, `weeks`, `week` and `export` too. |
| `export figures.csv` | Saves every figure for your own charts. |
| `check` | Tests whether the ranges hold up on your own weeks. Add `--save` to keep the result. |

Three more commands are optional. They run your own `claude` command, so **they use your tokens**:

| Command | What it does |
|---|---|
| `floor --model MODEL --folder FOLDER` | Measures what each part of your setup costs. It starts Claude with almost nothing and adds one part at a time. That takes twelve short runs. |
| `grade --model MODEL` | Asks Claude how difficult a sample of your prompts was, so you can compare weeks with harder and easier work. |
| `bench run --model MODEL` | Runs the same six small jobs each time and checks the answers. |

**Run `update` at least once a month.** Claude Code deletes old records after a number of days (its setting is called `cleanupPeriodDays`). Once Weekgauge has saved a week, that week stays.
You can also have your computer run it every day:

- **Linux:** run `crontab -e` and add `15 7 * * * cd /path/to/weekgauge && python3 -m weekgauge update --page`
- **macOS:** the same line works if cron is allowed to read your home folder. If it isn't, use a launchd agent that runs `python3 -m weekgauge update --page` from this folder.
- **Windows:** in Task Scheduler, create a daily task that starts `py` with `-m weekgauge update --page`, and set "Start in" to this folder.

## Where things are

Claude Code keeps its records in `.claude/projects` in your home folder. On Windows that is `%USERPROFILE%\.claude\projects`. If you set `CLAUDE_CONFIG_DIR`, Weekgauge looks there.
You can also point to a folder with `--records FOLDER`. Weekgauge only reads your records and never changes them.

Its own files go in `.weekgauge` in your home folder. Use `--data FOLDER` or set `WEEKGAUGE_DATA` to put them somewhere else.

## How to read the page

- **Step:** one call to the model. One prompt can set off many steps, and Claude reads the whole conversation again at each one.
- **Helper:** an agent that Claude starts to do part of the work.
- **Standard tokens:** some tokens cost more than others, so we weigh them. New input counts as 1, saving to the cache as 1.25 (2 for the one-hour cache), reading from the cache as 0.1, and
  output as 5. We use the same weights for every model. That way a week doesn't look better only because you switched models.
- **Typical prompt:** what one message from you usually sets off. One giant job can't throw it off. We also keep the mix of short and long prompts the same from week to week. It equals steps times
  tokens per step, so you can see which one moved.
- **Range:** the true figure should be inside it nine times out of ten.
- **Improved or regressed:** the week's range and the range of the four full weeks before it don't overlap. If they do overlap, the page says "within noise".
- **CAN'T SAY:** the difference is too small to be sure, or the signs disagree. For example, prompts used fewer tokens but you had to correct Claude more often.

## What it can't tell you

- **Whether the work was any good.** Doing less looks efficient. Look at the corrections and interruptions next to the cost.
- **Small changes.** Real weeks go up and down a lot. You often need a change of a quarter or more before it shows. "CAN'T SAY" doesn't mean nothing changed.
- **What caused a change.** Before and after shows what happened around a change. Something else may have done it, including a new model or a new version of Claude Code. The page marks those weeks.
- **How hard your prompts were, unless you run `grade`.** A short "go ahead" can start a huge job. Even then, the grades are a model's opinion.

A few more things to know:

- A few very large jobs can use much of your tokens, and the typical prompt barely shows them. That is why their share and the week's total sit next to it.
- If you split the same work into more, smaller messages, the typical prompt goes down and you save nothing. The week's total will tell you.
- A gain that lasts disappears from the four-week comparison after a while, because those four weeks now include it. The page also compares with your first four full weeks.
- With this many figures, one will sometimes change color by luck. Wait for a second week before you trust it.
- Parts of your setup affect each other, so `floor` can show a part with a minus sign. The total is still right.
- The cost of a compaction itself isn't counted, because the records don't say what it was.
- Chats started by another chat or a script may be counted as yours if the record doesn't say who started them.
- The format of these records isn't official, so an update to Claude Code could break this.

## Privacy

**Weekgauge doesn't send your data anywhere.** It has no tracking, and the page loads nothing from the internet.

The three optional commands are the exception, because they start your own `claude` command under your own account:

- `grade` sends the text of some of your prompts, plus up to 600 characters of what Claude said just before each one.
- `floor` and `bench run` send short fixed texts from this program, along with whatever your setup always sends, such as your rules files and memory. Your hooks will run for real.
- `bench run` lets Claude read, search and write files in a new temporary folder, with no command line and no web. The folder isn't sealed off from the rest of your computer. One check runs a small Python file
  that Claude has fixed.

Weekgauge saves counts, times, folder paths, model names and the notes you write about your own changes. It never saves the text of a prompt or an answer.

The normal page shows folder names and your notes. Use `--share` for anything you want to post. It builds the page from a short list of things that are allowed: numbers, dates, public model names and the program's own
words. Folders become "project A" and your notes become "change 1". Your dates and amounts are still there, so take a look before you post it.

## Settings

Everything here is optional. The settings are in `config.json` in the `.weekgauge` folder.

| Setting | What it's for |
|---|---|
| `week_start_day`, `week_start_hour` | Set these to when your usage limit resets, if you want your weeks to match. |
| `timezone` | A name such as `"Europe/Paris"`. Leave it as `null` to use your computer's time. On Windows, names need Python's `tzdata` package. |
| `skip_folders` | Chats started in these folders don't count as your prompts. |
| `min_prompts`, `min_days` | How many prompts a week needs before it gets figures (50), and how many days before other weeks are compared with it (3). |
| `weights` | What each kind of token counts for. |
| `stretch` | How much wider to make every range. `check` works out the right number for you. |
| `sources` | Your own notes about changes and corrections, if you keep them. |
| `redos` | Your own query for corrections, for the Redos box. See "Your weekly scorecard". |

**If you keep your own notes.** Claude Code's records don't say what you changed or which messages were corrections. If you have that in an SQLite database or a CSV file, you can tell Weekgauge where it is. See
[the database example](examples/config-with-database.json) and [the CSV example](examples/config-with-csv.json). Without it, those figures say "not available". Weekgauge won't guess.

**If you want dollars.** Prices change, so none are built in. Copy [this example](examples/prices.example.json) to `prices.json` in the `.weekgauge` folder and fill in the current prices.

## Other tools worth a look

We looked these up in December 2026 and read about them, but didn't try them.

- [ccusage](https://github.com/ccusage/ccusage): cost and tokens per day, week, month and chat, in your terminal.
- [CodeBurn](https://github.com/getagentseal/codeburn): covers many coding tools, compares two models, and shows how often an edit worked the first time.
- [token-tracker](https://github.com/pepperonas/token-tracker): a live dashboard with this week next to last week.
- [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor): watches your use live and warns you.
- [token-dashboard](https://github.com/nateherkai/token-dashboard): cost per prompt, by tool and by file.
- [agent-context-cost](https://github.com/GroMarketing/agent-context-cost) and [Claude-Context-Audit](https://github.com/iakacer/Claude-Context-Audit): what your skills, rules and tools take up before you type.
- [claudecode_swebench](https://github.com/jimmc414/claudecode_swebench): runs a large public test set again and again to see if results change.

We made Weekgauge because we didn't see these things in their descriptions: a clear "too close to call", a before and after for changes you made yourself, and the floor of each folder over time.

## Has it been tested?

On Linux with Python 3.12 and Claude Code 2.1.353, yes. It's written to work on macOS and Windows too, but **nobody has tried it there yet**. If you do, please tell us how it went.

To run the tests, which use made-up records only:

    python3 -m unittest discover -s tests

## License

MIT. You can use, change and share it, as long as you keep the copyright line. See [LICENSE](LICENSE).
