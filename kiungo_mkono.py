#!/usr/bin/env python3
"""
Kiungo kwa Mkono - manual language-link helper
==============================================

A companion to langlink_bot.py. It does the same checks, but it
NEVER edits anything and needs no login. Instead it creates a web page
(kiungo_YYYY-MM-DD_HHMM.html) and opens it in your browser. For each
Swahili article you see the best English match, the evidence, and
buttons that open Wikidata's own linking page already filled in, so you
link it yourself with one click on "Save".

Your own edits do not wait for Wikidata's lag, so this is fast.

Usage
-----
    python3 kiungo_mkono.py                    # up to 50 articles
    python3 kiungo_mkono.py --limit 200
    python3 kiungo_mkono.py --recent 7         # new articles from last 7 days
    python3 kiungo_mkono.py --page "Archie Clark"

langlink_bot.py must be in the same folder (this script borrows its checks).
"""

import argparse
import html
import json
import os
import webbrowser
from datetime import datetime
from urllib.parse import quote

import pywikibot
from pywikibot.exceptions import NoPageError, IsRedirectPageError

import langlink_bot as bot


# ---------------------------------------------------------------------------
# Checking (read-only) - same logic as the bot, but keeps ALL candidates
# ---------------------------------------------------------------------------

def all_candidates(sw_page, en_site):
    """Return a list of dicts for every possible English article, best first."""
    scored, seen = [], set()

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
        except Exception as e:
            pywikibot.warning(f"{en_page.title()}: {e}")
            return
        if item.getID() in seen:
            return
        seen.add(item.getID())
        score, notes = bot.evidence(sw_page, en_page)
        existing_sw = None
        if "swwiki" in item.sitelinks:
            existing_sw = item.sitelinks["swwiki"].title
        scored.append({"en": en_page.title(), "qid": item.getID(),
                       "score": score, "notes": notes,
                       "existing_sw": existing_sw})

    from_disambig = False
    for cand in bot.candidate_titles(sw_page):
        en_page = pywikibot.Page(en_site, cand)
        try:
            if not en_page.exists():
                continue
            if en_page.isRedirectPage():
                en_page = en_page.getRedirectTarget()
            if en_page.isDisambig():
                from_disambig = True
                for option in bot.disambig_options(en_page, cand):
                    consider(option)
                continue
        except Exception as e:
            pywikibot.warning(f"{cand}: {e}")
            continue
        consider(en_page)

    scored.sort(key=lambda c: c["score"], reverse=True)
    return scored, from_disambig


def classify(sw_page, en_site):
    """Return one row (dict) describing what the user should do."""
    title = sw_page.title()
    row = {"sw": title, "sw_qid": None, "state": None,
           "colour": "grey", "label": "", "candidates": []}

    state, sw_item = bot.sw_item_state(sw_page)
    row["state"] = state
    if sw_item is not None:
        row["sw_qid"] = sw_item.getID()
    if state == "linked":
        row.update(colour="skip", label="Tayari imeunganishwa")
        return row

    cands, from_disambig = all_candidates(sw_page, en_site)
    # The lonely item itself is not a "match"
    cands = [c for c in cands if c["qid"] != row["sw_qid"]]
    row["candidates"] = cands[:4]
    row["from_disambig"] = from_disambig

    if not cands:
        row.update(colour="grey", label="Makala ya Kiingereza haijapatikana")
        return row

    best = cands[0]
    margin_ok = len(cands) == 1 or best["score"] - cands[1]["score"] >= bot.MIN_MARGIN
    has_conflict_year = any("TOFAUTI" in n for n in best["notes"])

    if best["existing_sw"]:
        row.update(colour="red",
                   label=f"Mgongano: makala ya Kiingereza tayari imeunganishwa na "
                         f"'{best['existing_sw']}' (huenda kuna makala mbili "
                         f"za Kiswahili kuhusu mada moja)")
    elif has_conflict_year:
        row.update(colour="red", label="Mwaka au mahali havilingani - kagua")
    elif best["score"] >= bot.MIN_SCORE and margin_ok:
        row.update(colour="green", label="Zinalingana kwa uhakika")
    elif not margin_ok:
        row.update(colour="yellow", label="Kuna machaguo kadhaa - chagua lililo sahihi")
    else:
        row.update(colour="yellow", label="Ushahidi hautoshi - kagua")
    return row


# ---------------------------------------------------------------------------
# HTML page
# ---------------------------------------------------------------------------

def wiki_url(lang, title):
    return f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"


def link_url(en_qid, sw_title, sw_qid, state):
    """Wikidata page that performs the link, already filled in."""
    if state == "lonely" and sw_qid:
        # Merge the Swahili-only item into the English item (newer -> older)
        a, b = sorted([sw_qid, en_qid], key=lambda q: int(q[1:]), reverse=True)
        return (f"https://www.wikidata.org/wiki/Special:MergeItems"
                f"?fromid={a}&toid={b}")
    return (f"https://www.wikidata.org/wiki/Special:SetSiteLink/"
            f"{en_qid}/swwiki?page={quote(sw_title)}")


def esc(s):
    return html.escape(str(s), quote=True)


def render_row(r):
    sw = r["sw"]
    buttons = [f'<a class="btn" target="_blank" href="{esc(wiki_url("sw", sw))}">Fungua makala</a>']
    if r["sw_qid"]:
        buttons.append(f'<a class="btn" target="_blank" '
                       f'href="https://www.wikidata.org/wiki/{esc(r["sw_qid"])}">'
                       f'{esc(r["sw_qid"])}</a>')

    if not r["candidates"]:
        search = ("https://en.wikipedia.org/w/index.php?search="
                  + quote(sw))
        cand_html = (f'<a class="btn" target="_blank" href="{esc(search)}">'
                     f'Tafuta kwenye en.wikipedia</a>')
    else:
        parts = []
        for i, c in enumerate(r["candidates"]):
            if i > 0 and r["colour"] == "green":
                break  # green rows: show only the winner
            action = ""
            if not c["existing_sw"]:
                verb = "Unganisha vipengele" if r["state"] == "lonely" else "Unganisha"
                cls = "btn go link" if r["colour"] == "green" else "btn link"
                action = (f'<a class="{cls}" target="_blank" '
                          f'href="{esc(link_url(c["qid"], sw, r["sw_qid"], r["state"]))}">'
                          f'{verb} ✓</a>')
            else:
                action = (f'<a class="btn" target="_blank" '
                          f'href="{esc(wiki_url("sw", c["existing_sw"]))}">'
                          f'Fungua makala iliyopo</a>')
            parts.append(
                f'<div class="cand"><a target="_blank" href="{esc(wiki_url("en", c["en"]))}">'
                f'{esc(c["en"])}</a> '
                f'<span class="q">({esc(c["qid"])}, alama {esc(c["score"])})</span>'
                f'<div class="notes">{esc("; ".join(c["notes"]) or "hakuna ushahidi")}</div>'
                f'{action}</div>')
        cand_html = "".join(parts)

    return (f'<tr class="{r["colour"]}" data-colour="{r["colour"]}" data-key="{esc(sw)}">'
            f'<td><input type="checkbox" class="done" title="Nimemaliza"></td>'
            f'<td><b>{esc(sw)}</b><div class="actions">{"".join(buttons)}</div></td>'
            f'<td class="label">{esc(r["label"])}</td>'
            f'<td>{cand_html}</td></tr>')


PAGE = """<!DOCTYPE html>
<html lang="sw"><head><meta charset="utf-8">
<title>Kiungo kwa Mkono - {date}</title>
<style>
 body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 24px;
        color: #202122; background: #f8f9fa; }}
 h1 {{ font-size: 22px; margin: 0 0 4px; }}
 .sub {{ color: #54595d; margin-bottom: 16px; }}
 .filters button {{ border: 1px solid #a2a9b1; background: #fff; padding: 6px 12px;
        border-radius: 4px; margin-right: 6px; cursor: pointer; font-size: 14px; }}
 .filters button.on {{ background: #36c; color: #fff; border-color: #36c; }}
 table {{ border-collapse: collapse; width: 100%; margin-top: 14px; background: #fff; }}
 th, td {{ border-bottom: 1px solid #eaecf0; padding: 10px; vertical-align: top;
        text-align: left; font-size: 14px; }}
 th {{ background: #eaecf0; }}
 tr.green td:first-child {{ border-left: 6px solid #14866d; }}
 tr.yellow td:first-child {{ border-left: 6px solid #fc3; }}
 tr.red td:first-child {{ border-left: 6px solid #d33; }}
 tr.grey td:first-child {{ border-left: 6px solid #a2a9b1; }}
 tr.isdone {{ opacity: .4; }}
 .btn {{ display: inline-block; margin: 4px 6px 0 0; padding: 3px 9px; border-radius: 4px;
        border: 1px solid #a2a9b1; color: #202122; text-decoration: none; font-size: 13px;
        background: #fff; }}
 .btn.go {{ background: #14866d; color: #fff; border-color: #14866d; font-weight: 600; }}
 .cand {{ margin-bottom: 8px; }}
 .q {{ color: #54595d; }}
 .notes {{ color: #54595d; font-size: 12px; margin-top: 2px; }}
 .label {{ width: 22%; }}
 a {{ color: #36c; }}
</style></head><body>
<h1>Kiungo kwa Mkono</h1>
<div class="sub">Imetengenezwa {date} &middot; makala {total} &middot;
 Bofya <b>Unganisha ✓</b>, kisha ubofye <b>Save</b> kwenye ukurasa wa Wikidata utakaofunguka.
 Hakuna kitakachobadilishwa hadi wewe mwenyewe ubofye Save.</div>
<div class="filters">
 <button data-f="all" class="on">Zote ({total})</button>
 <button data-f="green">✅ Za uhakika ({green})</button>
 <button data-f="yellow">⚠️ Zinahitaji ukaguzi ({yellow})</button>
 <button data-f="red">❌ Matatizo ({red})</button>
 <button data-f="grey">Hazina makala ya Kiingereza ({grey})</button>
 <label style="margin-left:10px"><input type="checkbox" id="hidedone"> Ficha zilizokamilika</label>
</div>
<table><thead><tr><th></th><th>Makala ya Kiswahili</th><th>Hali</th>
<th>Makala ya Kiingereza na ushahidi</th></tr></thead>
<tbody>
{rows}
</tbody></table>
<script>
 var KEY = "kiungo-done";
 var done = {{}};
 try {{ done = JSON.parse(localStorage.getItem(KEY) || "{{}}"); }} catch (e) {{}}
 function save() {{ try {{ localStorage.setItem(KEY, JSON.stringify(done)); }} catch (e) {{}} }}
 var filter = "all";
 function apply() {{
   var hide = document.getElementById("hidedone").checked;
   document.querySelectorAll("tbody tr").forEach(function (tr) {{
     var isDone = !!done[tr.dataset.key];
     tr.classList.toggle("isdone", isDone);
     tr.querySelector(".done").checked = isDone;
     var show = (filter === "all" || tr.dataset.colour === filter) && !(hide && isDone);
     tr.style.display = show ? "" : "none";
   }});
 }}
 document.querySelectorAll(".filters button").forEach(function (b) {{
   b.onclick = function () {{
     document.querySelectorAll(".filters button").forEach(function (x) {{ x.classList.remove("on"); }});
     b.classList.add("on"); filter = b.dataset.f; apply();
   }};
 }});
 document.getElementById("hidedone").onchange = apply;
 document.querySelectorAll(".done").forEach(function (c) {{
   c.onchange = function () {{
     var k = c.closest("tr").dataset.key;
     if (c.checked) done[k] = 1; else delete done[k];
     save(); apply();
   }};
 }});
 // Clicking a link button marks the row as done
 document.querySelectorAll(".btn.link").forEach(function (a) {{
   a.addEventListener("click", function () {{
     done[a.closest("tr").dataset.key] = 1; save(); setTimeout(apply, 300);
   }});
 }});
 apply();
</script>
</body></html>
"""


def write_page(rows, path):
    shown = [r for r in rows if r["colour"] != "skip"]
    order = {"green": 0, "yellow": 1, "red": 2, "grey": 3}
    shown.sort(key=lambda r: (order.get(r["colour"], 9), r["sw"]))
    counts = {c: sum(1 for r in shown if r["colour"] == c)
              for c in ("green", "yellow", "red", "grey")}
    page = PAGE.format(date=f"{datetime.now():%Y-%m-%d %H:%M}",
                       total=len(shown),
                       rows="\n".join(render_row(r) for r in shown),
                       **counts)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return counts


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--recent", type=int, default=30, metavar="SIKU")
    ap.add_argument("--page", help="kagua makala moja tu")
    ap.add_argument("--no-open", action="store_true",
                    help="usifungue kivinjari mwishoni")
    args = ap.parse_args()

    sw_site = pywikibot.Site("sw", "wikipedia")
    en_site = pywikibot.Site("en", "wikipedia")

    if args.page:
        pages = [pywikibot.Page(sw_site, args.page)]
    else:
        pages = list(bot.collect_pages(sw_site, args.limit, args.recent))
        pywikibot.output(f"Makala za kukaguliwa: {len(pages)}")

    rows = []
    for n, page in enumerate(pages, 1):
        pywikibot.output(f"[{n}/{len(pages)}] {page.title()}")
        try:
            if page.namespace() != 0 or page.isRedirectPage() or page.isDisambig():
                continue
            rows.append(classify(page, en_site))
        except Exception as e:
            pywikibot.error(f"{page.title()}: {e}")
            rows.append({"sw": page.title(), "sw_qid": None, "state": None,
                         "colour": "grey", "label": f"Kosa: {e}",
                         "candidates": []})

    path = os.path.abspath(f"kiungo_{datetime.now():%Y-%m-%d_%H%M}.html")
    counts = write_page(rows, path)
    pywikibot.output(f"Imekamilika: {json.dumps(counts)}\nUkurasa: {path}")
    if not args.no_open:
        webbrowser.open("file://" + path)


if __name__ == "__main__":
    main()
