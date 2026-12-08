"""How well the extension reads and fills real application forms: questions on the page vs rows read vs filled.

    python chrome-extension/tools/form_audit.py <form-url> [more] [--file urls.txt] [--json out.json] [--no-fill]

For each link: counts what the page asks on its own (census.js: a group of choices is one question, so is a Yes/No
pair), scans it as "Fill this application" does with the extension paired to the fake jobwatch (a made-up applicant,
fake_server.py), and matches the two. It prints the questions the panel missed, the rows that match no question
(options of a group read as questions of their own land here), required marks it lost, and the panel's tiers. Then,
unless --no-fill, it fills every row with an answer (Ready and Check), never a file, a resume or a consent box, and
counts what landed on the page. It never presses a button, uploads or submits. Needs Playwright with Chromium.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from fake_server import TOKEN, fake_jobwatch
from harness import Stack, browser_with_extension, open_panel, pair, tab_id_for

CENSUS_JS = (Path(__file__).with_name("census.js")).read_text(encoding="utf-8")
CONSENT = re.compile(r"\b(agree|consent|terms|privacy|acknowledge|certify|attest|accept)\b", re.I)
# The only presses --open makes: what shows a form or its first step, never what sends one
OPENS = re.compile(r"^\s*(apply|apply now|apply for this (job|position)( online)?|apply for job|apply manually|"
                   r"i'm interested)\s*$", re.I)


def open_the_form(page) -> None:
    """Press the page's "Apply" (then Workday's "Apply Manually"), when there is one outside any form."""
    for _ in range(2):
        # every frame: iCIMS draws the posting and its "Apply for this job online" inside an iframe
        found = (el for frame in page.frames for el in
                 frame.locator("button, a, [role=button]").filter(has_text=re.compile("apply|interested", re.I)).all())
        for el in found:
            # what shows, not all it holds: iCIMS keeps a second, hidden short label inside the same link
            if (el.is_visible() and OPENS.match(" ".join(el.inner_text().split()))
                    and el.evaluate("(n) => n.tagName === 'A' || !n.closest('form')")):
                el.click(timeout=5000)
                page.wait_for_timeout(3000)
                break
        else:
            return


def rows_text(results: list[dict]) -> str:
    """Every row of a --json run, one a line: its group, kind, question and the answer it would put in."""
    lines = []
    for result in results:
        if not result.get("items"):
            continue
        lines.append(result["url"])
        lines += [f"  {tier(it):<6}{'*' if it.get('required') else ' '} {it.get('kind', ''):<10} "
                  f"{short(it.get('question'), 60)} = {short(it.get('value'), 40) if it.get('value') else ''}"
                  f"{' [' + it['source'] + ']' if it.get('source') not in (None, 'none') else ''}"
                  for it in result["items"]]
    return "\n".join(lines)


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def tier(item: dict) -> str:
    """The panel's group for a row (logic.js tierOf)."""
    if item.get("filled") or item.get("leave"):
        return "left"
    if item.get("checked"):
        return "ready"
    return "check" if item.get("value") else "need"


def same_question(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    return a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))


def compare(census: list[dict], items: list[dict]) -> dict:
    """Match the page's questions to the panel's rows by question text, in order.

    missed: questions no row reads. extra: rows that match no question; split: the extra rows whose question is an
    option of a group on the page (a choice read as a question of its own). lost_required: a required question whose
    row isn't marked required.
    """
    free = list(range(len(items)))
    matched, missed = [], []
    exact = {}  # the rows that ask it word for word go first: "Phone Number" is not the consent box that mentions it
    for n, q in enumerate(census):
        hit = next((i for i in free if norm(q["question"]) and norm(q["question"]) == norm(items[i].get("question"))
                    and (q["kind"] == "file") == (items[i].get("kind") == "file")), None)
        if hit is not None:
            free.remove(hit)
            exact[n] = hit
    for n, q in enumerate(census):
        if n in exact:
            matched.append((q, items[exact[n]]))
            continue
        hit = next((i for i in free if same_question(q["question"], items[i].get("question", ""))), None)
        if hit is None and q["kind"] == "checkbox":  # a lone box: the row may carry only the box's own label
            hit = next((i for i in free if items[i].get("kind") == "checkbox"
                        and same_question(q["question"].split(": ")[-1], items[i].get("question", ""))), None)
        if hit is None:
            missed.append(q)
        else:
            free.remove(hit)
            matched.append((q, items[hit]))
    extra = [items[i] for i in free]
    options = {norm(o) for q in census for o in q.get("options") or []}
    split = [it for it in extra if norm(it.get("question")) in options]
    lost = [(q, it) for q, it in matched if q.get("required") and not it.get("required")]
    return {"matched": matched, "missed": missed, "extra": extra, "split": split, "lost_required": lost}


def to_fill(items: list[dict]) -> list[dict]:
    """The rows the audit fills: every one with an answer the person would see (Ready, and Check after Use), never a
    file or resume (nothing is uploaded to a real site) and never a consent or terms box."""
    return [it for it in items if tier(it) in ("ready", "check") and it.get("value") and it.get("kind") != "file"
            and it.get("source") != "resume" and not CONSENT.search(str(it.get("question") or ""))]


def landed(before: list[dict], after: list[dict]) -> list[dict]:
    """The page's questions empty before the fill that hold a value after it (matched by position, then text)."""
    out = []
    for i, q in enumerate(after):
        prev = before[i] if i < len(before) and before[i]["question"] == q["question"] else \
            next((b for b in before if b["question"] == q["question"]), None)
        if q.get("value") and not (prev and prev.get("value")):
            out.append(q)
    return out


def did_not_stick(matched: list[tuple[dict, dict]], filled: list[dict], after: list[dict]) -> list[dict]:
    """Rows Fill said it filled whose question on the page is still empty afterwards."""
    ok = {r.get("id") for r in filled if r.get("ok")}
    out = []
    for q, it in matched:
        if it.get("id") not in ok:
            continue
        now = next((a for a in after if a["question"] == q["question"] and a["kind"] == q["kind"]), None)
        if now is not None and not now.get("value"):
            out.append(now)
    return out


def short(text: str, width: int = 70) -> str:
    text = " ".join(str(text or "?").split())
    return text if len(text) <= width else text[: width - 1] + "…"


def report(result: dict) -> str:
    """A finished audit as text: the counts line, then what to look at."""
    url = result["url"]
    if result.get("error"):
        return f"{url}\n  could not audit: {result['error']}"
    census, items, cmp = result["census"], result["items"], result["compare"]
    tiers: dict[str, int] = {}
    for it in items:
        tiers[tier(it)] = tiers.get(tier(it), 0) + 1
    info = result.get("info") or {}
    lines = [url, f"  {info.get('system') or '?'}: {info.get('title') or '?'} at {info.get('company') or '?'}",
             f"  page asks {len(census)} ({sum(1 for q in census if q.get('required'))} required); panel shows "
             f"{len(items)} rows ({', '.join(f'{n} {t}' for t, n in sorted(tiers.items()))}); "
             f"{len(cmp['matched'])} matched, {len(cmp['missed'])} missed, {len(cmp['extra'])} extra"
             + (f" ({len(cmp['split'])} are options of a group)" if cmp["split"] else "")]
    lines += [f"  missed  {q['kind']:<10} {short(q['question'])}{' *' if q.get('required') else ''}"
              for q in cmp["missed"]]
    lines += [f"  extra   {it.get('kind', ''):<10} {short(it.get('question'))}" for it in cmp["extra"]]
    lines += [f"  lost *  {q['kind']:<10} {short(q['question'])}" for q, _ in cmp["lost_required"]]
    if "filled" in result:
        failed = [r for r in result["filled"] if not r.get("ok")]
        lines.append(f"  filled {len(result['filled']) - len(failed)} of {len(result['filled'])} rows; "
                     f"{len(result['landed'])} questions on the page now hold a value")
        lines += [f"  failed  {short(r.get('question'), 60)}: {r.get('error')}" for r in failed]
        lines += [f"  empty   {q['kind']:<10} {short(q['question'])} (Fill said done)"
                  for q in result.get("unstuck", [])]
    return "\n".join(lines)


def page_census(page) -> list[dict]:
    out = []
    for frame in page.frames:
        try:
            out += frame.evaluate(CENSUS_JS)
        except Exception:  # a frame that went away or refuses scripts: it asks nothing we can count
            continue
    return out


def html_name(url: str) -> str:
    """A file name for a page's saved HTML: its host and path, readable."""
    return re.sub(r"[^A-Za-z0-9.-]+", "_", re.sub(r"^https?://", "", url)).strip("_")[:120] + ".html"


def save_html(page, path: Path) -> None:
    """The page as drawn now (every frame, one after another), to read a form's markup when a row reads wrong."""
    parts = []
    for frame in page.frames:
        try:
            parts.append(f"<!-- frame {frame.url} -->\n{frame.content()}")
        except Exception:  # a frame that went away: nothing to save of it
            continue
    path.write_text("\n".join(parts), encoding="utf-8")


def audit(stack: Stack, url: str, fill: bool = True, settle_ms: int = 1500, html_dir: Path | None = None,
          only: str = "", press_apply: bool = False) -> dict:
    """Open `url`, count, scan and (with `fill`) fill it. Presses nothing but, with `press_apply`, the page's "Apply".
    With `html_dir`, the page's markup is saved there before the scan, and its markup and a full-page screenshot after
    the fill."""
    page = stack.context.new_page()
    page.set_viewport_size({"width": 1300, "height": 1400})
    try:
        try:
            response = page.goto(url, wait_until="networkidle", timeout=45000)
        except Exception:  # a page that keeps polling never goes idle: take it as it is
            response = None
        if response and response.status >= 400:
            return {"url": url, "error": f"HTTP {response.status}: the posting is likely gone"}
        page.wait_for_timeout(settle_ms)
        if press_apply:
            open_the_form(page)
        census = page_census(page)
        if html_dir:
            html_dir.mkdir(parents=True, exist_ok=True)
            save_html(page, html_dir / html_name(url))
        ext = stack.extension_page()
        try:
            tab = tab_id_for(ext, page.url)
            opened = open_panel(ext, tab)
            if not opened.get("ok"):
                return {"url": url, "error": opened.get("error") or "the panel did not open", "census": census}
            reply = ext.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'analyze', tabId})", tab)
            if not reply.get("items"):
                return {"url": url, "error": reply.get("error") or "no rows", "census": census}
            items = reply["items"]
            result = {"url": url, "info": reply.get("info"), "census": census, "items": items,
                      "compare": compare(census, items)}
            if fill:
                chosen = [it for it in to_fill(items)
                          if not only or re.search(only, str(it.get("question") or ""), re.I)]
                sent = [{k: it.get(k) for k in ("id", "kind", "value", "source", "which")} for it in chosen]
                done = ext.evaluate("([tabId, items]) => chrome.runtime.sendMessage({type: 'fill', tabId, items})",
                                    [tab, sent])
                asked = {it["id"]: it.get("question") for it in chosen}
                result["filled"] = [{**r, "question": asked.get(r.get("id"))} for r in (done or {}).get("results", [])]
                page.wait_for_timeout(500)
                after = page_census(page)
                if html_dir:
                    page.screenshot(path=str(html_dir / html_name(url).replace(".html", ".after.png")), full_page=True)
                    save_html(page, html_dir / html_name(url).replace(".html", ".after.html"))
                result["landed"] = landed(census, after)
                result["unstuck"] = did_not_stick(result["compare"]["matched"], result["filled"], after)
            return result
        finally:
            ext.close()
    finally:
        page.close()


def changes(old: list[dict], new: list[dict]) -> list[str]:
    """What differs between two --json runs of the same links: rows gone, new, or in another panel group."""
    def rows(result: dict) -> dict:
        out: dict[tuple, str] = {}
        for it in result.get("items") or []:
            name = (str(it.get("kind")), short(it.get("question"), 60))
            while name in out:  # two rows asking the same thing
                name = (name[0], name[1] + " +")
            out[name] = tier(it)
        return out

    before = {r["url"]: rows(r) for r in old}
    lines = []
    for result in new:
        was, now = before.get(result["url"]), rows(result)
        if was is None:
            continue
        found = [f"  gone    {k[0]:<10} {k[1]} (was {was[k]})" for k in was if k not in now]
        found += [f"  new     {k[0]:<10} {k[1]} ({now[k]})" for k in now if k not in was]
        found += [f"  moved   {k[0]:<10} {k[1]}: {was[k]} -> {now[k]}" for k in now if k in was and was[k] != now[k]]
        if found:
            lines += [result["url"], *found]
    return lines


def read_urls(path: Path) -> list[str]:
    return [line.split()[0] for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def serializable(result: dict) -> dict:
    out = dict(result)
    if "compare" in out:
        c = out["compare"]
        out["compare"] = {"matched": [[q["question"], it.get("question")] for q, it in c["matched"]],
                          "missed": c["missed"], "extra": [it.get("question") for it in c["extra"]],
                          "split": [it.get("question") for it in c["split"]],
                          "lost_required": [q["question"] for q, _ in c["lost_required"]]}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("urls", nargs="*", help="application form links (the page with the form on it)")
    parser.add_argument("--file", type=Path, help="a file of links, one a line (# starts a comment)")
    parser.add_argument("--json", type=Path, help="also write every result here")
    parser.add_argument("--no-fill", action="store_true", help="only count and scan")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    parser.add_argument("--html", type=Path, metavar="DIR",
                        help="save each page's markup here, before the scan (and after the fill, with a screenshot)")
    parser.add_argument("--only", default="", metavar="REGEX", help="fill only the rows whose question matches this")
    parser.add_argument("--open", action="store_true", dest="press_apply",
                        help='press the page\'s "Apply" first (never a submit button), to reach the form')
    parser.add_argument("--diff",type=Path, nargs=2, metavar=("OLD", "NEW"),
                        help="no browser: say which rows differ between two --json runs")
    parser.add_argument("--rows", type=Path, metavar="JSON", help="no browser: print every row of a --json run")
    args = parser.parse_args(argv)
    if args.rows:
        print(rows_text(json.loads(args.rows.read_text(encoding="utf-8"))))
        return 0
    if args.diff:
        print("\n".join(changes(*(json.loads(p.read_text(encoding="utf-8")) for p in args.diff))))
        return 0
    urls = args.urls + (read_urls(args.file) if args.file else [])
    if not urls:
        parser.error("give application links, or --file")
    from playwright.sync_api import sync_playwright

    results = []
    with sync_playwright() as pw, fake_jobwatch() as (api_url, server), \
            browser_with_extension(pw, headless=not args.show, map_hosts=False) as (context, ext_id):
        stack = Stack(api_url=api_url, site_port=0, tls_port=0, server=server, context=context, extension_id=ext_id)
        server.know_every_page = True
        pair(stack, api_url, TOKEN)
        for url in urls:
            try:
                result = audit(stack, url, fill=not args.no_fill, html_dir=args.html, only=args.only,
                               press_apply=args.press_apply)
            except Exception as exc:  # one broken page shouldn't stop the run
                result = {"url": url, "error": f"{type(exc).__name__}: {exc}"}
            results.append(result)
            print(report(result), end="\n\n", flush=True)
        if server.submitted:  # can't happen: no button is pressed
            print("warning: something was recorded as submitted", file=sys.stderr)
            return 1
    if args.json:
        args.json.write_text(json.dumps([serializable(r) for r in results], indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
