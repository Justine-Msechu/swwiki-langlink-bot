# swwiki language-link bot

A bot that finds Swahili Wikipedia articles **with no language links** (the
author forgot to connect them) and connects them to the matching English
Wikipedia article through Wikidata. It does automatically what the
"Link with page" window does by hand.

It runs every day on Toolforge as
[MsechuBot](https://www.wikidata.org/wiki/User:MsechuBot). For how it runs and
how to manage it (daily job, weekly checks, commands, updating the code), see
the runbook: **[Msechubot uendeshaji.MD](Msechubot%20uendeshaji.MD)**.

## How it works

1. Collects Swahili articles with no language links from two places:
   - **Maalum:UnconnectedPages**: articles with no Wikidata item at all.
     The bot links these to the English item.
   - **Articles created in the last 30 days** (`--recent`). Other Wikidata
     bots often create a new item automatically for each new Swahili
     article. That item holds only the Swahili link, so the article looks
     connected but still has no other languages. The bot finds these
     "lonely" items and **merges** them into the English item.
2. For each article, guesses the English title:
   - the same title (works for most people and places), for example `Ridhiwani Kikwete`;
   - translation rules, for example `Maporomoko ya Rusumo` → `Rusumo Falls`, `Ziwa X` → `Lake X`,
     `Mlima X` → `Mount X` and `X (jumuiya)` → `X people`;
   - the English name written in the article itself, for example
     `(kwa Kiingereza: ''Murchison Falls'')`.
3. **Checks that both articles describe the same subject** before linking.
   Each check adds to or subtracts from an evidence score:

   | Check | Score |
   |---|---|
   | Same image used in both | +2 |
   | Same reference URL in both | +2 |
   | Coordinates within 5 km | +2 (more than 5 km apart: −3) |
   | Same birth or death year (category) | +1 each (1 year apart: 0; more: −3) |
   | Identical title, or title from a translation rule / `kwa Kiingereza` | +1 |

   The bot links only when the score is **2 or more**. Lower scores go into
   the report as `INAHITAJI UKAGUZI` (needs a human check).
4. Never overwrites: if the English article's Wikidata item already has a
   Swahili link, the bot reports `MGONGANO` (conflict) and does nothing.
5. Writes a CSV report of every page it looked at.
6. Keeps a **skip list** (`zilizorukwa.tsv`: title, date, reason). Articles
   the bot could not finish go there: no English article found
   (`haijapatikana`), `MGONGANO` and `INAHITAJI UKAGUZI`. The last two need a
   person, so checking them every night is wasted work. Later runs skip
   them for 30 days so they do not use up `--limit`, then check them again
   in case something changed. The first time, the list is built from old
   `ripoti_….csv` reports. `kiungo_mkono.py` ignores the list, so use it
   to review the conflicts and needs-review articles.
   - `--skip-days 7`: check skipped articles again after 7 days instead
   - `--skip-days 0`: ignore the list for this run (check everything)
   - `--page "…"` always checks the page, even if it is on the list
   - To recheck one article sooner, delete its line from the file.
   - Errors (`KOSA`) are never put on the list; they are retried next run.

## Setup (once)

1. Install Python 3, then run:
   ```
   pip install pywikibot
   ```
2. Edit `user-config.py` and put your username in place of `JINA_LAKO`.
3. Create a bot password at
   https://www.wikidata.org/wiki/Special:BotPasswords
   - Name it, for example, `langlinkbot`.
   - Tick **"Edit existing pages"** and **"High-volume editing"**.
4. Create a file `user-password.py` next to the script containing:
   ```
   ('JINA_LAKO', BotPassword('langlinkbot', 'NENOSIRI_ULILOPEWA'))
   ```
   Keep this file private. Never upload it anywhere.

## Running it

```
python langlink_bot.py --page "Maporomoko ya Rusumo"   # test one article
python langlink_bot.py --limit 50                      # dry run: report only
python langlink_bot.py --limit 50 --apply              # really link
```

Always do a **dry run first** and open the `ripoti_….csv` file in Excel or
Google Sheets:

| `hatua` (action) | Meaning |
|---|---|
| `ingeunganishwa (majaribio)` | Would be linked |
| `IMEUNGANISHWA` | Linked |
| `vipengele vingeunganishwa Q… -> Q… (majaribio)` | Would merge the two items |
| `VIPENGELE VIMEUNGANISHWA Q… -> Q…` | Items merged |
| `INAHITAJI UKAGUZI` | Evidence too weak. Link it by hand if it is correct |
| `MGONGANO` | Conflict: the English item already has another Swahili page. Possibly a duplicate article |
| `makala ya Kiingereza haijapatikana` | No English article found |

Reports made before 27 November 2026 use the older wording, for example
`haijapatikana makala ya Kiingereza` and `ingeunganishwa (dry run)`.

## Making it run automatically

Wikipedia rules require approval **before** a bot runs automatically:

1. **Wikidata:** request a bot flag at
   https://www.wikidata.org/wiki/Wikidata:Requests_for_permissions/Bot
   Describe the task and link to this script. You will usually be asked to
   make about 50 test edits with `--limit 50 --apply` first.
2. **Swahili Wikipedia:** tell the community on the village pump
   (Jumuia / Wikipedia:Mwaramba wa jumuiya) that the bot will run.
3. **Use a separate account** for the bot, for example `NanaukaBot`, not your
   personal account.

Once approved, schedule it to run every day:

- **On Toolforge** (Wikimedia's free servers, recommended because it runs even
  when your computer is off): follow the steps in [TOOLFORGE.md](TOOLFORGE.md).
  The files it uses are in the `toolforge/` folder.
- **On your own computer:** use Windows Task Scheduler, or cron on
  Mac/Linux:
  ```
  0 4 * * * cd /njia/ya/bot && python3 langlink_bot.py --limit 200 --apply
  ```

## Adding more translation rules

Open `langlink_bot.py` and add a line to `TITLE_RULES`, for example:

```python
(r"^Ghuba ya (.+)$", ["{0} Bay", "Gulf of {0}"]),
```

## License

MIT. See [LICENSE](LICENSE).
