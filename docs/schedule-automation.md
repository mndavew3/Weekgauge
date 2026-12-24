# Desktop icon and schedule automation

Claude Code can put a Weekgauge icon on your desktop, set Weekgauge to update itself once a week just after your Claude usage limit resets, or both. This is optional. Installing Weekgauge adds no icon and schedules nothing.

## The prompt

Copy all of it and paste it into Claude Code on your computer: the desktop app, the VS Code or JetBrains extension, or the terminal. You don't have to type any commands or download Weekgauge first. If Claude can't find it, it asks before downloading it. To see your numbers later without commands, choose the desktop icon and open it.

```
Set up Weekgauge for me. Ask whether I want a desktop icon, an automatic weekly
run, or both, and set up only what I choose.

Before you change anything, show me every file, scheduled task and setting you
will create or change, and wait for my yes. Set it up for my user account only.
If anything needs administrator rights, stop and tell me.

1. Find Weekgauge: a folder holding the "weekgauge" Python package
   (https://github.com/mndavew3/Weekgauge). Look in the usual places, then ask
   me. If I don't have it, ask before downloading it.

2. Weekgauge's data folder is ~/.weekgauge unless I say otherwise. If I use
   another one, put --data FOLDER before the command everywhere below.

3. Desktop icon. Put a "Weekgauge" icon on my desktop that runs
   "python -m weekgauge update", then "python -m weekgauge page --open", from
   the Weekgauge folder, and leaves no command window open. If either fails,
   show me why. Use weekgauge/icon.png (icon.ico on Windows) as its picture:
   a .desktop file on Linux, a small app on macOS, a shortcut on Windows. If an
   icon of that name is already there, leave it and tell me.

4. Weekly run. Ask me for the day and time my weekly limit resets, as /usage
   shows it. Don't guess. Use my limit week, not the calendar week.
   - No stored weeks yet: set week_start_day and week_start_hour to my reset, in
     local time, rounded up to the whole hour. With no config.json there,
     "python -m weekgauge init --week-start DAY --hour N" writes one.
   - Weeks already stored: leave its settings alone, because Weekgauge will not
     run if the week start changes. Tell me if its week and my reset differ.

5. For the weekly run, write a small script and have the computer's own
   scheduler (a systemd user timer or cron, launchd, or Windows Task Scheduler)
   run it every hour. Not a Claude Code timer or cloud task. Use full paths.
   The script:
   - is due once a week, from my reset time, kept as a UTC time so that clock
     changes don't move it. If Weekgauge's week begins within a day after that,
     it waits for it, so the finished week gets counted;
   - does nothing if it has already succeeded for that week;
   - runs "python -m weekgauge update --page" from the Weekgauge folder, with
     the same Python you tested with, and opens no windows;
   - shows a desktop notification saying whether it worked and where the page is;
   - records the week as done only on success, and logs any failure;
   - if Weekgauge is gone, tells me once how to remove the task, then stays quiet;
   - never downloads or updates anything.

On Windows, also: use py or pythonw.exe from the real Python install, never the
Microsoft Store python or python3 shortcuts; give the scheduled task a start-in
folder, and let it run on battery and catch up a missed start; ask me whether
the notification appeared; and don't delete a test page while the browser may
still be opening it.

Neither the icon nor the weekly run may use any tokens: never call Claude from
them, and never run Weekgauge's grade, floor, bench or score commands.

6. Test what you set up. For the weekly run, try a new week and an ordinary hour
   with a separate test record, so no real week is marked done, and run one test
   through the scheduler itself so we know the notification appears. Show me the
   results.

7. Save the removal steps in a file, show them to me, and tell me where the file
   is. Removing must undo everything you created or changed, with one exception:
   if weeks have been stored since you set Weekgauge's week settings, leave those
   settings, because Weekgauge will not run if they change. Keep my Weekgauge
   data.
```

## What it changes on your computer

Claude shows you the full list first and waits for your yes. Expect:

- for the icon: one desktop icon, and a small launcher file if your system needs one
- for the weekly run: a small script, a record of the last week it ran, and one entry in your computer's own scheduler
- Weekgauge's week start day and hour, only if you choose the weekly run and no weeks are stored yet
- a file with the removal steps

On Windows, the first double-click may ask which app opens .html files. Pick your web browser. The icon shows nothing while it works (43 seconds the first time in our trial), and the notification says it comes from Windows PowerShell.

## What it costs

Setting it up uses tokens once, for the conversation with Claude. The icon and the weekly run use none. In our trials, setting up both took about 730,000 raw tokens on Linux, and between 570,000 and 1,750,000 on Windows 11 (everything read and written, cache included). The weekly run alone took about 580,000 on Linux, and removing took about 190,000 to 340,000.

## How to remove it

Ask Claude where it saved the removal steps, or paste this: `Remove what you set up for Weekgauge, following the removal file you saved.`

## What has been tested

Trials on 23 December 2026 with Claude Code and Claude Sonnet 5.6, made-up records. Linux with a KDE desktop: the icon and the weekly job, then the weekly job again after a correction to the prompt. Windows 11, twice, the second time with the prompt as it reads now: the icon and the weekly job were set up and ran, and the removal line took them away. With the settings file broken on purpose, a double-click on the icon showed a message saying why. That double-click was made by a script moving the mouse, not by a person. Not tried on macOS.
