# MsechuBot: how it runs and how to manage it

**What it does:** links Swahili Wikipedia articles with no language links to
the matching English item on Wikidata (adds a sitelink, or merges a
Swahili-only item into the English item).

| | |
|---|---|
| **Bot** | https://www.wikidata.org/wiki/User:MsechuBot (approved, has the bot flag) |
| **Approval** | https://www.wikidata.org/wiki/Wikidata:Requests_for_permissions/Bot/MsechuBot |
| **Operator** | Justine msechu (Toolforge shell username: `youngmd`) |
| **Toolforge tool** | `msechubot`; files in `/data/project/msechubot/langlinkbot/` |
| **License** | MIT |

## Daily run (Toolforge)

Scheduled job `langlinkbot`, every day at **02:17 UTC** (05:17 Tanzania time):

```
cd ~/langlinkbot && venv/bin/python3 langlink_bot.py --limit 100 --apply
```

It waits for Wikidata's lag (maxlag 5), so a run can take hours. That is
normal.

## Weekly checks

- **Edits:** https://www.wikidata.org/wiki/Special:Contributions/MsechuBot
- **Talk page:** reports from other editors
- **On your laptop:** `python3 kiungo_mkono.py --limit 100`, then handle the
  yellow and red rows by hand

## Common commands

```
ssh youngmd@login.toolforge.org
become msechubot
toolforge jobs list                 # see the jobs
tail -n 50 ~/langlinkbot.err        # the bot's messages
cat ~/langlinkbot.out               # results (IMEUNGANISHWA, MGONGANO ...)
toolforge jobs delete langlinkbot   # STOP the bot
```

To restart it, run this command again:

```
toolforge jobs run langlinkbot --image python3.11 --schedule "17 2 * * *" \
    --command "cd ~/langlinkbot && venv/bin/python3 langlink_bot.py --limit 100 --apply"
```

## Updating the code

### Option A: copy files with scp (how it works now)

1. Upload from your Mac, as one line:
   ```
   scp langlink_bot.py youngmd@login.toolforge.org:/data/project/msechubot/langlinkbot/
   ```
2. On Toolforge: `become msechubot`, then `cd langlinkbot`, then
   `take langlink_bot.py`.
3. If `take` fails because of permissions: as `youngmd`, run `chmod 660` on the
   file, then `become` and `take` again.

Copy every file that changed. To check that Toolforge has the same version as
your Mac, compare `md5sum ~/langlinkbot/langlink_bot.py` (Toolforge) with
`md5 langlink_bot.py` (Mac).

### Option B: update with `git pull` (recommended)

Make `~/langlinkbot` a git copy of
https://github.com/Justine-Msechu/swwiki-langlink-bot, and one command then
updates every file.

**Switch over once.** This keeps the password, login cookie, skip list and
reports. The folder name stays the same, so the job command doesn't change.

```
ssh youngmd@login.toolforge.org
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

toolforge jobs run bootstrap-venv --image python3.11 --wait \
    --command "./langlinkbot/toolforge/bootstrap_venv.sh"
cat ~/bootstrap-venv.out              # last line: pywikibot 11.10.0

toolforge jobs load ~/langlinkbot/toolforge/jobs.yaml  # start the bot again
toolforge jobs list
```

When a run has finished without problems, delete the old folder:
`rm -rf ~/langlinkbot-old`.

**After that, every update is:** push the change to GitHub from your Mac, then:

```
ssh youngmd@login.toolforge.org
become msechubot
cd ~/langlinkbot && git pull
```

- If `toolforge/jobs.yaml` changed: `toolforge jobs load ~/langlinkbot/toolforge/jobs.yaml`
- If `requirements.txt` changed: run the `bootstrap-venv` job above again

More detail: [TOOLFORGE.md](TOOLFORGE.md).

## Notes

- **Never share or upload `user-password.py`** (bot password
  `MsechuBot@MsechuBot`).
- The bot never overwrites a Swahili sitelink that already exists.
  **MGONGANO** (conflict) usually means two Swahili articles about the same
  subject (e.g. *Abdullatif Abdalla* / *Abdilatif Abdalla*). Fix it by turning
  one into a redirect.
