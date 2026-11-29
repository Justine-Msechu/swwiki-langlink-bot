# MsechuBot on Toolforge

MsechuBot is approved on Wikidata
([request](https://www.wikidata.org/wiki/Wikidata:Requests_for_permissions/Bot/MsechuBot))
and runs every day on [Toolforge](https://toolforge.org), Wikimedia's free
hosting for bots.

| | |
|---|---|
| Tool | `msechubot` |
| Bot folder | `/data/project/msechubot/langlinkbot/` (`~/langlinkbot` once you are the tool) |
| Python environment | `~/langlinkbot/venv/` |
| Job | `langlinkbot`, every day at 02:17 UTC (05:17 Tanzania time) |
| Logs | `~/langlinkbot.out` (results) and `~/langlinkbot.err` (messages) |
| Reports and skip list | `~/langlinkbot/ripoti_….csv`, `~/langlinkbot/zilizorukwa.tsv` |

The job runs:

```
cd ~/langlinkbot && (git pull --ff-only || echo "git pull FAILED: running the old code") && venv/bin/python3 langlink_bot.py --limit 100 --apply
```

It first fetches the newest code from GitHub (`git pull --ff-only`), so
anything pushed to GitHub is used in the next morning's run. `--ff-only` refuses
anything unusual, such as a conflict, instead of mixing files. If the pull
fails, the log says `git pull FAILED: running the old code` and the bot runs
with the code it already has. This needs the folder to be a git copy (Option B
below); until then the pull just fails and the old code runs.

**Because pushes go live automatically, test every change on your Mac before
pushing** (`python3 langlink_bot.py --page "…"` or a `--limit 20` dry run).

It waits for Wikidata's lag (maxlag 5), so a run can take hours. That is
normal.

In the commands below, `SHELLNAME` is your Toolforge shell username.

## What is in the `toolforge/` folder

| File | What it does |
|---|---|
| `jobs.yaml` | The `langlinkbot` job above, written as a file |
| `bootstrap_venv.sh` | Builds `venv/` with pywikibot from `requirements.txt` |

## Everyday commands

```
ssh SHELLNAME@login.toolforge.org
become msechubot
toolforge jobs list                 # see the jobs
tail -n 50 ~/langlinkbot.err        # the bot's messages
cat ~/langlinkbot.out               # results (IMEUNGANISHWA, MGONGANO ...)
toolforge jobs delete langlinkbot   # STOP the bot
toolforge jobs load ~/langlinkbot/toolforge/jobs.yaml   # START it again
```

To copy the reports to your Mac:

```
scp 'SHELLNAME@login.toolforge.org:/data/project/msechubot/langlinkbot/ripoti_*.csv' .
```

## Updating the code

### Option A: copy files with scp (how it works now)

1. From the project folder on your Mac, as one line:
   ```
   scp langlink_bot.py SHELLNAME@login.toolforge.org:/data/project/msechubot/langlinkbot/
   ```
2. On Toolforge: `become msechubot`, then `cd langlinkbot`, then
   `take langlink_bot.py`.
3. If `take` fails because of permissions: as yourself (not the tool), run
   `chmod 660` on the file, then `become` and `take` again.

You must copy each changed file. It is easy to forget one, so after an update
check that Toolforge has the same version as GitHub:

```
md5sum ~/langlinkbot/langlink_bot.py       # on Toolforge
md5 langlink_bot.py                        # on your Mac
```

### Option B: update from GitHub (recommended)

The code is on GitHub at https://github.com/Justine-Msechu/swwiki-langlink-bot.
If the bot folder is a git copy of it, one command updates every file, and
`git status` shows if anything differs.

**Switch over once.** This keeps the password, login cookie, skip list and
reports. The job doesn't need to change, because the folder name stays the
same.

```
become msechubot
toolforge jobs delete langlinkbot                 # pause the bot

git clone https://github.com/Justine-Msechu/swwiki-langlink-bot.git langlinkbot-new
cd ~/langlinkbot
cp -p user-password.py *.lwp zilizorukwa.tsv ripoti_*.csv ~/langlinkbot-new/
diff user-config.py ~/langlinkbot-new/user-config.py   # copy yours over if it differs
cd ~
mv langlinkbot langlinkbot-old
mv langlinkbot-new langlinkbot
chmod 600 langlinkbot/user-password.py

toolforge jobs run gitcheck --image python3.11 --wait --command "git --version"
cat ~/gitcheck.out                    # must show a git version (see below)

toolforge jobs run bootstrap-venv --image python3.11 --wait \
    --command "./langlinkbot/toolforge/bootstrap_venv.sh"
cat ~/bootstrap-venv.out              # last line: pywikibot 11.10.0

toolforge jobs load ~/langlinkbot/toolforge/jobs.yaml  # start the bot again
toolforge jobs list
```

When a run has finished without problems, delete the old folder:
`rm -rf ~/langlinkbot-old`.

**If `gitcheck` shows `git: command not found`:** the job's image has no git,
so the automatic pull would always fail. Then remove the
`(git pull --ff-only || ...) &&` part from the command in
`toolforge/jobs.yaml`, and update by hand with `git pull` as below.

**After that, updates are automatic:** push to GitHub, and the next daily run
fetches the new code before it starts. To use it sooner, or to see what
changed:

```
become msechubot
cd ~/langlinkbot && git pull
```

These are **not** automatic:

- If `toolforge/jobs.yaml` changed: `toolforge jobs load ~/langlinkbot/toolforge/jobs.yaml`
- If `requirements.txt` changed: run the `bootstrap-venv` job above again

`.gitignore` keeps `user-password.py`, the cookie, the reports and `venv/` out
of git, so `git pull` never touches them.

## Setting it up from scratch

Only needed on a new tool, or if the folder is lost.

1. Get a Toolforge account (https://idm.wikimedia.org, then request Toolforge
   membership and add an SSH key at https://toolsadmin.wikimedia.org), and
   create the tool `msechubot` on toolsadmin.
2. Get the code:
   ```
   ssh SHELLNAME@login.toolforge.org
   become msechubot
   git clone https://github.com/Justine-Msechu/swwiki-langlink-bot.git langlinkbot
   ```
3. Make a bot password at https://www.wikidata.org/wiki/Special:BotPasswords
   (logged in as MsechuBot; grants "Edit existing pages" and "High-volume
   editing"), then save it on Toolforge only:
   ```
   cd ~/langlinkbot
   cat > user-password.py
   ('MsechuBot', BotPassword('MsechuBot', 'THE_PASSWORD_YOU_WERE_GIVEN'))
   ```
   Press Enter, then **Ctrl+D**. Then run `chmod 600 user-password.py`.
4. Build `venv/` and start the job, as at the end of Option B above.

## If something goes wrong

- **`toolforge jobs load` rejects a line in `jobs.yaml`:** Toolforge sometimes
  renames options. Check `toolforge jobs run --help` and adjust the file.
- **`python3.11` is no longer offered** (`toolforge jobs images`): use the
  newest `python3.x` image in `jobs.yaml` and in the `bootstrap-venv` command,
  then rebuild `venv/`.
- **Login errors:** check that `user-password.py` has mode 600
  (`ls -l ~/langlinkbot/user-password.py` should show `-rw-------`).
- **Stop the bot at once:** `toolforge jobs delete langlinkbot`.
