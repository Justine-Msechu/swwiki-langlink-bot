#!/usr/bin/env python3
"""
swwiki language-link bot
========================

Finds Swahili Wikipedia articles that are NOT connected to Wikidata
(i.e. they have no language links), looks for the matching English
Wikipedia article, checks that it really is the same subject, and then
adds the Swahili article to the English article's Wikidata item.

By default the bot only REPORTS what it would do (dry run).
Add --apply to make real edits.

Usage
-----
    python langlink_bot.py                 # dry run, up to 200 pages
    python langlink_bot.py --recent 7      # only articles from the last 7 days
    python langlink_bot.py --limit 50      # dry run, 50 pages
    python langlink_bot.py --apply         # make edits on Wikidata
    python langlink_bot.py --page "Maporomoko ya Rusumo"   # test one page
    python langlink_bot.py --skip-days 0   # ignore the skip list this run

Every run writes a CSV report (ripoti_YYYY-MM-DD_HHMM.csv) so a human
can review the pages the bot linked and the ones it skipped.

Articles with no English match are saved in zilizorukwa.tsv and skipped
for 30 days (--skip-days), so they don't use up --limit on every run.
"""

import argparse
import csv
import glob
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
import pywikibot
from pywikibot.exceptions import NoPageError, IsRedirectPageError

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

MIN_SCORE = 2          # minimum evidence score before the bot links a page
EDIT_DELAY = 10        # seconds between Wikidata edits (be gentle)
SUMMARY = ("Bot: inaunganisha makala ya Kiswahili [[sw:{sw}]] na makala "
           "ya Kiingereza [[en:{en}]] (linking swwiki article)")

# Skip list: articles the bot could not finish are written here and
# skipped on later runs, so they stop using up --limit:
#   - no English article found
#   - MGONGANO (conflict) and INAHITAJI UKAGUZI (needs review): these
#     need a person, so checking them again every night does nothing.
# They are checked again after SKIP_DAYS days, in case something changed.
# kiungo_mkono.py ignores this list, so people can still review them there.
SKIP_FILE = "zilizorukwa.tsv"
SKIP_DAYS = 30
NOT_FOUND = "makala ya Kiingereza haijapatikana"
# Wording used in reports written before 2026-11-27 (still recognised).
OLD_NOT_FOUND = ("haijapatikana makala ya Kiingereza",)


def skip_reason(hatua):
    """Short reason if a report row belongs on the skip list, else None."""
    if hatua in (NOT_FOUND, *OLD_NOT_FOUND):
        return "haijapatikana"
    if hatua.startswith("MGONGANO"):
        return "MGONGANO"
    if hatua.startswith("INAHITAJI UKAGUZI"):
        return "INAHITAJI UKAGUZI"
    return None

# Swahili title patterns -> English title patterns.
# Used when the Swahili title is a translation, e.g.
# "Maporomoko ya Rusumo" -> "Rusumo Falls".
TITLE_RULES = [
    (r"^Maporomoko ya (.+)$", ["{0} Falls", "{0} Waterfalls"]),
    (r"^Ziwa (.+)$", ["Lake {0}"]),
    (r"^Mlima (.+)$", ["Mount {0}"]),
    (r"^Mto (.+)$", ["{0} River", "River {0}"]),
    (r"^Kisiwa cha (.+)$", ["{0} Island"]),
    (r"^Hifadhi ya Taifa ya (.+)$", ["{0} National Park"]),
    (r"^Chuo Kikuu cha (.+)$", ["University of {0}", "{0} University"]),
    (r"^Mkoa wa (.+)$", ["{0} Region", "{0} Province"]),
    (r"^Wilaya ya (.+)$", ["{0} District"]),
    (r"^Tuzo za (.+)$", ["{0} Awards"]),
    (r"^Hati ya (.+)$", ["{0} manuscript"]),
    (r"^(.+) \(jumuiya\)$", ["{0} people"]),
]

# Files that appear in many unrelated articles (icons, flags, logos).
# Sharing one of these proves nothing.
COMMON_FILE_HINTS = ("flag of", "commons-logo", "wiki", "icon", "edit-clear",
                     "question book", "ambox", "padlock", "symbol")

# Domains that appear in many unrelated articles.
COMMON_DOMAINS = ("web.archive.org", "archive.org", "wikidata.org",
                  "wikipedia.org", "doi.org", "worldcat.org", "isbn",
                  "books.google", "google.com", "jstor.org")


# ---------------------------------------------------------------------------
# Skip list
# ---------------------------------------------------------------------------

def load_skip(path=SKIP_FILE):
    """Return {sw_title: (date, reason)} - the last date ('YYYY-MM-DD')
    each article was checked without being linked, and why (skip_reason).

    The first time (no file yet) the list is built from old ripoti_*.csv
    reports, so earlier runs are not wasted."""
    skip = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                title, day, reason = (line.rstrip("\n").split("\t") + ["", ""])[:3]
                if title and day:
                    skip[title] = (day, reason or "haijapatikana")
        return skip

    for report in sorted(glob.glob("ripoti_*.csv")):  # oldest first
        m = re.match(r"ripoti_(\d{4}-\d{2}-\d{2})_", os.path.basename(report))
        if not m:
            continue
        with open(report, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                title = row.get("sw")
                if not title:
                    continue
                reason = skip_reason(row.get("hatua") or "")
                if reason:
                    skip[title] = (m.group(1), reason)
                else:
                    skip.pop(title, None)  # a later run found something
    if skip:
        save_skip(skip, path)
        pywikibot.output(f"Orodha ya makala za kurukwa imetengenezwa kutoka "
                         f"ripoti za awali: makala {len(skip)}")
    return skip


def save_skip(skip, path=SKIP_FILE):
    with open(path, "w", encoding="utf-8") as f:
        for title in sorted(skip):
            day, reason = skip[title]
            f.write(f"{title}\t{day}\t{reason}\n")


def should_skip(title, skip, skip_days):
    """True if the article was checked less than skip_days days ago."""
    if title not in skip:
        return False
    day = skip[title][0]
    try:
        checked = datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return False
    return datetime.now() - checked < timedelta(days=skip_days)


# ---------------------------------------------------------------------------
# Finding candidate English titles
# ---------------------------------------------------------------------------

def translated_titles(sw_page):
    """English titles that come from a translation rule (TITLE_RULES) or
    from '(kwa Kiingereza: ...)' in the article. A match on one of these
    is real evidence, like an identical title."""
    title = sw_page.title()
    found = []
    for pattern, templates in TITLE_RULES:
        m = re.match(pattern, title)
        if m:
            found += [t.format(m.group(1)) for t in templates]

    # Our translated articles usually say:
    #   '''Maporomoko ya Murchison''' (kwa Kiingereza: ''Murchison Falls'')
    try:
        text = sw_page.text
    except Exception:
        text = ""
    for m in re.finditer(r"kwa \[*Kiingereza\]*\s*:\s*'{2,3}([^'\n]{2,80}?)'{2,3}",
                         text):
        found.append(m.group(1).strip())
    return found


def candidate_titles(sw_page):
    """Return possible English Wikipedia titles for a Swahili page."""
    title = sw_page.title()
    candidates = [title]  # people and places often share the same title

    # "Ahmose-Meritamon (nasaba ya 17)" -> also try "Ahmose-Meritamon"
    base = re.sub(r"\s*\([^)]*\)$", "", title)
    if base != title:
        candidates.append(base)

    candidates += translated_titles(sw_page)

    # Remove duplicates, keep order
    seen, unique = set(), []
    for c in candidates:
        if c and c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


# ---------------------------------------------------------------------------
# Evidence that the two articles are about the same subject
# ---------------------------------------------------------------------------

def file_names(page):
    names = set()
    try:
        for f in page.imagelinks():
            n = f.title(with_ns=False).lower().replace(" ", "_")
            if not any(h.replace(" ", "_") in n for h in COMMON_FILE_HINTS):
                names.add(n)
    except Exception:
        pass
    return names


def normalise_url(url):
    url = url.strip().lower()
    url = re.sub(r"^https?://web\.archive\.org/web/\d+[a-z_]*/", "", url)
    url = re.sub(r"^https?://", "", url)
    url = re.sub(r"^www\.", "", url)
    return url.rstrip("/")


def external_urls(page):
    urls = set()
    try:
        for u in page.extlinks():
            n = normalise_url(u)
            if n and not any(d in n.split("/")[0] for d in COMMON_DOMAINS):
                urls.add(n)
    except Exception:
        pass
    return urls


def year_from_categories(page, sw_prefix, en_suffix):
    """Find a birth/death year from categories, e.g.
    'Jamii:Waliozaliwa 1983' or 'Category:1983 births'."""
    try:
        for cat in page.categories():
            t = cat.title(with_ns=False)
            m = re.match(rf"^{sw_prefix} (\d{{3,4}})$", t) or \
                re.match(rf"^(\d{{3,4}}) {en_suffix}$", t)
            if m:
                return m.group(1)
    except Exception:
        pass
    return None


def coords(page):
    try:
        c = page.coordinates(primary_only=True)
        if c:
            return (c.lat, c.lon)
    except Exception:
        pass
    return None


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2 +
         math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def evidence(sw_page, en_page):
    """Score how sure we are that both pages describe the same subject."""
    score, notes = 0, []

    shared_files = file_names(sw_page) & file_names(en_page)
    if shared_files:
        score += 2
        notes.append(f"picha ileile: {sorted(shared_files)[0]}")

    shared_urls = external_urls(sw_page) & external_urls(en_page)
    if shared_urls:
        score += 2
        notes.append(f"vyanzo vinavyofanana: {len(shared_urls)}")

    for label, sw_p, en_s in (("kuzaliwa", "Waliozaliwa", "births"),
                              ("kufariki", "Waliofariki", "deaths")):
        y_sw = year_from_categories(sw_page, sw_p, en_s)
        y_en = year_from_categories(en_page, sw_p, en_s)
        if y_sw and y_en:
            if y_sw == y_en:
                score += 1
                notes.append(f"mwaka wa {label} unalingana ({y_sw})")
            elif abs(int(y_sw) - int(y_en)) == 1:
                # Sources often disagree by one year: neither for nor against.
                notes.append(f"mwaka wa {label} unakaribiana ({y_sw}/{y_en})")
            else:
                score -= 3
                notes.append(f"mwaka wa {label} ni TOFAUTI ({y_sw}/{y_en})")

    c_sw, c_en = coords(sw_page), coords(en_page)
    if c_sw and c_en:
        d = distance_km(c_sw, c_en)
        if d <= 5:
            score += 2
            notes.append(f"mahali palepale (umbali km {d:.1f})")
        else:
            score -= 3
            notes.append(f"mahali ni TOFAUTI (umbali km {d:.0f})")

    if sw_page.title() == en_page.title():
        score += 1
        notes.append("majina yanafanana kabisa")
    elif en_page.title() in translated_titles(sw_page):
        score += 1
        notes.append("jina ni tafsiri ya jina la Kiswahili")

    return score, notes


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------

MAX_DISAMBIG_OPTIONS = 25   # how many people/places to read from one list
MIN_MARGIN = 2              # best option must beat the 2nd best by this much


def disambig_options(dis_page, name):
    """From an English 'may refer to' page, return the linked articles that
    share the surname / last word, e.g. 'Archie Clark' ->
    'Archie Clark (basketball)', 'Archibald Clark (politician)'."""
    last = name.split()[-1].lower()
    options = []
    for p in dis_page.linkedPages(namespaces=[0], total=200):
        if last in p.title().lower():
            options.append(p)
        if len(options) >= MAX_DISAMBIG_OPTIONS:
            break
    return options


def find_match(sw_page, en_site):
    """Score every possible English article and return
    (en_page, item, score, notes) for the best one, or None.

    If the English title is a disambiguation page ('may refer to'),
    every person/place on it is scored. The bot only picks one if it is
    clearly better than all the others; otherwise the page is marked
    for a human to check."""
    scored = []          # (en_page, item, score, notes)
    from_disambig = False

    def consider(en_page):
        try:
            if en_page.isRedirectPage():
                en_page = en_page.getRedirectTarget()
            if not en_page.exists() or en_page.isDisambig():
                return
            item = pywikibot.ItemPage.fromPage(en_page)
            item.get()
        except (NoPageError, IsRedirectPageError):
            return
        except Exception as e:  # network or API problem: skip candidate
            pywikibot.warning(f"{en_page.title()}: {e}")
            return
        if any(s[1].getID() == item.getID() for s in scored):
            return
        score, notes = evidence(sw_page, en_page)
        scored.append((en_page, item, score, notes))

    for cand in candidate_titles(sw_page):
        en_page = pywikibot.Page(en_site, cand)
        try:
            if not en_page.exists():
                continue
            if en_page.isRedirectPage():
                en_page = en_page.getRedirectTarget()
            if en_page.isDisambig():
                from_disambig = True
                for option in disambig_options(en_page, cand):
                    consider(option)
                continue
        except Exception as e:
            pywikibot.warning(f"{cand}: {e}")
            continue
        consider(en_page)

    if not scored:
        return None

    scored.sort(key=lambda s: s[2], reverse=True)
    en_page, item, score, notes = scored[0]
    notes = list(notes)

    if len(scored) > 1:
        runner_up = scored[1]
        if from_disambig:
            notes.append(f"machaguo {len(scored)} kutoka ukurasa wa kutofautisha maana")
        if score - runner_up[2] < MIN_MARGIN:
            # Too close to call: do not let the bot guess.
            others = ", ".join(f"{s[0].title()} [{s[2]}]" for s in scored[:4])
            notes.append(f"HAKUNA CHAGUO LILILO WAZI: {others}")
            score = min(score, MIN_SCORE - 1)

    return en_page, item, score, notes


def sw_item_state(sw_page):
    """Return (state, item) for the Swahili page:
    'none'   - not connected to Wikidata at all
    'lonely' - connected to an item that has ONLY the Swahili link
               (usually created automatically by another bot)
    'linked' - already has other languages: nothing to do
    """
    try:
        item = sw_page.data_item()
        item.get()
    except NoPageError:
        return "none", None
    others = [s for s in item.sitelinks if s != "swwiki"]
    return ("linked" if others else "lonely"), item


def qnum(item):
    return int(item.getID()[1:])


def process(sw_page, en_site, apply, writer):
    sw_title = sw_page.title()
    row = {"sw": sw_title, "en": "", "qid": "", "score": "",
           "ushahidi": "", "hatua": ""}

    if sw_page.namespace() != 0 or sw_page.isRedirectPage() \
            or sw_page.isDisambig():
        row["hatua"] = "imerukwa (si makala)"
        writer.writerow(row)
        return row

    state, sw_item = sw_item_state(sw_page)
    if state == "linked":
        row.update(qid=sw_item.getID(), hatua="tayari imeunganishwa")
        writer.writerow(row)
        return row

    match = find_match(sw_page, en_site)
    if not match:
        row["hatua"] = NOT_FOUND
        writer.writerow(row)
        pywikibot.output(f"  - {sw_title}: hakuna makala inayolingana")
        return row

    en_page, item, score, notes = match
    row.update(en=en_page.title(), qid=item.getID(), score=score,
               ushahidi="; ".join(notes))

    if state == "lonely" and sw_item.getID() == item.getID():
        row["hatua"] = "tayari imeunganishwa"
    elif "swwiki" in item.sitelinks:
        row["hatua"] = (f"MGONGANO: {item.getID()} tayari kimeunganishwa na "
                        f"{item.sitelinks['swwiki']}")
    elif score < MIN_SCORE:
        row["hatua"] = "INAHITAJI UKAGUZI (ushahidi hautoshi)"
        if state == "lonely":
            row["hatua"] += f" - kipengele cha Kiswahili: {sw_item.getID()}"
    elif state == "none":
        if not apply:
            row["hatua"] = "ingeunganishwa (majaribio)"
        else:
            item.setSitelink(sw_page, summary=SUMMARY.format(
                sw=sw_title, en=en_page.title()))
            row["hatua"] = "IMEUNGANISHWA"
            time.sleep(EDIT_DELAY)
    else:
        # The Swahili article sits alone on its own item (another bot
        # created it). Merge the two items: newer one into older one.
        src, dst = sorted([sw_item, item], key=qnum, reverse=True)
        label = f"{src.getID()} -> {dst.getID()}"
        if not apply:
            row["hatua"] = f"vipengele vingeunganishwa {label} (majaribio)"
        else:
            src.mergeInto(dst, ignore_conflicts=["description"])
            row["hatua"] = f"VIPENGELE VIMEUNGANISHWA {label}"
            time.sleep(EDIT_DELAY)

    pywikibot.output(f"  - {sw_title} -> {row['en']} "
                     f"[{row['score']}] {row['hatua']}")
    writer.writerow(row)
    return row


def collect_pages(sw_site, limit, recent_days, skip=None,
                  skip_days=SKIP_DAYS):
    """Pages with no language links:
    1. Maalum:UnconnectedPages (no Wikidata item at all)
    2. Articles created in the last `recent_days` days - these may
       already have an automatic one-language item (see sw_item_state).

    Articles in `skip` (see load_skip) checked less than `skip_days`
    days ago are left out and do not count towards `limit`.
    """
    seen = set()
    found = skipped = 0

    def wanted(page):
        nonlocal skipped
        title = page.title()
        if title in seen:
            return False
        seen.add(title)
        if skip and should_skip(title, skip, skip_days):
            skipped += 1
            return False
        return True

    pywikibot.output("Inasoma Maalum:UnconnectedPages ...")
    try:
        for page in sw_site.unconnected_pages(strict=True):
            if found >= limit:
                break
            if wanted(page):
                found += 1
                yield page
    except Exception as e:
        pywikibot.warning(f"Imeshindwa kusoma Maalum:UnconnectedPages: {e}")
    pywikibot.output(f"  makala zilizopatikana: {found}")

    if recent_days > 0 and found < limit:
        start = datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC
        end = start - timedelta(days=min(recent_days, 30))
        pywikibot.output(f"Inasoma makala mpya za siku {recent_days} zilizopita ...")
        before = found
        for page, *_ in sw_site.newpages(namespaces=[0], start=start,
                                         end=end, total=limit * 5):
            if found >= limit:
                break
            if wanted(page):
                found += 1
                yield page
        pywikibot.output(f"  makala zilizopatikana: {found - before}")

    if skipped:
        pywikibot.output(f"Makala {skipped} zimerukwa kwa sababu zilikaguliwa "
                         f"katika siku {skip_days} zilizopita bila kuunganishwa "
                         f"(tazama {SKIP_FILE})")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--apply", action="store_true",
                    help="make real edits on Wikidata (default: dry run)")
    ap.add_argument("--limit", type=int, default=200,
                    help="max pages to check")
    ap.add_argument("--recent", type=int, default=30, metavar="SIKU",
                    help="also check articles created in the last SIKU days "
                         "(max 30; 0 = off)")
    ap.add_argument("--page", help="check only this Swahili article")
    ap.add_argument("--skip-days", type=int, default=SKIP_DAYS, metavar="SIKU",
                    help=f"skip articles with no English match found in the "
                         f"last SIKU days (default {SKIP_DAYS}; 0 = check all)")
    args = ap.parse_args()
    skip = load_skip()

    sw_site = pywikibot.Site("sw", "wikipedia")
    en_site = pywikibot.Site("en", "wikipedia")
    if args.apply:
        sw_site.login()
        sw_site.data_repository().login()

    if args.page:
        pages = [pywikibot.Page(sw_site, args.page)]
    else:
        pages = list(collect_pages(sw_site, args.limit, args.recent,
                                   skip, args.skip_days))
        pywikibot.output(f"Makala za kukaguliwa: {len(pages)}")

    report = f"ripoti_{datetime.now():%Y-%m-%d_%H%M}.csv"
    with open(report, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["sw", "en", "qid", "score",
                                               "ushahidi", "hatua"])
        writer.writeheader()
        f.flush()
        mode = "kuhariri kweli (apply)" if args.apply else "majaribio tu (dry run)"
        pywikibot.output(f"Inaanza. Hali: {mode}")
        for n, page in enumerate(pages, 1):
            pywikibot.output(f"[{n}/{len(pages)}] {page.title()}")
            try:
                row = process(page, en_site, args.apply, writer)
            except Exception as e:
                pywikibot.error(f"{page.title()}: {e}")
                writer.writerow({"sw": page.title(), "hatua": f"KOSA: {e}"})
                row = None  # errors are not added to the skip list
            f.flush()  # save each row immediately, so the report fills as it goes

            if row is not None:
                reason = skip_reason(row["hatua"])
                if reason:
                    skip[row["sw"]] = (f"{datetime.now():%Y-%m-%d}", reason)
                else:
                    skip.pop(row["sw"], None)
                save_skip(skip)  # save as we go, like the report

    pywikibot.output(f"Imekamilika. Ripoti: {report}")


if __name__ == "__main__":
    main()
