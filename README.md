# Weekgauge

**[Desktop icon and schedule automation](docs/schedule-automation.md)**: see your numbers without typing commands, by pasting one prompt into Claude Code.

If you're interested in making Claude Code more efficient, this repository is probably for you.

An unofficial tool for Claude Code. Not affiliated with or endorsed by Anthropic.

At Lulhaven, we invest in making Claude Code as efficient as possible. But how do you know you've become more efficient? How do you find an unbiased gauge? Where are the numbers? Weekgauge helps quantify the efficiency.

Weekgauge reads the records Claude Code already keeps on your computer and shows you, week by week, what your prompts set off: how many tokens and steps, and whether that got better or worse.

## Numbers you can compare

The top of the page has up to three numbers. Each has the same definition for everybody. None is adjusted for how hard your prompts were, and the kind of work you do still moves Setup and Weight per step. Setup and Weight per step show the week before in smaller blue type and the latest full week in green. The score shows the run before and the latest run the same way.

| Number | What it is | Better |
|---|---|---|
| **Score** | Your setup against plain Claude Code on the same three small jobs. Plain is 100. Optional. | higher |
| **Setup** | Tokens read on the first step of a new chat. | lower |
| **Weight per step** | Tokens read per model call. | lower |

Setup and Weight per step come from your records and cost nothing to get. The score has to be run, and it uses your tokens: see [The score](#the-score). Before you set your number next to someone else's, read [how each number is computed](#how-the-numbers-are-computed).

**Is my number good?** The score has a fixed reference: plain Claude Code is 100, on those three jobs only. It is not a rating of your setup as a whole. For Setup there is one reference: if you have run the optional `floor` command, the page shows "plain: N" beside your number. That is what plain Claude Code reads on its first step, with nothing of yours added. If you haven't, the page tells you how to get it. Weight per step has no reference figure.

To compare Setup and Weight per step with another person, set your two numbers next to theirs, check the models, versions and ranges shown under them, and divide. A Setup of 30 thousand against 60 thousand means half the tokens read at the start of a chat. If the two likely ranges overlap, don't call it a difference.

## The score

This is version 1, not yet validated by others.

The Weekgauge Score puts your setup next to Claude Code with nothing of yours added, on the same jobs. It is optional, and it uses your tokens:

    python3 -m weekgauge score --model MODEL

**The jobs.** The program writes three small projects into a temporary folder, the same every time:

- fix a bug that a ticket describes, and note the fix in the change log;
- check 14 settings files against a policy, correct the ones that break it, and list them;
- give a function a new argument, and pass it from every place that calls it.

Code decides pass or fail. Each job took Claude about 13 to 26 turns in our runs.

**The two sides.** Every job runs once with your setup and once with plain Claude Code: same model, same Claude Code version, your own sign-in, and the same five file tools (read, edit, write, find and search files).

- **Your setup** is what you have set for all your folders: settings (the effort level among them), CLAUDE.md and rules files, hooks, plugins and automatic memory. The jobs run in a temporary folder, so the settings and CLAUDE.md of your projects take no part.
- **Plain** switches off your settings (`--setting-sources ""`), your hooks, your CLAUDE.md and rules files, and automatic memory. Claude Code's own instructions stay. Settings that an administrator manages still apply. If your sign-in comes from a line in your settings file, plain cannot sign in, and you get no score.

**The formula.**

    score = 100 x geometric mean over the jobs of (plain standard tokens / your standard tokens)
                x (your jobs passed / plain jobs passed)

Plain is 100. Higher is better. A score of 50 with every job passed means your setup used about twice the standard tokens of plain Claude Code. A standard token is explained under "How to read the page"; the score always uses those weights, even if you changed yours. If plain passes no job, there is no score.

**Warm cache.** Each job is a new chat. It opens with one short message ("Reply with the one word OK.") that is not counted, so your setup is already in Claude's cache when the job arrives, as it is for every message after the first in a chat of your own.

**Rounds and spread.** Every job runs both ways three times (`--rounds`, at least 2), and the two sides take turns going first. Each round gives a score. You see the middle one, with the lowest and the highest. **A gap between two scores that is inside the spread is not a real difference.** The spread only shows how much a second run of the same jobs moves the number. Other jobs could move it more.

**Comparing two scores** works only when the job set code, the model and the Claude Code version are the same. All three are shown with the score, with the number of jobs passed.

**What is not in the score**

- MCP servers and the browser link are off on both sides, because they could give Claude a command line or the web. The jobs have no way to use your skills or helpers either, and Claude is not given their lists. So what all of these add is not counted.
- The opening message is not counted, so neither is the cost of saving your setup to the cache when a chat starts. If your setup is large, that cost is real, and Setup shows its size.
- Model calls that your hooks start on their own are not in Claude Code's count for the chat.
- Quality beyond pass or fail, and your own kind of work. A part of your setup that helps on hard work can still lower the score on three small jobs. A low score for a large setup is a true result for these jobs, and no more than that.

**What a run costs.** Our one full run (3 jobs, both ways, 3 rounds, 18 chats, Claude Sonnet 5.6, Claude Code 2.1.353) took 2,239,414 raw tokens, which is 767,122 standard tokens. In that run a chat of ours with our setup read about 25 thousand tokens at its first step, and a plain one about 6 thousand. Our Setup number is much larger than 25 thousand, mostly because of what the score leaves out. A larger setup uses more. To try one job both ways first, add `--only ship`; ours took 231,032 raw tokens. Each chat has a spending stop of 3 US dollars.

**Safety.** Your hooks really run in your setup's chats, and can do whatever they do. Claude gets no command line and no web tool, but the temporary folder is not sealed off from the rest of your computer. The checks run the code that Claude changed. The chats stay in your Claude Code records as chats nobody typed in, so they count in your week's totals.

## Your weekly scorecard

Under the two numbers, four boxes show your latest full week in four areas. Each one says better, worse or no real change, against the week before and against the four full weeks before. It also names the part of the page with more detail, and the line above the boxes names what got worse. Setup and Weight per step have their own week by week history on the page, with the same definitions as their boxes.

| Area | What is counted | What lowers it |
|---|---|---|
| **Setup** | Tokens read on the first step of a new chat. | Shorter CLAUDE.md and rules files; fewer skills, plugins and MCP servers. |
| **Trips** | Steps in a typical prompt. | Saying which files you mean and what you want back. |
| **Weight per step** | Tokens read per model call. | Starting a new chat or compacting sooner; keeping large files and long output out of the chat. |
| **Redos** | How often you interrupted Claude, per 100 prompts, or the count from your own Redos query. | Saying what a finished result looks like first; agreeing on a plan for anything large. |

![The two blocks at the top of the page, from one PC](docs/numbers.png)

Interruptions are only a part of the times you had to put Claude right. If you keep your own note of redos in an SQLite database, the Redos box can use that instead. Add this to `config.json`; the query returns a time, a number of corrections and a number of messages, and a time with no zone is read as UTC:

    "redos": {"sqlite": "~/notes.db", "query": "SELECT sent_at, was_correction, 1 FROM messages"}

The query stays in your own settings file. A page made with `--share` shows only the numbers it gave.

This is a different count from "times you corrected Claude", further down the page, which comes from your labelled messages (the `sources` setting). The page names each one by where it comes from.

### The verdict for your latest full week

Lower on the page, "Your latest full week" says MORE efficient, LESS efficient or CAN'T SAY. It looks at one thing: what a typical prompt cost in standard tokens, against the four full weeks before. The four boxes count other things, so the line above them can say nothing got worse while the verdict says LESS efficient, or a box can read worse in a MORE efficient week.

- **MORE efficient** or **LESS efficient:** the typical prompt cost clearly less, or clearly more.
- **CAN'T SAY:** the difference is within the normal ups and downs; there are not four full weeks to compare with; the week's total tokens, or the share of the biggest jobs, moved more than 20% the other way; or a prompt that used fewer tokens came with more corrections, interruptions or repeated helper jobs.

## How the numbers are computed

This is the first version. Nobody else has checked these definitions yet.

**Tokens read** is everything Claude takes in on one call: new input, input saved to the cache and input read from the cache, each token counted once. What Claude writes back isn't counted. These are not the standard tokens used further down the page.

**Setup** is the typical number of tokens read on the first step, over the new chats you typed in. Your first message is part of it.

**Weight per step** is the typical number of tokens read on one model call, over every call in the chats you typed in and in their helpers.

**Typical** means the geometric mean here: a few very large values move it less than they would move a plain average.

**Likely range** under each of the two numbers: the true figure should be inside it about nine times out of ten. It is worked out from how much the days differ, and needs at least five values from three days.

**Plain** is the first step of Claude Code with its own instructions, built-in tools and built-in skills, and none of your files, plugins, MCP servers, hooks or memory. The `floor` command measures it with a one-word question, so your own Setup also differs by the length of your first message.

**Behind these numbers**, the page lists the models and Claude Code versions of the model calls in those 28 days, on a shared page too.

**Which days.** Setup and Weight per step under "Compare" use the last 28 days of records. "Your week" uses the same two definitions on one week at a time: the latest full week, the week before it, and the four full weeks before it. A week needs five new chats before its setup is called better or worse. Better or worse appears only when the ranges of the two figures do not overlap. Trips is the steps of a typical prompt, with the mix of short and long prompts held the same.

**When two people's numbers are not comparable**

- **Either number:** when they use different models or different versions of Claude Code. Both change what gets loaded, and the model decides how much room a chat has.
- **Either number:** when they do very different kinds of work, such as short questions in one case and long jobs on large files in the other.
- **Either number:** when their `skip_folders` settings differ, because that changes which chats are counted.
- **Setup:** when one mostly starts Claude in a folder with large rules files or many tools and the other doesn't, or when one often pastes long text into the first message.
- **Weight per step:** when one lets chats grow long and the other starts new ones often, or one hands much more work to helpers. That is a real difference in habit, but it also follows from the kind of work.
- **Trips and Redos** are for comparing you with yourself, not with other people.

## Real results from one PC

These pictures come from one of our PCs. They were made with `--share`, which leaves out every name, so folders show up as "project A", "project B" and so on. Your numbers will be different.

**The score.** One full run on this PC gave **54**: three rounds, which went from 54 to 56, with all 9 jobs passed on each side (Claude Sonnet 5.6, Claude Code 2.1.353). On the same jobs, plain Claude Code used a little over half as many standard tokens as our setup. The score is the first box in the picture near the top of this page.

**What Claude reads before it does any work, per folder.** We call this the floor. In project A it climbed for weeks, then dropped. Most of these cards go by the read right after a compaction, when Claude has shortened a long chat. That is not the Setup number, which counts only the first step of a new chat. A read after a compaction also holds a summary of the chat so far, so it is larger than the floor and can move when your setup has not.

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

The demo uses made-up records with two changes hidden in them: an improvement from its 7th week and a step back from its 11th. The boxes at the top look only at the latest week, which comes after both, so they can say "no real change". You see the two changes under "Where something changed" and in the week by week charts:

![The full page, made from made-up records](docs/demo-page.png)

## Use it on your own records

Good to know first: a week needs 50 prompts, with at least 5 of each usual length, before a page can be built. The options --records and --data go before the command. Where a page says weekgauge floor, bench or change, run python3 -m weekgauge with that word. In the floor and parts tables, steps counts main-chat steps only. The plain figure beside Setup is not the plain of the score, which has only five file tools.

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

Four more commands are optional. They run your own `claude` command, so **they use your tokens**:

| Command | What it does |
|---|---|
| `floor --model MODEL --folder FOLDER` | Measures what each part of your setup costs. It starts Claude with almost nothing and adds one part at a time. That takes twelve short runs. |
| `grade --model MODEL` | Asks Claude how difficult a sample of your prompts was, so you can compare weeks with harder and easier work. |
| `bench run --model MODEL` | Runs the same six small jobs each time and checks the answers. |
| `score --model MODEL` | Runs three jobs with your setup and with plain Claude Code, and gives the Weekgauge Score. `score` alone shows the stored score and uses no tokens. |

**What they can cost.** The code sets no limit in tokens. It does give every call a spending stop of 1 US dollar (3 dollars for each chat of score) (`--max-budget-usd 1`), which Claude Code counts at API prices, so a call can end a little above it. On a subscription the calls use your usage limit.

| Command | Calls | What is sent or read | Spending stops added up |
|---|---|---|---|
| `floor` | 12 short runs | Each run answers a one-word question with more of your setup loaded, up to about what a new chat of yours reads. | 12 dollars |
| `grade` | One for every 20 prompts. By default up to 60 prompts from each of 6 weeks, so 18 calls at most. | Up to 2,000 characters of each prompt and 600 characters of what Claude said before it. | 18 dollars with the defaults |
| `bench run` | 6 jobs (1 with `--only`) | Each job is a small task that takes several steps, each reading your setup again. | 6 dollars |
| `score` | 18 chats of two messages (2 chats with `--only`; 6 more for each round above 3) | A one-word opening message, then a job that reads several files and changes some. | 54 dollars with 3 rounds |

These stops are upper limits, not estimates of what a run uses.

**Run `update` at least once a month.** Claude Code deletes old records after a number of days (its setting is called `cleanupPeriodDays`). Once Weekgauge has saved a week, that week stays.
### Have it run each week

Claude Code can set this up for you, with a desktop icon if you like: see [Desktop icon and schedule automation](docs/schedule-automation.md). It lists every change, waits for your yes and saves the removal steps. Setting it up uses some tokens once. The weekly run uses none.

If you'd rather do it by hand, have your computer run it every day:

- **Linux:** run `crontab -e` and add `15 7 * * * cd /path/to/Weekgauge && python3 -m weekgauge update --page`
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
  cost per step, so you can see which one moved.
- **Three figures "per step":** **Weight per step** is tokens read on every model call, helpers included, each token counted once. **Cost per step** is the standard tokens of a typical prompt divided over its steps, so what Claude writes counts too. **Average read per step, main chat only** is a plain average and leaves helpers out.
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

The four optional commands are the exception, because they start your own `claude` command under your own account:

- `grade` sends the text of some of your prompts, plus up to 600 characters of what Claude said just before each one.
- `floor` and `bench run` send short fixed texts from this program, along with whatever your setup always sends, such as your rules files and memory. Your hooks will run for real.
- `score` sends short fixed texts and made-up project files from this program, once along with whatever your setup always sends and once without it. The tools and limits are those of `bench run`, described below. It keeps numbers, the model, the version and the job set code.
- `floor` has to load your tools and MCP servers to count them, so Claude has them in those runs. It is asked for one word only. It starts in the `dontAsk` permission mode, so nothing runs that your own permission rules don't already allow.
- `bench run` lets Claude read, search and write files in a new temporary folder. Claude gets no command line, no web tool and no MCP servers, and the browser link is off. So bench results show your setup without its MCP servers, and runs made before this change may have had them. Your hooks still run and can do whatever they do. The folder isn't sealed off from the rest of your computer. One check runs a small Python file
  that Claude has fixed.

Weekgauge saves counts, times, folder paths, model names, version numbers and the notes you write about your own changes. It never saves the text of a prompt or an answer.

The normal page shows folder names and your notes. Use `--share` for anything you want to post. It builds the page from a short list of things that are allowed: numbers, dates, public model names, version numbers and the program's own
words. Folders become "project A" and your notes become "change 1". Your dates and amounts are still there, so take a look before you post it. So are the day and hour your week starts. If you set them to the moment your usage limit resets, people can see that.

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

On Linux with Python 3.12 and Claude Code 2.1.353, yes. The score has had one full run, on one PC, with one model. On a Windows 11 test machine, the tests, the demo page and the setup prompt work; the four optional commands that use tokens have not been tried there. It's written to work on macOS too, but **nobody has tried it there yet**. If you do, please tell us how it went.

To run the tests, which use made-up records only:

    python3 -m unittest discover -s tests

## License

MIT. You can use, change and share it, as long as you keep the copyright line. See [LICENSE](LICENSE).
