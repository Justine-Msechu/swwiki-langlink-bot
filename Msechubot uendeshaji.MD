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

1. Upload from your Mac, as one line:
   ```
   scp langlink_bot.py youngmd@login.toolforge.org:/data/project/msechubot/langlinkbot/
   ```
2. On Toolforge: `become msechubot`, then `cd langlinkbot`, then
   `take langlink_bot.py`.
3. If `take` fails because of permissions: as `youngmd`, run `chmod 660` on the
   file, then `become` and `take` again.

## Notes

- **Never share or upload `user-password.py`** (bot password
  `MsechuBot@MsechuBot`).
- The bot never overwrites a Swahili sitelink that already exists.
  **MGONGANO** (conflict) usually means two Swahili articles about the same
  subject (e.g. *Abdullatif Abdalla* / *Abdilatif Abdalla*). Fix it by turning
  one into a redirect.
