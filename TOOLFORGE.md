# Moving the bot to Toolforge

[Toolforge](https://toolforge.org) is Wikimedia's free hosting for bots and
tools. Once the bot is there, it runs every day even when your computer is off.

The bot starts on Toolforge as a **dry run** (no edits). Switch on `--apply`
only after Wikidata has approved the bot (see the README, "Making it run
automatically").

In the commands below, replace:

- `SHELLNAME`: your Toolforge shell username (you choose it in step 1)
- `msechubot`: the tool name, if you choose another one in step 2

## What is in the `toolforge/` folder

| File | What it does |
|---|---|
| `bootstrap_venv.sh` | Installs pywikibot into `pyvenv/` on Toolforge |
| `run_bot.sh` | Runs `langlink_bot.py` in the right folder and deletes reports older than 60 days |
| `jobs.yaml` | The daily schedule: 04:17 UTC, `--limit 200`, dry run |

`requirements.txt` pins pywikibot 11.10.0, the version that was tested.
`.gitignore` keeps the password, the login cookie, caches and reports out of git.

## 1. Get a Toolforge account (once)

1. Create a Wikimedia developer account at https://idm.wikimedia.org
   (it is separate from your Wikipedia login). Choose a **shell username**.
   That is your `SHELLNAME`.
2. Add an SSH key at https://toolsadmin.wikimedia.org (Settings → SSH keys).
   If you don't have one yet, make it on your Mac with:
   ```
   ssh-keygen -t ed25519
   cat ~/.ssh/id_ed25519.pub     # paste this into toolsadmin
   ```
3. On toolsadmin, request membership of the **Toolforge** project. Approval
   usually takes a day or two.

## 2. Create the tool

On https://toolsadmin.wikimedia.org choose **Create new tool**. Name it, for
example, `msechubot`. Its folder will be `/data/project/msechubot`.

## 3. Put the code in a git repository

**Done.** The code is at https://github.com/Justine-Msechu/swwiki-langlink-bot
(MIT license). Toolforge gets the code from git, so updating is a single
`git pull`. Use this link in the bot approval request too.

For reference, this is how it was set up:

1. Create an empty **public** repository on https://gitlab.wikimedia.org or
   GitHub.
2. Upload the project. `.gitignore` already keeps `user-password.py`, `*.lwp`,
   `apicache/` and the reports out.
   ```
   cd ~/Desktop/swwiki-langlink-bot
   git init
   git add .
   git status            # check: user-password.py must NOT be listed
   git commit -m "swwiki language-link bot"
   git remote add origin https://github.com/Justine-Msechu/swwiki-langlink-bot.git
   git push -u origin main
   ```

## 4. Copy the code to Toolforge

```
ssh SHELLNAME@login.toolforge.org
become msechubot              # you are now the tool, in /data/project/msechubot
git clone https://github.com/Justine-Msechu/swwiki-langlink-bot.git langlink
```

## 5. Add the password (on Toolforge only)

Make a **new** bot password for Toolforge, so that you can revoke it on its
own if you ever need to:

1. Go to https://www.wikidata.org/wiki/Special:BotPasswords while logged in as
   **MsechuBot**, and create one named `toolforge` with the same grants as
   before ("Edit existing pages" and "High-volume editing").
2. Still logged in as the tool, create the file and lock it so only the tool
   can read it:
   ```
   cd ~/langlink
   cat > user-password.py
   ('MsechuBot', BotPassword('toolforge', 'THE_PASSWORD_YOU_WERE_GIVEN'))
   ```
   Press Enter, then **Ctrl+D** to save. Then:
   ```
   chmod 600 user-password.py
   ```

## 6. Install pywikibot

```
toolforge jobs images         # check that python3.11 is in the list
toolforge jobs run bootstrap-venv --image python3.11 --wait \
    --command "./langlink/toolforge/bootstrap_venv.sh"
cat ~/bootstrap-venv.out      # the last line should be: pywikibot 11.10.0
```

If the log file is not there, use `toolforge jobs logs bootstrap-venv` instead.

## 7. Test one page

```
toolforge jobs run langlink-test --image python3.11 --wait \
    --command "./langlink/toolforge/run_bot.sh --page 'Adrienne Koch'"
cat ~/langlink-test.out
```

You should see `Adrienne Koch -> Adrienne Koch [2] ingeunganishwa (majaribio)`.

## 8. Start the daily schedule

```
toolforge jobs load langlink/toolforge/jobs.yaml
toolforge jobs list           # langlink-bot should be listed as scheduled
```

Each morning:

- the log is in `~/langlink-bot.out` (errors in `~/langlink-bot.err`)
- the report is in `~/langlink/ripoti_….csv`
- the skip list is in `~/langlink/zilizorukwa.tsv`

To copy the latest report to your Mac:
```
scp SHELLNAME@login.toolforge.org:/data/project/msechubot/langlink/ripoti_*.csv .
```

The skip list starts empty on Toolforge, so the first run checks every
article again. It fills up by itself after that.

## 9. After the bot is approved: switch on editing

In `toolforge/jobs.yaml`, change the command to:
```
  command: ./langlink/toolforge/run_bot.sh --limit 200 --apply
```
Push the change to git, then on Toolforge:
```
become msechubot
cd ~/langlink && git pull
toolforge jobs load toolforge/jobs.yaml
```

## Updating the code later

```
become msechubot
cd ~/langlink && git pull
```

- If `jobs.yaml` changed: `toolforge jobs load toolforge/jobs.yaml`
- If `requirements.txt` changed: run step 6 again

## If something goes wrong

- **`toolforge jobs load` rejects a line in `jobs.yaml`:** Toolforge sometimes
  renames options. Check `toolforge jobs run --help` and adjust the file.
  `filelog` and `emails` are the most likely ones.
- **`python3.11` is not in `toolforge jobs images`:** use the newest
  `python3.x` image in both `jobs.yaml` and step 6, then run step 6 again.
- **Login errors:** check that `user-password.py` has mode 600
  (`ls -l ~/langlink/user-password.py` should show `-rw-------`) and that the
  bot password name is `toolforge`.
- **Stop the bot at once:** `toolforge jobs delete langlink-bot`.
