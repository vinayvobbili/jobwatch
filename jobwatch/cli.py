"""Command-line interface: `jobwatch <command>`."""

from __future__ import annotations

import argparse
import contextlib
import json
import mimetypes
import os
import re
import shlex
import signal
import sys
import tempfile
import threading
import time
import webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import yaml

from . import (
    APP_HOST,
    GUIDE,
    __version__,
    actjobs,
    advice,
    alerts,
    alerts_job,
    answers,
    applynext,
    appscores,
    appstatus,
    askedpay,
    ats,
    atsterms,
    autofill,
    backup,
    boardfirst,
    boardmerge,
    boardyield,
    cardfields,
    chat,
    client,
    closed_notice,
    cloudcredits,
    company,
    comps,
    config,
    copymark,
    cover,
    credit,
    cues,
    degreeaudit,
    directory,
    discover,
    doctor,
    drill,
    drillclub,
    dupes,
    estimate,
    filltext,
    followup,
    gapjudge,
    gaptier,
    ics,
    inbox,
    insights,
    interviewer,
    joblist,
    knockout,
    lca,
    learn,
    leftback,
    legalanswers,
    levels,
    limitcli,
    llmorder,
    logos,
    managejudge,
    mock,
    morning,
    musthaves,
    mygreenhouse,
    nearby,
    notes,
    officeboards,
    offices,
    origin,
    outreach,
    pagecard,
    pagetrim,
    paysources,
    plainrules,
    portals,
    posteddates,
    prep,
    prepare,
    profile,
    profilegaps,
    promptbook,
    promptcli,
    prune,
    questions,
    quiet,
    ratings,
    reached,
    recompute,
    referrals,
    rehearse,
    rejections,
    relink,
    reminders,
    remove,
    reopen,
    reply,
    report,
    resolve,
    resumechain,
    resumescore,
    returnprograms,
    rolekinds,
    roundsheets,
    ruletry,
    scan,
    scorecontext,
    scoredrift,
    scoreread,
    scoresnapshot,
    scorestate,
    scorestats,
    searchwords,
    secretanswers,
    setplace,
    softtraits,
    sources,
    speech,
    staffingwhy,
    stillopen,
    stories,
    storyfind,
    storyfit,
    suggest,
    textcover,
    textfetch,
    textgaps,
    timeline,
    titleorder,
    travel,
    variants,
    vcauto,
    vcgapcli,
    whynot,
)
from .config import BACKENDS, ConfigError, credit_entry, duration, fallback_entry
from .contacts import REACH, clean_link, link_keys, link_of, parse_link
from .filters import KINDS, STAFFING_WHY, hidden_line, rejection, staffing_label, staffing_warning
from .gaplist import gap_items
from .localday import local_day, local_when
from .package import REMOVED
from .rounds import ROUNDS
from .score import (
    INSTALL_HINT,
    UNTIL_RESUMED,
    ScoringUnavailable,
    addon_hint,
    calls_at_once,
    check_prompts,
    paused_until,
    prompt_info,
    resume_id,
    scorer_id,
    scorer_label,
)
from .store import (
    CLOSED_HOW,
    COMP_FIELDS,
    COMPANY_KINDS,
    ENDED,
    HEALTH_FIELDS,
    LIKELIHOODS,
    LISTINGS,
    MANUAL,
    ROLES,
    STAGES,
    STATUSES,
    Store,
    closed_state,
    day,
    day_start,
)
from .text import sane_pay
from .tls import use_system_trust
from .watch import (
    CHECKED,
    HELD,
    MANY_ROLES,
    POOL,
    Entry,
    _step,
    build_digest,
    chain_steps,
    check_daily,
    check_postings,
    claude_scores_first,
    closed_why,
    compare_picks,
    compare_scores,
    counts_as_main,
    entries_for,
    fetch_all,
    hidden,
    hold_credit,
    hold_step,
    job_fits,
    load_contacts,
    pace,
    pause_end,
    paused_steps,
    plural,
    pool_id,
    pools,
    queue,
    quiet_applications,
    rescore_line,
    save_job,
    scorable,
    score_entries,
    score_with_fallback,
    scoring_line,
    set_link,
    unscored,
    unscored_reasons,
    watched_name,
)


def _write(text: str, out: Path | None):
    if out:
        out.write_text(text, encoding="utf-8")
        print(f"Wrote {out}", file=sys.stderr)
    else:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")


def _at_a_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _should_open(args) -> bool:
    """Whether a command that wrote a page should also open it: --no-open says no, --open says yes, and otherwise
    only a person at a terminal gets a browser tab (agents, scripts, CI and pipes regenerate pages quietly)."""
    if args.no_open:
        return False
    return bool(args.open) or _at_a_terminal()


def own_data_note(path: Path) -> str:
    """Said when a new watchlist was given its own database (config.gets_own_data)."""
    return (f"It has its own database, {config.own_databases(path)[0]}: the default one, {config.DEFAULT_STATE}, "
            "already holds another watchlist's data.")


def cmd_init(args):
    """The example watchlist, where every other command and the page will look for it: a path you give (here or with
    -c or $JOBWATCH_CONFIG), else ./jobwatch.yaml when there is one already, else ~/.config/jobwatch/config.yaml."""
    here, home = config.DEFAULT_PATHS
    named = args.path or args.config or os.environ.get("JOBWATCH_CONFIG")
    path = Path(named or (here if here.exists() else home)).expanduser()
    if path.exists() and not args.force:
        raise SystemExit(f"{path} exists (use --force to overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    own = config.gets_own_data(path) and not args.share_data
    path.write_text(config.example(path, args.share_data), encoding="utf-8")
    print(f"Wrote {path}. Add companies with `jobwatch find --add \"Company\"`, then run `jobwatch run`.")
    if own:
        print(own_data_note(path) + " (`jobwatch init --share-data --force` shares it instead.)")
    if hint := addon_hint():
        print(hint)


def cmd_returnships(args):
    programs = returnprograms.load()
    if not args.check:
        if args.mark:
            raise SystemExit("--mark goes with --check: only a page read today gets today's date")
        for p in programs:
            print(f"{p.company}: {p.program}" + (f" ({p.length})" if p.length else "") + f"\n  {p.who}"
                  + (f"\n  Where: {p.where}" if p.where else "") + f"\n  {p.url}\n  Checked {p.verified}")
        return
    results = returnprograms.check(programs)
    for c in results:
        print(returnprograms.line(c))
    if args.mark:
        n = returnprograms.mark(results)
        print(f"Marked {n} as checked today in {returnprograms.path()}")
    if any(c.result in (returnprograms.GONE, returnprograms.CHANGED) for c in results):
        raise SystemExit(1)


def cmd_directory(args):
    """`directory`: the starter directory discover.py reads (see directory.py)."""
    items = directory.load()
    if args.mark and not args.check:
        raise SystemExit("--mark goes with --check: only a board read today gets today's date")
    if args.resolve:
        limited: set[str] = set()  # a source that said slow down isn't asked again
        todo = [i for i in items if not i.board]
        found, taken = 0, {i.board for i in items if i.board}  # a board is one company's
        for n, item in enumerate(todo, 1):  # one company at a time: each lookup is dozens of requests
            board = directory.resolve_one(item, limited=limited, taken=taken)
            print(f"[{n}/{len(todo)}] {item.name}: {board or 'no board found'}", file=sys.stderr, flush=True)
            if board:  # written as found: a long run stopped partway keeps what it found
                found += directory.save_boards({item.name: board})
                taken.add(board)
        print(f"Found {found} of {len(todo)} boards and wrote them into {directory.path()}")
        items = directory.load()
    if not args.check:
        if not args.resolve:
            for i in items:
                print(f"{i.name}: {i.board or 'not looked up yet'}" + (f"  ({', '.join(i.kinds)})" if i.kinds else "")
                      + (f"  checked {i.verified}" if i.verified else ""))
        return
    results = []
    for i in items:
        if i.board:
            results.append(c := directory.check_one(i))
            print(directory.line(c), flush=True)
    if args.mark:
        print(f"Marked {directory.mark(results)} as checked today in {directory.path()}")
    if any(c.result == directory.GONE for c in results):
        raise SystemExit(1)


def cmd_discover(args, cfg, store):
    """`discover`: find companies hiring for the watchlist's titles and places, with nothing named (see
    discover.py)."""
    started, last = time.monotonic(), {}

    def said(p: discover.Progress):
        last["near"] = p.near
        if p.phase == "nearby":
            found = (p.near or {}).get("employers") or []
            looked = sum(bool(e["board"] or e["why"]) for e in found)
            print(f"{time.monotonic() - started:.0f}s: employers near you looked up: {looked} of {len(found)}",
                  file=sys.stderr, flush=True)
            return
        print(discover.progress_line(p, time.monotonic() - started), file=sys.stderr, flush=True)
    result = discover.run(cfg, store, add=args.add, progress=said, near=not args.no_nearby)
    print(discover.text(result, args.add, last.get("near")))


def cmd_nearby(args, cfg, store):
    """`nearby`: the employers near the watchlist's places, or --place, from the public registries whose employers
    hire for its titles (see nearby.py); --boards looks up each one's job board."""
    near = nearby.look(cfg.filters.titles, args.place or cfg.filters.locations, cfg.cache)
    if near.note:
        print(near.note)
    if not near.employers:
        if not near.note:
            print("No employers near you for these titles: name a town and state (jobwatch nearby --place "
                  "\"Millbrook, OH\"); for now the registries jobwatch reads are hospitals, for clinical titles.")
        return
    print(f"Employers near {near.place}" + (f" ({near.more} more past the nearest {nearby.MOST})" if near.more else ""))
    if args.boards:
        nearby.find_boards(near.employers, cfg.cache, heard=lambda e: print(nearby.line(e), flush=True))
    else:
        for e in near.employers:
            print(nearby.line(e))


def cmd_find(args):
    limited: set[str] = set()  # one for every name: a source that said slow down isn't asked again
    untested = {q: set() for q in args.company}  # each name's sources that gave no answer
    def look(q):  # (the name that found the boards, the boards, the names tried before it)
        if args.try_variants:
            return variants.probe(q, limited=limited, untested=untested[q])
        return q, sources.probe(q, limited=limited, untested=untested[q]), []

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(look, args.company))
    for query, (found_as, hits, tried) in zip(args.company, results, strict=True):
        if args.try_variants and hits and found_as != query:
            print(f"{query}: found as {found_as!r}" + (f" (also tried {', '.join(map(repr, tried))})" if tried else ""))
        elif args.try_variants and not hits and tried:
            print(f"{query}: tried the names {', '.join(map(repr, tried))}")
        if not hits and untested[query]:
            print(f"{query}: {sources.untested_note(untested[query])}: no board found on the others. Try again "
                  "later, or give the link to their careers page or a job on it.")
        elif not hits:
            print(f"{query}: no {sources.GUESSED} found, nor one linked from a careers page on their site. Give the "
                  "link to their careers page or a job on it, to look for a board linked there; or the company may "
                  "use another system.")
        for source, board, jobs in hits:
            if not jobs:
                print(f"{found_as}: {source}:{board}  (no open roles listed)  "
                      f"{sources.careers_url(source, board)}\n"
                      "    The site may send visitors to the company's own careers site: give a link to that careers "
                      "page or a job on it.")
                continue
            name = next((j.company_name for j in jobs if j.company_name), "")
            print(f"{found_as}: {source}:{board}  ({sources.open_roles(jobs)} open roles"
                  f"{', ' + name if name else ''})  {sources.careers_url(source, board)}\n    e.g. {jobs[0].title}")
            if args.roles:
                _roles(source, board, jobs, args.roles)
        if args.add:
            _watch(args, query, [(s, b) for s, b, jobs in hits if jobs])


def _watch(args, query: str, boards: list[tuple[str, str]]):
    """`find --add`: watch the board found, when there's just one with open roles (several: pick with
    `find --add ENTRY`, the entry as listed)."""
    if len(boards) != 1:
        print(f"    Not added: {'no board with open roles' if not boards else 'several boards'} found for {query!r}"
              + ("; give one as source:board" if boards else ""))
        return
    source, board = boards[0]
    # a link or an entry names no company to show
    name = args.name or ("" if ":" in query or "/" in query else query)
    path = config.locate(args.config)
    own = config.gets_own_data(path)
    entry = f"{source}:{board}"
    there = next((b for b in (config.load(path).boards if path.is_file() else ())
                  if sources.entry_key(b.entry) == sources.entry_key(entry)), None)
    # another spelling of the board never changes it, and a name looked up never renames one that has a name
    if there and (there.entry != entry or (there.name and not args.name)):
        print(f"    Already watched as {there.label} ({there.entry}): nothing changed.")
        return
    cfg = config.add_board(path, entry, name)
    print(f"    Watching {source}:{board}{f' as {name}' if name else ''} ({cfg.path}; the old file is kept as "
          f"{cfg.path.name}.bak): `jobwatch fetch` reads it.")
    if own:
        print(f"    {own_data_note(path)}")


def cmd_scan(args, cfg, store):
    """`scan`: a list of companies checked once against the filters (see scan.py)."""
    queries = list(args.company)
    for path in args.file or ():
        queries += scan.names((sys.stdin.read() if path == "-" else Path(path).read_text()).splitlines())
    queries = list(dict.fromkeys(queries))
    if not queries:
        raise SystemExit("Name the companies to scan, or give a file of them (one a line) with --file")
    # Each company to stderr as it finishes (a long list takes minutes); the report itself comes at the end
    found = scan.scan(cfg, queries, add=args.add, least=args.min,
                      progress=lambda done, total, s: print(scan.progress_line(done, total, s), file=sys.stderr,
                                                            flush=True))
    print(scan.text(found, args.min, args.add))


def _roles(source: str, board: str, sample: list, text: str):
    """`find --roles`: the board's open roles with the text in the title, with place, pay and posted day."""
    try:
        found = sources.roles_matching(source, board, text, sample)
    except sources.SourceError as e:
        print(f"    roles: {e}")
        return
    if not found:
        print(f"    No open role with {text!r} in its title.")
    for j in found:
        facts = [x for x in ("; ".join(j.places), j.pay(), f"posted {j.posted:%Y-%m-%d}" if j.posted else "") if x]
        print(f"    {j.title}  ({' · '.join(facts)})  {j.url}" if facts else f"    {j.title}  {j.url}")


def _digest(args, cfg, store):
    # The top display.today unless --all or --limit says otherwise; the rest stay new for the next digest.
    limit = args.limit if args.limit is not None else None if args.all else cfg.today or None
    roles = set(args.role or ())  # Today's Roles checkboxes: only jobs whose title names one of these kinds
    d = build_digest(cfg, store, include_seen=args.all, score_top=args.score, limit=None if roles else limit,
                     company=args.company)
    if roles:
        d.entries = [e for e in d.entries if roles & set(rolekinds.role_kinds(e.job.title))][:limit]
    text = report.to_json(d) if args.format == "json" else report.to_markdown(
        d, more="`jobwatch digest --all`", pace=pace(cfg, store))
    if not args.peek:
        store.set_status([k for e in d.entries for k in e.keys], "shown")
    return text


def cmd_fetch(args, cfg, store):
    try:
        print(report.fetch_summary(fetch_all(cfg, store, reread=tuple(args.reread), every_board=args.all,
                                             only=args.only)))
    except ValueError as e:
        raise SystemExit(str(e)) from None


def cmd_solve(args, cfg, store):
    """`jobwatch solve BOARD`: open the board's careers page in a browser window of jobwatch's own, wait while you
    pass the site's "prove you are human" check there, then read and save the board (see challenge.py). The
    progress line is rewritten in place at a terminal, and printed once per stage otherwise."""
    from . import challenge

    if why := challenge.missing():
        raise SystemExit(why)
    tty, said = sys.stderr.isatty(), [""]

    def tick(stage: str, seconds: float):
        line = challenge.progress_line(stage, seconds, args.timeout)
        if tty:
            print(f"\r{line}\033[K", end="", file=sys.stderr, flush=True)
        elif stage != said[0]:
            print(line, file=sys.stderr, flush=True)
        said[0] = stage
    try:
        out = challenge.solve(cfg, args.board, wait=args.timeout, tick=tick, by="cli", trace=bool(args.trace))
    except challenge.BrowserMissing as e:
        raise SystemExit(f"\n{e}" if tty and said[0] else str(e)) from None
    except ValueError as e:
        raise SystemExit(str(e)) from None
    except KeyboardInterrupt:
        raise SystemExit("\nStopped: the window is closed and nothing more was read.") from None
    if tty and said[0]:
        print(file=sys.stderr)
    if args.trace:
        args.trace.write_text(json.dumps({"jobwatch": __version__, "code": str(Path(__file__).parent),  # which install
                                          "board": out.entry, "ok": out.ok, "said": out.said, "jobs": out.jobs,
                                          "asked": out.asked, "steps": out.steps, "window": out.window,
                                          "looks": out.looks}, indent=2), encoding="utf-8")
        print(f"Wrote {args.trace}", file=sys.stderr)
    print(out.said)
    if not out.ok:
        raise SystemExit(1)


REALLY_HELP = ("show it although this state file isn't the live one (a copy made by hand): a notification, popup or "
               "reminder from a copy is refused otherwise. A copy jobwatch made itself never shows one (copymark.py)")


def _live_only(args, cfg, command: str):
    """A command that notifies refuses a state file that isn't the live one, unless --really-notify."""
    try:
        copymark.require_live(cfg.state, getattr(args, "really_notify", False), command)
    except ValueError as e:
        raise SystemExit(f"jobwatch: {e}") from None


def cmd_unmark_copy(args, cfg, store):
    """`unmark-copy`: take the copy mark off this watchlist's state file."""
    store.close()
    path = Path(cfg.state).expanduser()
    print(f"{path} is no longer marked as a copy." if copymark.clear(path) else f"{path} was not marked as a copy.")


def _morning(args, cfg, store) -> str:
    """`digest --notify`: tell you the new matches in a macOS notification and save the digest page (see morning.py);
    with -o, the page is also written to that file. Nothing is marked shown."""
    if not args.dry_run:
        _live_only(args, cfg, "digest --notify")
    try:
        said = morning.run(cfg, store, dry_run=args.dry_run, by="cli")
    except closed_notice.NoticeError as e:
        raise SystemExit(str(e)) from None
    if args.out and not args.dry_run:
        args.out.write_text(morning.page(store.morning_digest()), encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    return said


def cmd_digest(args, cfg, store):
    if args.notify:
        print(_morning(args, cfg, store))
        return
    _write(_digest(args, cfg, store), args.out)


def cmd_run(args, cfg, store):
    if args.notify and not args.dry_run:
        _live_only(args, cfg, "run --notify")
    print(report.fetch_summary(fetch_all(cfg, store)), file=sys.stderr)
    if args.notify:
        print(_morning(args, cfg, store))
    else:
        _write(_digest(args, cfg, store), args.out)
    if args.dry_run:
        return
    try:  # weekly, and takes minutes: after the digest is out (see vcauto.py)
        for f in vcauto.run(cfg, store, by="cli"):
            print(f"Now watching {f.name} ({f.entry}), seen only on your VC lists until now", file=sys.stderr)
    except Exception as e:  # tried again tomorrow: the digest is done
        print(f"vc-gap: {type(e).__name__}: {e}", file=sys.stderr)


def cmd_score(args, cfg, store):
    """Score Today's unscored jobs now, most relevant first and one at a time, so stopping keeps what's done.
    `jobwatch ui` does the same in the background. --show-prompts prints the prompts it sends instead."""
    if args.show_prompts:
        info = prompt_info(cfg.prompts)
        if info["note"]:
            print(info["note"], file=sys.stderr)
        for p in info["prompts"]:
            print(f"== {p['name']}{' (edited)' if p['edited'] else ''}: {p['about']}\n{p['text']}\n")
        if info["editable"]:
            print(f"jobwatch adds this line to the job_system prompt, edited or not (softtraits.py):\n"
                  f"{softtraits.RULE}\n\nand these to the score_system prompt, edited or not, when scoring.context "
                  f"sends profile facts or a story digest (scorecontext.py):\n{scorecontext.RULE}")
        return
    if args.cost:
        return _cost(cfg, store)
    if not (cfg.resume and cfg.resume.is_file()):
        raise ConfigError("set `resume:` in the watchlist to a resume file to score fit")
    if args.context:  # this run only; the watchlist keeps its own scoring.context
        cfg = replace(cfg, score_context=args.context)
    if args.dry_run and not args.key:
        raise ValueError("--dry-run goes with a job: jobwatch score KEY --dry-run")
    if args.backend or args.model:  # this run only; the watchlist keeps its own
        backend = args.backend or cfg.backend
        if backend not in cfg.backends:
            raise ConfigError(f"--backend {backend}: not one of {', '.join(cfg.backends)} "
                              "(an API is a provider under scoring.providers)")
        model = args.model if args.model else "" if args.backend else cfg.score_model
        cfg = replace(cfg, backend=backend, score_model=model,  # a fallback the same as this run's scorer is dropped
                      score_fallback=tuple(e for e in cfg.score_fallback
                                           if fallback_entry(e) not in ((backend, ""), (backend, model))))
    # scoring.batch_api makes it the default while Claude scores first (scoring.backend, or a Claude credit entry ahead
    # of it); a job that falls to another scorer is scored as usual
    claude_first = claude_scores_first(cfg, store)
    args.batch_api = args.batch_api or (cfg.score_batch_api and claude_first)
    if args.batch_api and not claude_first:
        raise ConfigError(f"--batch-api is for Claude (scoring.backend: claude, a dated claude entry in "
                          f"scoring.fallback, or --backend claude), not {cfg.backend}")
    if args.compare:
        args.batch_api = args.batch_api and cfg.backend == "claude"  # a comparison runs on one backend
        return _compare(args, cfg, store)
    if args.keep_old is not None:
        n, scorer = store.keep_old_scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id), args.keep_old)
        print(f"Kept {n} score{'s' * (n != 1)} from scorer {scorer} as current." if n else
              f"No scores from scorer {scorer} to keep." if scorer else
              "No scores from an earlier scorer to keep.")
        return
    # scoring.daily and scoring.per_company hold back the page's background scoring, not what's asked for
    cfg = replace(cfg, score_daily=0, score_per_company=0)
    if args.key:
        return _score_one(args, cfg, store)
    if args.force:
        raise ValueError("--force goes with a job: jobwatch score KEY --force")
    if args.rescore is not None:
        # a fallback would only put one stand-in score for another, unless scoring.same_as counts its scores as
        # the backend's own (the same model through the API while agy's quota is out, say)
        cfg = replace(cfg, score_fallback=tuple(e for e in cfg.score_fallback if counts_as_main(cfg, e)))
        todo = rescore_line(cfg, store, args.rescore)
        if not todo:
            model = f" ({cfg.score_model})" if cfg.score_model else ""
            print(f"Every scored job on Today was scored by {cfg.backend}{model}.")
            if older := scorestate.status(cfg, store)["older"]:
                print(f"{plural(older, 'score')} predate the resume and stay as made until you decide: "
                      "`jobwatch scores --stale` marks them to be scored again, `--keep` keeps them.")
            return
    elif args.incomplete or args.redo_kept:
        rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
        dropped = set(store.drop_incomplete_scores(rid) if args.incomplete else store.drop_kept_scores(rid))
        what = "left requirements unjudged" if args.incomplete else "were kept from an earlier scorer"
        todo = [e for e in unscored(cfg, store, again=dropped) if e.job.key in dropped]
        print(f"{len(dropped)} score{'s' * (len(dropped) != 1)} {what}; scoring {len(todo)} of them again (the "
              f"rest aren't on Today or queued: their old score shows until they're scored)." if dropped else
              f"No score {what}.", file=sys.stderr)
        if not todo:
            return
    else:
        todo = unscored(cfg, store)
    todo = todo[:args.limit] if args.limit is not None else todo
    if not todo:
        print("Every job on Today has a fit score.")
        return
    # Groups of scoring.workers jobs scored at once (Claude), so stopping keeps every group done; --batch-api sends
    # them all, half price, and a stopped run collects its batch next time.
    size = len(todo) if args.batch_api else calls_at_once(cfg.backend, cfg.score_workers, cfg.provider(cfg.backend))
    if args.batch_api:
        print(f"Scoring {len(todo)} jobs through Claude's Message Batches API (half price; each batch takes minutes, "
              "at most a day). Stopping is safe: the next run collects what was sent.", file=sys.stderr)
    scored, failed, done = 0, {}, 0
    for start in range(0, len(todo), size):
        group = todo[start:start + size]
        before = {e.job.key: e.fit["score"] for e in group} if args.rescore is not None else {}
        for i, e in enumerate(group, start + 1):
            if not args.batch_api:
                print(f"[{i}/{len(todo)}] {e.job.display_company}: {e.job.title}", file=sys.stderr)
        n, errors = score_entries(cfg, store, group, batch=args.batch_api,
                                  progress=(lambda m: print(f"  {m}", file=sys.stderr)) if args.batch_api
                                  else (lambda m: None))
        scored += n
        failed.update(errors)
        for e in group:
            done += 1
            if e.job.key in errors:
                continue
            was = before.get(e.job.key)
            fit = e.fit
            print(f"  {f'[{done}/{len(todo)}] {e.job.display_company}: {e.job.title}: ' if size > 1 else ''}"
                  f"{f'{was:.0f} -> ' if was is not None else ''}{fit['score']:.0f}/100, must-haves "
                  f"{fit['must_haves_met']}/{fit['must_haves_total']}"
                  + (f" (by {fit['scored_by'].partition(':')[0]}, fallback: {fit['fallback']})"
                     if fit.get("fallback") else ""), file=sys.stderr)
    print(f"Scored {scored} of {len(todo)} jobs." + (f" {len(failed)} failed:" if failed else ""))
    for key, err in failed.items():
        print(f"  {key}: {err}")


def _score_one(args, cfg, store):
    """`score KEY`: this one job, whatever the page's background scoring would do with it. A job whose posting is
    closed (or found closed once, and being checked) is not scored without --force: nobody can apply to it, and a
    score is a paid call. --force scores it anyway, and scores one that has a score again."""
    job, rec = store.find(args.key)
    if not scorable(job):
        raise ValueError(f"{job.key}: {MANY_ROLES[1]}")
    if not job.description.strip():
        raise ValueError(f"{job.key}: no posting text to score")
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    if not args.force:
        if why := closed_why(rec):
            store.add_score_skipped(job.key, why["code"], "cli")
            print(f"{job.display_company}: {job.title}: {why['said']}. "
                  f"`jobwatch score {job.key} --force` scores it anyway.")
            return
        if (fit := store.score(job.key, rid)) and not fit.get("stale"):
            print(f"{job.display_company}: {job.title}: already scored {fit['score']:.0f}/100 "
                  f"(`jobwatch score {job.key} --force` scores it again).")
            print("\n".join(_fit_lines("stored", fit)))
            return
    if args.dry_run:
        return _score_dry(cfg, store, job, rid)
    was = store.score(job.key, rid)
    entry = next((e for e in scoring_line(cfg, store) if job.key in e.keys), None) or Entry(job, rec, 0.0, [])
    _, errors = score_entries(cfg, store, [entry], by="cli", force=True, progress=lambda m: None)
    if errors:
        raise ValueError(f"{job.key}: {errors[job.key]}")
    fit = entry.fit
    print(f"{job.display_company}: {job.title}: {fit['score']:.0f}/100, must-haves "
          f"{fit['must_haves_met']}/{fit['must_haves_total']}")
    if was:  # scored again: the score it replaced, then the new one, as --dry-run prints them
        print("\n".join(_fit_lines("was", was) + _fit_lines("now", store.score(job.key, rid))))


def _fit_lines(label: str, fit: dict | None) -> list[str]:
    """A score as `score KEY --dry-run` prints it: the number, the must-haves, what made it and its gaps."""
    if not fit:
        return [f"{label}: no score"]
    made = fit.get("context") or {}
    bare = not made or (made.get("mode") in (None, "", "resume") and not made.get("id"))  # the resume alone
    how = "resume only" if bare else scorecontext.LABELS.get(made.get("mode") or "resume", made.get("mode"))
    out = [f"{label}: {fit['score']:.0f}/100, must-haves {fit['must_haves_met']}/{fit['must_haves_total']} "
           f"(by {fit.get('scored_by') or 'an unnamed scorer'}; read: {how}"
           + (f", context {made['id']}" if made.get("id") else "") + ")"]
    partly = {r.get("requirement") for r in fit.get("requirements") or [] if r.get("verdict") == "partial"}
    gaps = ([gaptier.say(i) + (" (partly met)" if fit.get("gaps") and i["gap"] in partly else "")
             for i in gaptier.ordered(fit)] or gap_items(fit.get("soft_gaps")))
    out += [f"  gap: {g}" for g in gaps] or ["  no gaps"]
    return out + [f"  flag: {f}" for f in fit.get("flags") or []]  # a core cap says why the number is low


def _score_dry(cfg, store, job, rid):
    """`score KEY --dry-run`: the job scored now (with --context, --backend and --model as given), printed beside the
    score it has; nothing is saved (the call's cost is still counted, as every paid call is)."""
    results, errors = score_with_fallback(cfg, store, [job], progress=lambda m: None)
    if job.key in errors and job.key not in results:
        raise ValueError(f"{job.key}: {errors[job.key]}")
    print(f"{job.display_company}: {job.title} (dry run: nothing saved)")
    print("\n".join(_fit_lines("stored", store.score(job.key, rid)) + _fit_lines("now", results[job.key])))


def _compare(args, cfg, store):
    """score --compare N: N already-scored jobs (--stored-by: only ones that backend scored), from the lowest score
    to the highest, scored again with --backend/--model (and --prompts, edited prompts to try) and shown next to
    the stored score. Nothing is stored."""
    prompts = None
    if args.prompts:
        tried = yaml.safe_load(args.prompts.read_text(encoding="utf-8")) or {}
        if not isinstance(tried, dict):
            raise ConfigError(f"{args.prompts}: edited prompts by name (see --show-prompts), got {tried!r:.80}")
        prompts = {**cfg.prompts, **{str(k): str(v) for k, v in tried.items()}}
        if problem := check_prompts(prompts):
            raise ConfigError(f"{args.prompts}: {problem}")
    picks = compare_picks(cfg, store, args.compare, by=args.stored_by or "")
    if not picks:
        print("No job has a fit score for this resume yet" + (f" made by {args.stored_by}" if args.stored_by else "")
              + ": score some first.")
        return
    print(f"Scoring {len(picks)} jobs again with {cfg.backend}{f' ({cfg.score_model})' if cfg.score_model else ''}"
          + (f" and the prompts in {args.prompts}" if prompts else "")
          + (" (paid API calls)" if cfg.backend == "claude" else "") + "; nothing is saved.", file=sys.stderr)
    started = time.monotonic()
    results, errors = compare_scores(cfg, picks, cfg.backend, cfg.score_model, prompts=prompts,
                                     progress=lambda m: print(f"  {m}", file=sys.stderr), batch=args.batch_api)
    took = time.monotonic() - started
    cut, diffs, flips, pairs = cfg.filters.min_fit or 0, [], 0, []
    print(f"{'stored':>6} {'new':>4} {'diff':>5}  job")
    for job, old in picks:
        new = results.get(job.key)
        if not new:
            print(f"{old['score']:6.0f}  {'-':>3} {'':>5}  {job.display_company}: {job.title}  "
                  f"({errors.get(job.key, 'failed')})")
            continue
        diff = new["score"] - old["score"]
        diffs.append(diff)
        pairs.append((old["score"], new["score"]))
        crossed = cut and (old["score"] >= cut) != (new["score"] >= cut)
        flips += bool(crossed)
        print(f"{old['score']:6.0f} {new['score']:4.0f} {diff:+5.0f}  {job.display_company}: {job.title}"
              + (f"  <- other side of min_fit {cut}" if crossed else ""))
    by = {scorer_label(f["scored_by"]) for _, f in picks if f.get("scored_by")}
    print(f"\nStored scores by: {', '.join(sorted(by)) or 'the scorer before scores were labelled'}; new by: "
          f"{scorer_label(next(iter(results.values()))['scored_by']) if results else cfg.backend}")
    if diffs:
        print(f"{len(diffs)} compared: mean difference {sum(diffs) / len(diffs):+.1f}, mean size "
              f"{sum(map(abs, diffs)) / len(diffs):.1f}, largest {max(diffs, key=abs):+.0f}"
              + (f", {flips} on the other side of min_fit {cut}" if cut else ""))
        big = [(o, n) for o, n in pairs if abs(n - o) >= 10]
        print(f"{len(big)} off by 10 or more"
              + (f", {sum(n > o and o < cut for o, n in big)} of them over-scoring a job stored below min_fit {cut}"
                 if cut else "") + f"; {len(picks) - len(diffs)} failed")
    print(f"{took / len(picks):.1f} seconds a job ({took:.0f} in all, "
          f"{calls_at_once(cfg.backend, cfg.score_workers, cfg.provider(cfg.backend))} at once)")


def _cost(cfg, store):
    """`score --cost`: Settings' Fit scoring panel as text (the backends in order, the daily cap, jobs each scored
    today, in 7 days and this month, the Claude API's cost this month), then the recorded Claude runs by day."""
    s = scorestats.summary(cfg, store)

    def name(m):
        return f"{m['backend']} ({m['model'] or 'default model'})"

    print(f"Scoring with {name(s['backend'])}" + "".join(f", then {name(m)}" for m in s["fallback"])
          + (" through the Batches API" if s["batch_api"] else ""))
    print("Daily cap: none" if not s["daily"] else f"Daily cap: {s['daily']} ({s['used_today']} used today)")
    for b in s["backends"]:
        print(f"  {b['backend']:<7}{b['role']:<9} today {b['today']:>4}   7 days {b['week']:>5}   "
              f"this month {b['month']:>5}" + (f"   {b['cost']}" if b["cost"] else ""))
    c = s["claude"]
    print(f"Claude API since {c['since']}: ${c['total_usd']:.2f} (${c['recorded_usd']:.2f} recorded for "
          f"{plural(c['recorded_jobs'], 'score')}"
          + (f", ${c['estimated_usd']:.2f} estimated for {c['estimated_jobs']} from before tokens were recorded"
             if c["estimated_usd"] else "")
          + (f", {c['not_recorded_jobs']} not recorded" if c["not_recorded_jobs"] else "") + ")"
          + (f"; no price for {', '.join(c['unpriced'])}" if c["unpriced"] else ""))
    if (k := s["closed_skipped"])["total"]:
        print(f"Spared for closed postings: {plural(k['month'], 'score')} this month, {k['total']} in all "
              "(`jobwatch scores --closed`).")
    for r in store.score_costs():
        usd = scorestats.cost_usd(r)
        print(f"  {r['day']}  {r['model']}{' (batch)' if r['batch'] else ''}: {plural(r['jobs'], 'job')}, "
              f"{r['input_tokens']:,} in, {r['output_tokens']:,} out, {r['cache_read_tokens']:,} cache read  "
              + (f"${usd:.2f}" if usd is not None else "not priced"))


def cmd_credit(args, cfg, store):
    """`credit`: the Claude credit entry of scoring.fallback (an API credit that ends or renews monthly, see
    credit.py): its end or renewal day, what the ledger says it has spent against the caps, and whether it would score
    now. --test scores the one unscored job with the shortest posting through it alone (no other scorer is tried), to
    see a charge arrive."""
    entry = credit_entry(args.entry, "--entry") if args.entry else next(
        (e for e in cfg.score_fallback if credit.is_dated(e)), "")
    if not entry:
        print("No Claude credit entry in scoring.fallback (claude:claude-sonnet-5-5 until YYYY-MM-DD, or monthly DAY): "
              "the credit step is off. `--entry 'claude:MODEL monthly DAY'` shows or tests one that isn't in the "
              "watchlist.")
        return
    cfg = replace(cfg, score_fallback=(entry,))
    s = credit.status(cfg, store)[0]
    print(f"{s['entry']}: " + (f"skipped, {s['skipped']}" if s["skipped"] else "scoring"))
    over = f"this cycle (since {s['since']})" if s["monthly"] else "in all"
    print(f"  spent today ${s['spent_today']:.4f} of ${s['daily_cap']:.2f}, {over} ${s['spent_total']:.4f} of "
          f"${s['total_cap']:.2f} (Eastern days, list price)")
    if s["monthly"]:
        print(f"  {'renews' if s['renews'] else 'ends'} {s['until']}: what is unspent then is gone, so the day's cap "
              "rises as that day nears")
    for r in store.credit_ledger():
        print(f"  {r['day']}  {r['model']}: {plural(r['jobs'], 'job')}, {r['input_tokens']:,} in, "
              f"{r['output_tokens']:,} out, {r['cache_write_tokens']:,} cache write, "
              f"{r['cache_read_tokens']:,} cache read, ${r['usd']:.4f}")
    if not args.test:
        return
    if s["skipped"]:
        hold_credit(cfg, store, entry)  # a cap reached pauses the step, as a scoring run would
        raise SystemExit(f"Not testing: {s['skipped']}")
    if not (cfg.resume and cfg.resume.is_file()):
        raise ConfigError("set `resume:` in the watchlist to a resume file to score fit")
    if args.job:  # a job `unscored` leaves to the button (same role scored already): this one, by its key
        job = store.job(args.job)
        rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
        if job is None or not job.description.strip():
            raise SystemExit(f"{args.job}: no such job, or it has no posting text to score")
        if store.score(job.key, rid):
            raise SystemExit(f"{args.job} already has a fit score: nothing to test with.")
        pick = SimpleNamespace(job=job, keys=[job.key])
    else:
        todo = unscored(cfg, store)
        if not todo:
            raise SystemExit("Every job on Today has a fit score: nothing to test with.")
        pick = min(todo, key=lambda e: len(e.job.description))
    _, model = fallback_entry(entry)
    print(f"Testing with {pick.job.display_company}: {pick.job.title} ({len(pick.job.description):,} characters), "
          f"through {model} only", file=sys.stderr)
    try:
        results, errors = _step(cfg, store, [pick.job], "claude", model,
                                on_usage=lambda u: credit.record(store, u))
    except ScoringUnavailable as e:
        raise SystemExit(f"Claude couldn't score: {e}") from None
    if errors:
        key, err = next(iter(errors.items()))
        if paused_until(err):  # the account refused it (_step paused the step): a caller looping over jobs stops
            raise SystemExit(f"Claude couldn't score: {err[:300]}")
        raise SystemExit(f"Claude failed on {key}: {err[:300]}")
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    fit = results[pick.job.key]
    for key in pick.keys:
        store.save_score(key, rid, fit)
    store.log("score", f"Scored {fit['score']:.0f}/100 {pick.job.display_company}: {pick.job.title} "
                       f"({fit['scored_by'].partition(':')[2]})", by="credit test", jobs=pick.keys)
    after = credit.status(cfg, store)[0]
    print(f"Scored {pick.job.key}: {fit['score']:.0f}/100 by {fit['scored_by']}")
    print(f"  this call ${after['spent_total'] - s['spent_total']:.4f}; ledger now ${after['spent_total']:.4f} {over}")


def cmd_scorers(args, cfg, store):
    """`scorers`: each quota pool as a flag (claude_api, agy_claude_gpt, agy_gemini, local: available yes, or no and
    back at when, and why), then each step of the scoring chain, active or paused (by its own pause or its pool's:
    until when, why, and whether a run or a hand set it), from the store alone: no call, no page. --pause STEP
    --until TIME holds a step by hand, as a run does when its quota is out, and --resume STEP clears a pause; with
    --pool NAME in place of STEP they hold or free a whole pool."""
    steps = chain_steps(cfg)
    down = store.scorers_down()
    flags = pools(cfg, store)

    def name(step):
        return step.removesuffix(":")

    def find(text):
        found = next((s for s in (*steps, *down) if not s.startswith(POOL) and name(s) == text.removesuffix(":")),
                     None)
        if not found:
            raise SystemExit(f"{text} isn't a step of the scoring chain: " + ", ".join(name(s) for s in steps))
        return found, name(found)

    def target(step, verb):
        if args.pool and step:
            raise SystemExit(f"--{verb} takes a STEP or --pool NAME, not both")
        if args.pool:
            if args.pool not in {p["name"] for p in flags}:
                raise SystemExit(f"{args.pool} isn't a quota pool: " + ", ".join(p["name"] for p in flags))
            return pool_id(args.pool), f"the {args.pool} pool"
        if not step:
            raise SystemExit(f"--{verb} needs a STEP (as listed) or --pool NAME")
        return find(step)

    if args.until and args.pause is None:
        raise SystemExit("--until goes with --pause")
    if args.pool and args.pause is None and args.resume is None:
        raise SystemExit("--pool goes with --pause or --resume")
    if args.pause is not None:
        if not args.until:
            raise SystemExit("--pause needs --until, a local time as YYYY-MM-DD HH:MM")
        try:
            until = datetime.strptime(args.until, "%Y-%m-%d %H:%M")
        except ValueError:
            raise SystemExit(f"--until is a local time as YYYY-MM-DD HH:MM, not {args.until!r}") from None
        held, label = target(args.pause, "pause")
        if until <= datetime.now():
            raise SystemExit(f"{args.until} is already past")
        hold_step(store, held, until, args.reason)
        print(f"Paused {label} until {args.until} ({HELD}).")
        return
    if args.resume is not None:
        held, label = target(args.resume, "resume")
        print(f"Resumed {label}." if held in down else f"{label} isn't paused.")
        store.clear_scorer_down(held)
        return
    print("Quota pools:")
    pool_width = max(len(p["name"]) for p in flags)
    for p in flags:
        print(f"  {p['name']:<{pool_width}}  " +
              ("available: yes" if p["available"] else "available: no, " + _paused(down[pool_id(p["name"])],
                                                                                   "back at")))
    print("Steps:")
    paused = paused_steps(cfg, store)
    width = max(len(name(s)) for s in steps)
    for i, step in enumerate(steps, 1):
        p = paused.get(step)
        print(f"{i}. {name(step):<{width}}  "
              + ((_paused(p) + (f" [{p['pool']} pool]" if p.get("pool") else "")) if p else "active"))
    for step in sorted(paused.keys() - set(steps)):
        print(f"-  {name(step)} (not in the chain)  {_paused(paused[step])}")


def _paused(pause: dict, lead: str = "paused until") -> str:
    """One scorers_down row as `paused until 2026-12-01 22:00: out of quota (set by a scoring run, since ...)`."""
    def local(stamp):
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
    by_hand = pause["reason"].startswith(HELD)
    why = pause["reason"].removeprefix(HELD).removeprefix(": ")
    end = ("paused until resumed" if lead == "paused until" else "back when resumed") \
        if datetime.fromisoformat(pause["until"]) >= UNTIL_RESUMED else f"{lead} {local(pause['until'])}"
    return (end + (f": {why}" if why else "")
            + f" ({HELD if by_hand else 'set by a scoring run'}, since {local(pause['since'])})")


def cmd_cloud_check(args, cfg, store):
    """`cloud-check`: ask each cloud step of llm.order a tiny made-up question now and say of each whether it's back,
    still out or held by jobwatch's own limits (cloudcredits.check). --status: only what is kept, with no call.
    --rescore-local: mark the scores the local model stood in for, to be made again."""
    if not (cfg.llm.order and cloudcredits.cloud_steps(cfg)):
        raise SystemExit("cloud-check follows llm.order in the watchlist, and it names no cloud model here")
    if not args.status:
        cloudcredits.check(cfg, store, by="cli")
    s = cloudcredits.status(cfg, store)
    for row in [] if args.status else s["result"]:
        print(row["line"])
    if s["available"]:
        print("Cloud models: available.")
    else:
        print("Cloud models: out. The model on this computer answers.")
        for p in s["out"] if args.status else []:
            print(f"  {p['name']}: {p['why']}" + (f", tried again {pause_end(p['until'])}" if p["until"] else ""))
        if s["next_check"]:
            print(f"Next daily check (by the page): {pause_end(s['next_check'])}.")
    if args.rescore_local:
        if not s["available"]:
            raise SystemExit("Nothing marked: the cloud models are still out.")
        n = cloudcredits.mark_local_scored(cfg, store)
        print(f"Marked {n} score{'s' * (n != 1)} to be made again (`jobwatch score --rescore`, or the page's "
              "background scoring).")
    elif s["available"] and (n := len(cloudcredits.local_scored(cfg, store))):
        print(f"Scored by the local model standing in: {n} job{'s' * (n != 1)}. `jobwatch cloud-check --rescore-local` "
              "marks them to be scored again (billed as any score).")


def cmd_unscored(args, cfg, store):
    """Today's jobs with no fit score, and why: in the background scorer's line (and where), no posting text to
    score, the same role scored before this posting came in, no resume. Failures and the job being scored
    right now are what the page itself knows: see Today there."""
    why = unscored_reasons(cfg, store)
    if args.no_text:
        why = {key: w for key, w in why.items() if w["code"] == "no_text"}
    if not why:
        print("No job on Today is waiting for its posting's text." if args.no_text
              else "Every job on Today has a fit score.")
        return
    for key, w in why.items():
        job, _ = store.find(key)
        print(f"{job.display_company}: {job.title}\n  {w['text']}\n  {key}"
              + (f"\n  {job.url}" if args.no_text and job.url else ""))
    counts: dict[str, int] = {}
    for w in why.values():
        counts[w["code"]] = counts.get(w["code"], 0) + 1
    print(f"\n{len(why)} without a score: " + ", ".join(f"{n} {code.replace('_', ' ')}" for code, n in counts.items()))


def cmd_fill_text(args, cfg, store):
    """`fill-text`: give the queued, new and shown jobs with no posting text some (see filltext.py): from the
    company's board, then the job's own link; LinkedIn and Indeed pages only the person's browser can read, so those
    are listed (--open) or saved from the page's text a browser read (--set KEY --page-text FILE)."""
    if args.set:
        if not args.page_text:
            raise ValueError("--set KEY needs --page-text FILE (- reads stdin): the text the browser read "
                             "from the page")
        job, _ = store.find(args.set)
        site = filltext.browser_site(job.url)
        if not site:
            raise ValueError(f"{job.key}'s link ({job.url or 'none'}) isn't a LinkedIn or Indeed posting: use "
                             "`mark KEY --text FILE` for text from anywhere else")
        raw = (sys.stdin.read() if str(args.page_text) == "-"
               else args.page_text.expanduser().read_text(encoding="utf-8"))
        try:
            read = filltext.posting_from_page(site, raw)
        except filltext.PageError as e:
            raise SystemExit(f"{job.key}: {e}") from None
        filltext.save_page_posting(store, job.key, read)
        print(f"{job.key}: {len(read.text):,} characters of posting text saved"
              + ("; the site says it is not accepting applications any more" if read.closed else "")
              + "\n  `jobwatch score` scores it, or the page does in the background")
        return
    statuses = tuple(args.status) if args.status else filltext.STATUSES
    if args.open:  # no lookups: the jobs whose link only a browser can read
        print(filltext.open_list([j for j in filltext.textless(store, statuses) if filltext.browser_site(j.url)]))
        return
    out = filltext.fill_text(cfg, store, statuses=statuses, limit=args.limit, dry_run=args.dry_run)
    print(filltext.summary(out, args.dry_run))


def cmd_relink(args, cfg, store):
    """`relink KEY URL`: make URL the job's link, keeping the old one as the second link, and read the posting's text
    from it (see relink.py). Nothing else about the job changes."""
    text = None
    if args.text:
        text = sys.stdin.read() if str(args.text) == "-" else args.text.expanduser().read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"{args.text} is empty: leave --text out to read the posting from the link")
    print(relink.summary(relink.relink(cfg, store, args.key, args.url, text=text, keep_old=args.keep_old,
                                       reason=args.reason, dry_run=args.dry_run, keep_text=args.keep_text)))


def cmd_place(args, cfg, store):
    """`place KEY [PLACE...] --onsite|--remote`: set where a job added by hand or from an alert really is (setplace.py).
    A note says what it was. --alert-tags [--apply]: correct every job tagged remote on a LinkedIn alert's word."""
    if args.alert_tags:
        if args.key or args.remote is not None:
            raise ValueError("--alert-tags takes no job, --onsite or --remote: it goes through every such job")
        print(setplace.fix_alert_tags(store, args.apply))
        return
    if not args.key or args.apply:
        raise ValueError("give a job's key (--apply goes with --alert-tags)")
    print(setplace.set_place(store, args.key, args.places, args.remote, args.reason))


def cmd_card_facts(args, cfg, store):
    """`card-facts KEY --pay "$150K/yr" --posted "2 weeks ago"`: keep the pay chip and posted age a job site shows
    beside a posting, typed as the site writes them. They fill gaps only, and a company board read later replaces
    them (pagecard). --as-of DAY: the day the site said them. --gaps: count the LinkedIn jobs missing them."""
    if args.gaps:
        if args.key or args.pay or args.posted or args.as_of:
            raise ValueError("--gaps takes nothing else")
        print(filltext.card_gaps(store))
        return
    if not args.key or not (args.pay or args.posted):
        raise ValueError("give a job's key and --pay or --posted (or --gaps alone)")
    job = store.find(args.key)[0]
    if job.source != MANUAL:
        raise ValueError(f"{job.key} is read from its company's board; its pay and date come from there")
    if args.pay and not pagecard.card_pay(args.pay):
        raise ValueError(f'not a pay chip: "{args.pay}" (write it as the site does: "$150K/yr", "$50/hr - $60/hr")')
    if args.posted and not pagecard.is_age(args.posted):
        raise ValueError(f'not a posted age: "{args.posted}" (write it as the site does: "2 weeks ago")')
    at = datetime.fromisoformat(args.as_of).replace(hour=12, tzinfo=UTC) if args.as_of else None
    said = filltext.keep_card(store, job.key, args.pay or "", args.posted or "",
                              "the job site's page, entered by hand", at)
    if said:
        print(f"{job.key}: set {' and '.join(said)}")
        return
    job = store.find(job.key)[0]
    posted = f"{job.posted:%Y-%m-%d}" if job.posted else "none"
    print(f"{job.key}: left as it is (posted pay {job.pay() or 'unknown'}, posted date {posted})")


def cmd_repay_smartrecruiters(args, cfg, store):
    """`repay-smartrecruiters [KEY]`: read the posted pay of stored SmartRecruiters jobs that have none from their
    pages again (a pay already there is never changed)."""
    from . import srpay
    found, tried = srpay.reread(store, args.key)
    print(f"read {tried} SmartRecruiters job(s) without a posted pay; {found} now have one")


def cmd_repay(args, cfg, store):
    """`repay KEY`: read the job's posted pay again from its saved posting text, when it has none (a pay that is
    there, a board's or one set by hand, is never changed). --text FILE: read it from that text instead (what the
    posting's page shows outside its description, "Pay: $150,000 - $160,000 a year"); the saved text stays."""
    job = store.find(args.key)[0]
    given = None
    if args.text:
        given = sys.stdin.read() if str(args.text) == "-" else args.text.expanduser().read_text(encoding="utf-8")
    where = "the text given" if given is not None else "its posting text"
    if job.salary_min is not None:
        print(f"{job.key}: posted pay is already {job.pay()}; left as it is")
    elif store.read_pay(job.key, given):
        print(f"{job.key}: posted pay set to {store.find(job.key)[0].pay()}, read from {where}")
    elif given is not None:
        print(f"{job.key}: the text given states no pay")
    else:
        print(f"{job.key}: the posting text states no pay" if job.description.strip()
              else f"{job.key}: it has no posting text to read a pay from")


def cmd_text_gaps(args, cfg, store):
    """`text-gaps`: the jobs whose saved posting text states a pay they don't have, or ties a remote tag to the
    company's offices (textgaps.py). Read-only unless --apply, which sets the pays."""
    statuses = tuple(args.status) if args.status else textgaps.STATUSES
    g = textgaps.scan(cfg, store, statuses, every=args.all, apply=args.apply)
    print(json.dumps(g.to_dict(), indent=2) if args.format == "json" else textgaps.text(g, args.apply))


def cmd_text_cover(args, cfg, store):
    """`text-cover`: Today's candidate jobs counted by source: how many have posting text, a score, a recent look
    (textcover.py). Counts only; read-only."""
    c = textcover.survey(cfg, store)
    print(json.dumps(c.to_dict(), indent=2) if args.format == "json" else textcover.text(c))


def cmd_text_fetch(args, cfg, store):
    """`text-fetch`: read the posting text of the candidates that have none, from their own links (textfetch.py).
    A dry run unless --apply, and then it prints counts only."""
    r = textfetch.fetch(cfg, store, limit=args.limit, dry_run=not args.apply, every=timedelta(0) if args.again
                        else textfetch.TRIED_EVERY)
    print(json.dumps(r.to_dict(), indent=2) if args.format == "json" else textfetch.text(r, args.apply))


def cmd_title_order(args, cfg, store):
    """`title-order`: what matching a title's words in any order adds or drops on the stored jobs (titleorder.py).
    Read-only."""
    c = titleorder.compare(cfg, store.iter_jobs(tuple(args.status) if args.status else None), titles=args.titles,
                           skip=tuple(args.skip or ()))
    print(json.dumps(c.to_dict(), indent=2) if args.format == "json" else titleorder.text(c, args.shown))


RULE_LISTS = {"titles": "Job titles", "exclude_titles": "Leave out titles with",
              "exclude_text": "Leave out postings that mention", "flags": "Warnings"}


def cmd_rules(args):
    """`rules`: the title and text filters in plain words, as Settings shows them (plainrules.py). --counts says only
    how each list reads, --try puts a title through them, --examples adds what each rule finds in the saved jobs.
    Read-only."""
    cfg = config.load(args.config)
    f = cfg.filters
    filters = {"titles": f.titles, "exclude_titles": f.exclude_titles, "exclude_text": f.exclude_text,
               "flags": f.flags}
    if args.try_title:
        r = ruletry.try_title(filters, args.try_title)
        print(json.dumps(r, indent=2, ensure_ascii=False) if args.format == "json" else r["why"])
        return
    if args.counts:
        c = plainrules.counts(filters)
        if args.format == "json":
            print(json.dumps(c, indent=2))
            return
        for k, n in c.items():
            print(f"{RULE_LISTS[k]}: {n['rules']} rules; {n['chips']} words as chips, {n['sentences']} sentences, "
                  f"{n['advanced']} advanced")
        return
    views = plainrules.views(filters)
    if args.examples:
        if not Path(cfg.state).expanduser().is_file():
            raise ValueError(f"no jobs tracked yet: {cfg.state} doesn't exist")
        store = Store(cfg.state, read_only=True)
        try:
            titles, postings = plainrules.saved(store)
        finally:
            store.close()
        for k, vs in views.items():
            for v in vs:
                v["examples"] = plainrules.examples(v["pattern"], k, titles, postings)
    if args.format == "json":
        print(json.dumps(views, indent=2, ensure_ascii=False))
        return
    for k, vs in views.items():
        print(f"{RULE_LISTS[k]}:" + ("" if vs else " none"))
        for v in vs:
            name = f"{v['warning']}: " if k == "flags" else f"“{f.labels[v['pattern']]}”: " \
                if v["pattern"] in f.labels else ""
            print(f"  - {name}" + (f"advanced rule ({v['why']}): {v['pattern']}" if v["kind"] == "advanced"
                                   else v["text"]))
            if ex := v.get("examples"):
                said = "; ".join(e["title"] for e in ex["found"])
                print(f"      finds {ex['found_n']} of {ex['scanned']}" + (f": {said}" if said else ""))


def cmd_posted_dates(args, cfg, store):
    """`posted-dates`: the jobs a board's first read stored as posted that day though they were older (posteddates.py),
    each read again from its board for the true date. --reposts: those a later read of a searched board gave that
    day's date, set to unknown without reading anything. Read-only unless --apply, which writes only posting dates."""
    if args.reposts:
        if args.from_file or args.date or args.reread or args.check_pages or args.later_sample:
            raise ValueError("--reposts reads no board: it goes with --apply, --save, --skip, --shown and --format")
        found = posteddates.stamped(store, skip=args.skip or ())
        if args.save:  # before any write: the file holds every old value
            posteddates.save(found, args.save.expanduser())
        if args.apply:
            posteddates.apply(store, found)
        print(json.dumps(asdict(found), indent=2) if args.format == "json"
              else posteddates.stamped_text(found, args.apply, args.shown))
        return
    if args.from_file:
        found = posteddates.load(args.from_file.expanduser())
        found.rows = [r for r in found.rows if not any(s in r.key for s in args.skip or ())]
        found.applied = found.changed_meanwhile = 0
        reader = posteddates.Reader()
        for row in found.rows:
            if any(s in row.key for s in args.reread or ()):
                reader.read(row)
            else:
                posteddates.rejudge(row)
    else:
        found = posteddates.find(store, skip=args.skip or ())
        if not args.offline:
            posteddates.read(found, progress=lambda msg: print(msg, file=sys.stderr, flush=True))
    for said in args.date or ():
        key, _, value = said.partition("=")
        posteddates.give(found, key, value)
    if args.apply:
        if args.offline and not args.from_file:
            raise ValueError("--apply writes what the boards say: leave out --offline, or give --from FILE")
        posteddates.apply(store, found)
    if args.save:
        posteddates.save(found, args.save.expanduser())
    checks = posteddates.check_pages(posteddates.sample(found.rows, args.check_pages)) if args.check_pages else []
    sampled = posteddates.later_sample(store, found, args.later_sample) if args.later_sample else []
    if args.format == "json":
        print(json.dumps({**asdict(found), "checks": [asdict(c) for c in checks],
                          "later_sample": [asdict(r) for r in sampled]}, indent=2))
        return
    print(posteddates.text(found, args.apply, args.shown, later=args.later))
    if args.check_pages:
        print(posteddates.check_text(checks))
    if sampled:
        print(posteddates.sample_text(sampled))


def cmd_client(args, cfg, store):
    """`client KEY NAME`: name the end client of a job found through a staffing firm (the firm stays as "via", see
    client.py); `client KEY --clear` (or an empty NAME) puts the firm back."""
    print(client.summary(client.name_client(store, args.key, args.name, clear=args.clear)))


def cmd_link_activity(args, cfg, store):
    """`link-activity`: link the Activity rows that name no job yet to the job each names, when exactly one job has
    that company and title (see actjobs.py). Rows are linked when the state file is first opened by a version that
    keeps this; this is for the ones a better reading of their lines can now place."""
    print(f"{actjobs.backfill(store.db)} Activity rows linked to their jobs")


def _resume_scored(args, store, since: date):
    """`scored --resume`: the resume scores kept with jobs (resumescore.py) from a day on, newest first, with who made
    each and why a scorer ahead of that one didn't. A job whose key holds a --skip is not opened."""
    rows = [(job, r) for job, r in resumescore.kept_scores(store, since, args.by or "", tuple(args.skip or ()))
            if (r.get("score") or 0) >= args.min]
    if not rows:
        print(f"No resume scores since {since:%a %b %-d}" + (f" of {args.min:g} or more" if args.min else "")
              + (f" by {args.by}" if args.by else "") + ".")
        return
    by: dict[str, int] = {}
    for job, r in rows:
        who = resumescore.who(r["scored_by"]) if r.get("scored_by") else "unlabelled"
        by[who] = by.get(who, 0) + 1
        print(f"{r.get('score') or 0:5.1f}  {str(r.get('scored_at') or '')[:16].replace('T', ' ')}  "
              f"{job.display_company}: {job.title}\n       by {who}  {job.key}")
        for line in resumescore.passed_over_lines(r):
            print(f"       {line}")
    print(f"\n{plural(len(rows), 'resume score')} since {since:%a %b %-d}: "
          + ", ".join(f"{n} by {who}" for who, n in sorted(by.items(), key=lambda kv: -kv[1])))


def cmd_scored(args, cfg, store):
    """The fit scores made from a day on (default today), best first, with who made each: Claude, agy, or the
    on-device model as a fallback (worth scoring again with Claude: `score --rescore MIN`). --resume: the resume
    scores instead."""
    if args.resume:
        return _resume_scored(args, store, datetime.fromisoformat(day(args.since)).date())
    if not (cfg.resume and cfg.resume.is_file()):
        raise ConfigError("set `resume:` in the watchlist to a resume file to score fit")
    since = datetime.fromisoformat(day(args.since)).date()
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    rows = [(key, at, fit) for key, at, fit in store.scored_since(rid, since)
            if (fit.get("score") or 0) >= args.min
            and (not args.by or str(fit.get("scored_by") or "").startswith(args.by + ":"))]
    if not rows:
        print(f"No fit scores since {since:%a %b %-d}" + (f" of {args.min:g} or more" if args.min else "")
              + (f" by {args.by}" if args.by else "") + ".")
        return
    by: dict[str, int] = {}
    for key, at, fit in sorted(rows, key=lambda r: -(r[2].get("score") or 0)):
        job, rec = store.find(key)
        who = scorer_label(str(fit.get("scored_by") or "")) or "unlabelled"
        by[who] = by.get(who, 0) + 1
        print(f"{fit.get('score') or 0:5.1f}  {at:%m-%d %H:%M}  {job.display_company}: {job.title}"
              + (" (closed)" if rec.get("closed") else "") + f"\n       by {who}  {key}")
    print(f"\n{plural(len(rows), 'score')} since {since:%a %b %-d}: "
          + ", ".join(f"{n} by {who}" for who, n in sorted(by.items(), key=lambda kv: -kv[1])))


def _scores_status(cfg, store):
    s = scorestate.status(cfg, store)
    print(f"{plural(s['scored'], 'job')} with a fit score; the resume is {s['resume']}.")
    if s["older"]:
        print(f"{s['older']} of the scores were made under an older resume (stale, shown as such): "
              f"{s['older_open']} on Today or queued, {s['older_queued']} queued"
              + (f", {s['older_min']} at {s['min_fit']}+" if s["min_fit"] else "") + ".")
        for r in s["by_resume"]:
            print(f"  {r['jobs']:>5}  {r['resume']}  (newest {r['last']})")
        print("Decide what the change means: `jobwatch scores --stale [--min N] [--queued] --reason WHY` scores "
              "them again, `jobwatch scores --keep` keeps them as they are.")
    else:
        print("Every score was made under the resume now (or kept as made).")
    if s["marked"]:
        print(f"{s['marked']} marked stale, waiting to be scored again (`jobwatch score --rescore`, the page's "
              "scorer or the Score button; `jobwatch scores --unmark` takes it back).")
    if s["other_scorer"]:
        print(f"{s['other_scorer']} were made by another version of shortlist-ai: that alone never makes a score "
              "stale.")
    mode = s["context"]["mode"]
    print(f"The scorer reads: {scorecontext.LABELS[mode]} (scoring.context: {mode}"
          + (f", context {s['context']['id']}" if s["context"]["id"] else "") + "); `--show-context` shows it all.")
    if s["other_context"]:
        print(f"{s['other_context']} were made with another scoring.context: they stand as made (a context change "
              "never makes a score stale); `jobwatch scores --stale --min N` scores the ones you pick again.")
    if s["last"]:
        print(f"Last decision: {s['last']['action']} on {s['last']['at'][:10]}, {s['last']['jobs']} jobs"
              + (f" ({s['last']['reason']})" if s["last"]["reason"] else "") + ".")


def _closed_saved(store):
    """`scores --closed`: the scores not made because the posting was closed (nothing automatic scores such a job:
    see watch.closed_why), so the saving shows."""
    s = scorestats.closed_skipped(store, scorestats.average_cost(store))
    if not s["total"]:
        print("No score has been skipped for a closed posting yet (a closed job is never scored on its own; "
              "pressing Score on it still scores it).")
        return
    print(f"Scores not made because the posting was closed: {s['today']} today, {s['week']} in the last 7 days, "
          f"{s['month']} this month, {s['total']} in all ({s['closed']} found closed twice, {s['checking']} found "
          "closed once and being checked). Each job counts once a day.")
    if s["saved_usd"] is not None:
        print(f"At your recorded Claude cost per score that is about ${s['saved_usd']:.2f} not spent (an estimate; "
              "a local or agy score costs nothing per call).")


def _judge_gaps(cfg, store):
    """`scores --judge-gaps`: a model reads each stored score's gap lines that trip a guardrail (gapjudge.py)."""
    if not cfg.gap_rules:
        print("No guardrails beside your profile (guardrails.yaml), so no gap is checked against them.")
        return
    fits = list(store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id)).values())
    asked, answered = gapjudge.judge(cfg, store.path, fits)
    if not asked:
        print("Nothing new to check: every gap line that trips a guardrail has its answer.")
        return
    print(f"Checked {answered} of {plural(asked, 'gap line')} that trip a guardrail. No fit score changed.")
    if answered < asked:
        print("The rest had no answer from a model: they stay hard gaps until the next check.")


STORY_TOP = 10


def _story_check(args, cfg, store):
    """`scores --story-check`: the fit scores' gaps against your stories (storyfit.py), a dry run unless --apply."""
    bank, problems = storyfit.load_bank(cfg)
    for problem in problems:
        print(f"Left out of the check: {problem}", file=sys.stderr)
    if not bank:
        print("No stories yet, so nothing to check: add some with Find a story on a job's prep sheet, the save_story "
              "tool, or a story file (stories: in the watchlist; see examples/stories.yaml).")
        return
    if args.apply and not (args.keys or args.all):
        raise ValueError("--apply keeps the evidence for the jobs you name: give KEY ... or --all")
    fits = store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id))
    keys = [store.find(k)[0].key for k in args.keys] if args.keys else sorted(fits)
    # what is kept is never judged by words alone while a model can answer: they pick the wrong story
    model = args.by == "local" or (args.by == "auto" and bool(args.keys or args.apply))
    ask, who, judge = None, "local", "the local model"
    if cfg.llm.order:
        who, judge = "order", f"a model of your llm.order ({llmorder.describe(cfg)})"
        ask = lambda system, messages: llmorder.complete(  # noqa: E731
            cfg, llmorder.Prompt(system, messages, storyfit.MAX_TOKENS))[0]
    run = storyfit.run(store, keys, {k: fits[k] for k in keys if k in fits}, bank, model=model,
                       progress=lambda msg: print(msg, file=sys.stderr), ask=ask, who=who,
                       template=promptbook.edited(cfg, "story_fit"))
    how = f"your stories' skills and words and {judge}" if model else "your stories' skills and words"
    told = f"{len(bank)} stor{'y' if len(bank) == 1 else 'ies'}"
    print(f"Checked {plural(run.checked, 'scored job')} against your {told} by {how}.")
    notes = {ev["note"] for _, ev, *_ in run.found if ev.get("note")}
    for note in sorted(notes):
        print(f"Note: {note}.")
    more = [r for r in run.found if r[3] > r[2]]
    print(f"{plural(len(run.found), 'job')} would have gaps covered or partly covered; {len(more)} of them gain "
          f"must-haves ({sum(r[3] - r[2] for r in more)} in all).")
    total = {key: (fits[key].get("must_haves_total") or 0) for key, *_ in run.found}
    top = sorted(run.found, key=lambda r: (-(r[3] - r[2]), -((r[5] or r[4]) - r[4]), r[0]))[:STORY_TOP]
    if top:
        print(f"Top {len(top)} by change:")
    for key, _ev, before, after, score, adj in top:
        job, _ = store.find(key)
        fit_part = f"fit {score:.0f} -> {adj:.0f}" if adj else f"fit {score:.0f}"
        print(f"  +{after - before} must-have{'s' if after - before != 1 else ''}  {before}/{total[key]} -> "
              f"{after}/{total[key]}  {fit_part}  {job.display_company}: {job.title}  {key}")
    if not args.apply:
        print("Dry run: nothing was kept. `jobwatch scores --story-check --apply KEY ...` (or --all) keeps it for the "
              "page, `show` and the digest; fit scores are never changed.")
        return
    found = {key: ev for key, ev, *_ in run.found}
    # with no answer from a model, evidence one judged earlier is better than what the words say now
    kept = {k for k in run.unanswered if (store.story_evidence(k) or {}).get("by", "tags") != "tags"}
    for key in keys:
        if key not in kept:
            store.save_story_evidence(key, found.get(key))
    if kept:
        print(f"No model answered for {plural(len(kept), 'job')} one had judged before: left as they were.")
    saved = len(set(found) - kept)
    print(f"Kept story evidence for {plural(saved, 'job')} (and cleared it for "
          f"{plural(len(keys) - len(kept) - saved, 'other')} checked). Fit scores weren't changed"
          + ("; Settings > Display counts it toward the fit minimum." if not cfg.story_fit else "."))


def cmd_scores(args, cfg, store):
    """Whether the fit scores still stand against the resume, and the decision about them. A new resume leaves
    every score as it is, flagged stale on the page when made under an older one; nothing is scored again until
    --stale (mark them: the page's scorer, the Score button and `score --rescore` pick them up) or --keep (the
    current resume is their baseline)."""
    if args.closed:
        return _closed_saved(store)
    if args.recompute:
        return _recompute(args, cfg, store)
    if args.drift:
        return _drift(args, cfg, store)
    if args.save or args.since:
        now = scoresnapshot.read_now(store.newest_scores(), cfg.education)
        if args.save:
            scoresnapshot.save(Path(args.save), now)
            print(f"Saved {plural(len(now), 'score')} as read to {args.save}.")
            return
        names = {r["key"]: f"{r['company']}: {r['title']}" for r in store.db.execute(
            "SELECT key, COALESCE(json_extract(data, '$.company_name'), company) AS company, "
            "json_extract(data, '$.title') AS title FROM jobs")}
        before = json.loads(Path(args.since).read_text(encoding="utf-8"))
        print("\n".join(scoresnapshot.compare(before, now, args.cut, names)))
        return
    if args.degrees:
        found = degreeaudit.audit(store.newest_scores(), cfg.education)
        print("\n".join(degreeaudit.render(found, args.cut, args.missed, args.limit or 0)))
        return
    if not (cfg.resume and cfg.resume.is_file()):
        raise ConfigError("set `resume:` in the watchlist to a resume file to score fit")
    stale_by = args.stale and args.by in STALE_BY
    if (args.keys or args.all or args.apply) and not args.story_check and not (
            stale_by and not args.keys and not args.all):
        raise ValueError("KEY, --all and --apply go with --story-check or --recompute (--apply also with --stale "
                         "--by BACKEND)")
    if args.stale and args.by not in (*STALE_BY, "auto"):
        raise ValueError(f"with --stale, --by is the backend that made the scores: {', '.join(STALE_BY)}")
    if args.story_check and args.by not in ("auto", "tags", "local"):
        raise ValueError("with --story-check, --by is auto, tags or local")
    if args.context and not args.show_context:
        raise ValueError("--context goes with --show-context (to score with one: jobwatch score KEY --context ...)")
    if args.show_context:
        ctx = scorecontext.build(cfg, args.context)
        if args.json:
            print(json.dumps(scorecontext.as_dict(ctx), indent=2))
        else:
            print(scorecontext.render(ctx))
    elif args.story_check:
        _story_check(args, cfg, store)
    elif args.judge_gaps:
        _judge_gaps(cfg, store)
    elif stale_by:
        _stale_by(args, cfg, store)
    elif args.stale:
        n = scorestate.mark_stale(cfg, store, args.reason, args.min, args.queued)
        print(f"Marked {plural(n, 'score')} stale"
              + (": `jobwatch score --rescore` scores them again (the page does when background scoring is on)."
                 if n else "."))
    elif args.keep:
        n = scorestate.keep(cfg, store, args.reason)
        print(f"Kept {plural(n, 'score')} as made: the current resume is their baseline. Nothing was scored.")
        if other := scorestate.status(cfg, store)["other_context"]:
            print(f"{plural(other, 'score')} made with another scoring.context stand as made too (each says which "
                  "context made it); new scores use the context now.")
    elif args.unmark:
        n = scorestate.unmark(store)
        print(f"Took back {plural(n, 'mark')}: those scores stand as they are.")
    elif args.log:
        rows = scorestate.decisions(store.db, args.limit or 20)
        for d in reversed(rows):
            print(f"{d['at'][:16].replace('T', ' ')}  {d['action']:<6} {d['jobs']:>5} ({d['scope']})  {d['resume']}"
                  + (f"  {d['reason']}" if d["reason"] else ""))
        if not rows:
            print("No decision made yet.")
    else:
        _scores_status(cfg, store)


STALE_BY = ("claude", "agy", "local")  # `scores --stale --by`: the backend whose scores to mark


def _stale_by(args, cfg, store):
    """`scores --stale --by BACKEND`: mark stale the scores that backend made (with --min and --queued, those of
    them); a dry run unless --apply, since scoring them again spends credit: how many, how many 90+, and about what
    scoring them again costs at the Claude API's recorded cost per score."""
    keys, scope = scorestate.pick(cfg, store, args.min, args.queued, args.by)
    picked = set(keys)
    high = sum(1 for r in store.newest_scores() if r["key"] in picked and (r["score"] or 0) >= 90)
    if args.apply:
        n = scorestate.mark_stale(cfg, store, args.reason, args.min, args.queued, by=args.by)
        print(f"Marked {plural(n, 'score')} stale ({scope}): `jobwatch score --rescore` scores them again (the page "
              "does when background scoring is on).")
        return
    each = scorestats.average_cost(store)
    cost = (f"about ${len(keys) * each:.2f} to score again on the Claude API (${each:.3f} a score, as recorded)"
            if each is not None else "no Claude API cost recorded to estimate from")
    same = (f" --min {args.min:g}" if args.min is not None else "") + (" --queued" if args.queued else "")
    print(f"Would mark {plural(len(keys), 'score')} stale ({scope}), {high} of them 90+: {cost}. A dry run: "
          f"`jobwatch scores --stale --by {args.by}{same} --apply` marks them.")


def _drift(args, cfg, store):
    """`scores --drift`: the scores' spread week by week and what changed under them (scoredrift.py), read only."""
    split = date.fromisoformat(args.split) if args.split else None
    sources = scoredrift.context_sources(cfg) if cfg.resume and cfg.resume.is_file() else None
    jobs = store.db.execute("SELECT key, json_extract(data, '$.title') AS title, first_seen FROM jobs").fetchall()
    titles = {r["key"]: r["title"] or "" for r in jobs}
    seen = {r["key"]: datetime.fromisoformat(r["first_seen"]).astimezone().date() for r in jobs}
    print("\n".join(scoredrift.render(scoredrift.rows(store), titles, split, sources, seen)))


def _recompute(args, cfg, store):
    """`scores --recompute`: each job's newest score worked out again from its own verdicts by the scorer in use,
    with no model call (recompute.py); a dry run unless --apply."""
    if args.keys or args.all:
        raise ValueError("KEY and --all go with --story-check")
    tag = "years_short" if args.years_short else ""
    if args.undo:
        if not args.apply:
            n = sum(1 for r in store.newest_scores() if (f := json.loads(r["result"])).get("recomputed")
                    and (not tag or f.get("recomputed_for") == tag))
            print(f"Would remove {plural(n, 'recomputed score')}, so each job shows the score it was worked out from. "
                  f"A dry run: `jobwatch scores --recompute{' --years-short' * bool(tag)} --undo --apply` removes "
                  "them.")
            return
        n = store.drop_recomputed_scores(tag)
        print(f"Removed {plural(n, 'recomputed score')}: each job shows the score it was worked out from again.")
        return
    try:
        from shortlist_ai.score import score_of
    except ImportError:
        raise ScoringUnavailable("this shortlist-ai can't recompute a score from its verdicts (it has no "
                                 f"score_of): upgrade it. {INSTALL_HINT}") from None
    pick, why = None, Counter()
    if args.years_short:
        try:
            from shortlist_ai.years import min_years, years_share
        except ImportError:
            raise ScoringUnavailable("this shortlist-ai can't count years in proportion: upgrade it. "
                                     f"{INSTALL_HINT}") from None

        def pick(fit):
            read, unread = recompute.years_lines(fit, years_share, min_years)
            why.update(read=read, unread=unread, jobs=bool(read))
            return bool(read)
    p = recompute.plan(store, cfg.cache, scorer_id(), score_of, pick=pick, tag=tag)
    if args.apply:
        recompute.apply(store, p)
    print("\n".join(recompute.render(store, p, args.apply, args.limit or 0)))
    if args.years_short:
        print(f"{plural(why['read'], 'partial years line')} counted in proportion, on {plural(why['jobs'], 'job')}; "
              f"{why['unread']} more state years but keep nothing to read the share from (left a flat half).")


def cmd_doctor(args, cfg, store):
    """`doctor`: why a draft failed, in one screen (see doctor.py): the UI log's errors by root cause, the draft
    requests it logged with their times, the local model server's probe and launchd job, the scoring chain, and one
    sentence when a known cause fits."""
    rep = doctor.run(cfg, store, since=args.since, drafts=args.drafts, log=args.log,
                     probe=None if args.no_probe else doctor.probe_model)
    print(doctor.as_json(rep) if args.format == "json" else "\n".join(doctor.render(rep)))


def cmd_activity(args, cfg, store):
    """What the page and the schedule did (board checks, mail read, scores, failures), as the page's Activity
    lists it, the oldest first so the newest ends the list."""
    try:
        wanted = [re.compile(p, re.IGNORECASE) for p in args.match]
    except re.error as e:
        raise ValueError(f"--match: not a valid regex ({e})") from None
    since = day_start(datetime.fromisoformat(day(args.since)).date()) if args.since else ""
    # the limit counts matches, so a text search reads every entry that --since, --kind and --notable leave
    rows = store.activity(limit=-1 if wanted or args.count else args.limit, kind=args.kind, since=since,
                          notable=args.notable)
    if wanted:
        def says(a):
            text = "\n".join([a["text"], *(a["detail"] if args.details else [])])
            return any(w.search(text) for w in wanted)
        rows = [a for a in rows if says(a)]
    if args.count:  # all of them, not the newest --limit
        print(len(rows))
        return
    rows = rows[:args.limit]
    if not rows:
        print("No activity" + (f" since {args.since}" if args.since else "") + (" matching" if wanted else "") + ".")
        return

    def say(line):
        print(line if args.width <= 0 or len(line) <= args.width else line[:max(args.width - 1, 0)] + "…")
    for a in reversed(rows):
        at = datetime.fromisoformat(a["at"]).astimezone()
        first, *rest = a["text"].splitlines() or [""]
        say(f"{at:%m-%d %H:%M}  {a['kind']:<7}{'' if a['ok'] else 'FAILED '}{'* ' if a['notable'] else ''}{first}"
            + (f"  ({a['by']})" if a["by"] else ""))
        for line in (rest + a["detail"]) if args.details else []:
            say(f"{'':21}{line}")


def cmd_show(args, cfg, store):
    job, rec = store.find(args.key)
    if args.posting:  # just the posting, for tailoring a resume to it (`resume draft NAME FILE`)
        _write(job.to_text(), None if args.posting == "-" else Path(args.posting).expanduser())
        return
    status = rec["status"] + (f" ({rec['note']})" if rec.get("note") else "")
    state, how = closed_state(rec), CLOSED_HOW.get(store.closed_how(job.key) or "")
    closed = (f", closed {local_day(rec['closed'])}" + (f" ({how})" if how else "") if state == "closed"
              else f", may have closed {local_day(rec['closed'])} (checking)" if state else "")
    via = f" (via {rec['via']})" if rec.get("via") else ""
    text = job.to_text().replace(f"Pay: {job.pay()}\n", "", 1) if job.pay() else job.to_text()  # the Pay line below
    print(f"{text}\n---\n{job.key}: {status}, first seen {local_day(rec['first_seen'])}{via}{closed}")
    print(f"Source: {report.found_on(job, rec.get('via'))}")
    print(report.seen_line(job, rec))
    if job.link_note:
        print(f"Link: {job.link_note}")
    if same := dupes.check(store, job.key):
        print(f"Check: {same.line}")
    if staffing := cfg.staffing(job):
        print(f"Check: {staffing_warning(staffing, job.agency)}\n"
              f"{staffing_label(staffing, job.agency)}: {STAFFING_WHY[staffing]}")
    if (contacts := load_contacts(cfg)) and (known := contacts.at(job.display_company, job.company)):
        print("\n".join(report.know_lines(known, most=10)))
    if home := store.candidate_home(job):
        print(f"Your applications there (sign in): {home}")
    fit = (store.score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id))
           if scorable(job) and cfg.resume and cfg.resume.is_file() else None)
    if travels := travel.line(job, cfg.filters_for(job), fit):
        print(travels)
    # Why a job that came in isn't on Today: the first filter it fails.
    if hidden := rejection(job, cfg.filters_for(job), fit, first_seen=rec.get("first_seen")):
        print(hidden_line(*hidden))
    if not scorable(job):
        print(f"{MANY_ROLES[1]}.")
    elif fit:
        print("\n".join(report.fit_lines(fit)))
    if scored := store.package(job.key).resume_score():
        print("\n".join(resumescore.lines(scored)))
    pay, est = levels.for_one_job(cfg, store, job), lca.for_one_job(cfg, job, unposted_only=True)
    print(paysources.line(paysources.gather(cfg, store, job, pay, est)))
    # How the Levels.fyi and LCA figures were worked out, with their credit: estimates, so not for a job with posted pay
    if (more := [*(report.pay_lines(pay, job)[1:] if isinstance(pay, levels.Estimate) and not job.pay() else []),
                 *report.lca_lines(est)]):
        print("\n".join(more))


def _mark_company(args, cfg, store):
    """`mark STATUS --company NAME`: every job at the company, or the ones in --only-status (see company.mark_all)."""
    if len(args.what) != 1 or args.what[0] not in STATUSES:
        raise ValueError(f"with --company, give the status alone, not a job: {', '.join(STATUSES)}")
    for flag in ("url", "text", "attach"):
        if getattr(args, flag, None):
            raise ValueError(f"--{flag} is for one job: leave it out with --company")
    if getattr(args, "title", None) is not None:  # an empty one too: it clears
        raise ValueError("--title is for one job: leave it out with --company")
    status = args.what[0]
    r = company.mark_all(store, args.company, status, tuple(args.only_status or ()), args.include_active,
                         args.dry_run, note=args.note, add_note=args.add_note, on=args.on, next_step=args.next,
                         follow_up=args.follow_up, round=args.round, length=args.length)
    print(company.mark_all_text(r))
    keys = [c["key"] for c in r["changed"]]
    if keys and not args.dry_run:
        for k in keys if status == "queued" else ():
            if same := dupes.check(store, k):  # queued all the same: the person decides
                print(f"  Check {k}: {same.line}")
        reminders.refresh(cfg, store, keys)


def cmd_mark(args, cfg, store):
    if getattr(args, "company", None):
        return _mark_company(args, cfg, store)
    if any(getattr(args, a, None) for a in ("only_status", "include_active", "dry_run")):
        raise ValueError("--only-status, --include-active and --dry-run are for --company")
    if not hasattr(args, "keys"):  # `mark [STATUS] KEY...` or `mark KEY... STATUS`; without one, each keeps its own
        what = args.what
        status, *keys = (what if what[0] in STATUSES else (what[-1], *what[:-1]) if what[-1] in STATUSES
                         else (None, *what))
        if not keys:
            raise ValueError("which job? give its key, posting id or company")
        args.status, args.keys = status, keys
    if args.note is not None and not args.note.strip():  # a "$(...)" that failed and printed nothing, most likely
        raise ValueError("--note is empty and would erase the note; leave it out to keep the note")
    keys = [store.find(k)[0].key for k in args.keys]
    title = getattr(args, "title", None)
    if title is not None and len(keys) > 1:
        raise ValueError("--title is for one job: give just one")
    lost = {k: store.would_replace(k, args.note) for k in keys}  # the notes --note is about to replace
    if args.status:
        store.set_status(keys, args.status, args.note, on=getattr(args, "on", None))
    else:
        for k in keys:
            store.track(k, note=args.note, applied=getattr(args, "on", None))
    for k, n in lost.items():
        if n:
            print(f"  {k}: replaced a {n:,}-character note; bring it back with `jobwatch notes {k} --undo`")
    if text := getattr(args, "text", None):
        text = sys.stdin.read() if str(text) == "-" else text.read_text()
        for k in keys:
            store.set_description(k, text)
    for k in keys:
        store.track(k, next_step=getattr(args, "next", None), follow_up=getattr(args, "follow_up", None),
                    round=getattr(args, "round", None), length=getattr(args, "length", None))
        if getattr(args, "final", False) or getattr(args, "no_final", False):
            rid = timeline.flag_next(store, k, bool(args.final))
            print(f"  {k}: round #{rid} is {'now' if args.final else 'no longer'} the final round")
        if getattr(args, "url", None) is not None:
            print(f"  {k}: {set_link(store, k, args.url)}")
        if title is not None:
            job, before = store.set_title(k, title)
            kept = f"posted as {job.posted_as}" if job.posted_as else "as posted"
            print(f"  {k}: title: {before} -> {job.title} ({kept})")
        if getattr(args, "add_note", None):
            store.add_note(k, args.add_note, source="you")
        print(f"{k}: {args.status or store.find(k)[1]['status']}")
        if getattr(args, "follow_up", None) and (heads_up := appstatus.follow_warning(store, k)):
            print(heads_up)
        if args.status == "queued" and (same := dupes.check(store, k)):  # queued all the same: the person decides
            print(f"  Check: {same.line}")
        _attach(store.package(k), getattr(args, "attach", None) or [])
    reminders.refresh(cfg, store, keys)


def _attach(pkg, files: list[Path], kind: str | None = None):
    for f in files:
        name = pkg.attach(f.name, f.expanduser().read_bytes(), kind)
        print(f"  kept {f.name} as {pkg.dir / name}")


def _pairs(d: dict, prefix: str = "") -> list[dict]:
    out = []
    for q, a in d.items():
        if isinstance(a, dict):  # a form's sections: {"Links": {"LinkedIn": ...}} -> "Links / LinkedIn"
            out += _pairs(a, f"{prefix}{q} / ")
        else:
            text = "" if a is None else ("Yes" if a else "No") if isinstance(a, bool) else str(a)  # YAML: no -> False
            out.append({"question": f"{prefix}{q}", "answer": text})
    return out


def _answers(path: Path) -> list[dict]:
    """A YAML or JSON file of form answers: {question: answer, ...} (sections nested or not) or
    [{question, answer}, ...]."""
    try:
        raw = yaml.safe_load(path.expanduser().read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"{path}: not valid YAML, put quotes around a question with a colon in it ({e})") from None
    if isinstance(raw, dict):
        return _pairs(raw)
    if isinstance(raw, list):
        return raw
    raise ValueError(f"{path}: expected question: answer pairs, or a list of {{question, answer}}")


def cmd_attach(args, cfg, store):
    pkg = store.package(args.key)
    if unknown := [n for n in args.remove or [] if not pkg.file(n)]:  # all or nothing: a typo removes none
        kept = ", ".join(f["name"] for f in pkg.data()["files"]) or "no files"
        raise ValueError(f"no file {', '.join(map(repr, unknown))} in this package (it keeps: {kept}); "
                         "nothing was changed")
    _attach(pkg, args.files, args.kind)
    for name in dict.fromkeys(args.remove or []):
        pkg.remove(name)
        print(f"  removed {name} (moved to {pkg.dir / REMOVED}, not deleted)")
    if args.files:  # an older build is never dropped by itself: say it is still there, and how to take it out
        new = {pkg.same(f.expanduser().read_bytes()) for f in args.files}
        others = [f["name"] for f in pkg.data()["files"] if f["kind"] == "resume" and f["name"] not in new]
        if others and any(pkg.file(n).get("kind") == "resume" for n in new if n):
            print(f"  also still kept: {', '.join(others)} (take one out: `jobwatch attach {args.key} --remove NAME`)")
    dropped = pkg.write(answers=_answers(args.answers) if args.answers else None,
                        note=args.message.expanduser().read_text(encoding="utf-8") if args.message else None)
    askedpay.keep(store, pkg.key)
    if dropped:
        print(f"Not kept (jobwatch never saves a password or private number): {'; '.join(dropped)}\n")
    cmd_package(args, cfg, store)


def cmd_secret_answers(args, cfg, store):
    """Application packages holding a password or private number an earlier version saved: listed, or deleted."""
    if args.labels:
        if args.remove or not args.key:
            raise ValueError("--labels shows one job's field labels: give its key, without --remove")
        return print(secretanswers.labels(store, args.key))
    found = (secretanswers.remove if args.remove else secretanswers.stored)(store, args.key or "")
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.format == "json"
          else secretanswers.text(found, removed=args.remove))


def cmd_applicant(args):
    """Which of your details the browser extension has to fill with: the fields set and not set, never their values."""
    have = autofill.filled(config.load(args.config).applicant)
    if args.format == "json":
        return print(json.dumps(have, indent=2))
    for name, how in have.items():
        print(f"{name:<18} {how}")
    blank = [n for n in ("work_authorized", "needs_sponsorship") if have[n] == "not set"]
    if blank:
        print(f"\nThe extension leaves a form's questions about {' and '.join(blank)} blank until you set it "
              "(`jobwatch ui`, Settings).")
    if have["country"] == "not set":
        print("\nWith no country set, it leaves blank any work authorization or sponsorship question that names a "
              "country other than the job's.")


def cmd_legal_answers(args, cfg, store):
    """Work authorization and sponsorship answers on sent applications, checked against your applicant settings."""
    found = legalanswers.audit(store, cfg.applicant, tuple(args.skip or ()))
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.format == "json"
          else legalanswers.text(found, every=args.all, since=args.since or ""))


def cmd_package(args, cfg, store):
    pkg = store.package(args.key)
    d = pkg.data()
    print(pkg.context() or "Nothing kept yet. Add what you sent with `jobwatch attach`.")
    if d["posting_saved"]:
        print(f"\nPosting as it read on {d['posting_saved']}: {pkg.dir / 'posting.md'}")
    print(f"Folder: {pkg.dir}")


def cmd_add(args, cfg, store):
    link, company, title = args.url or "", "", ""
    if len(args.job) == 1 and re.match(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+/", args.job[0]):
        link, company = args.job[0], args.company or watched_name(cfg, args.job[0])
    elif len(args.job) == 2:
        company, title = args.job
    else:
        raise ValueError("give a link to the posting, or the company and the job title")
    text = "" if not args.text else sys.stdin.read() if str(args.text) == "-" else args.text.read_text()
    job, read = save_job(store, link, company, title, text, status=args.status, note=args.note, applied=args.on,
                         location=args.location or "", boards=cfg.boards)
    store.track(job.key, next_step=args.next, follow_up=args.follow_up, round=args.round, length=args.length)
    if args.add_note:
        store.add_note(job.key, args.add_note, source="you")
    reminders.refresh(cfg, store, [job.key])
    how ="read from the link" if read else "with the posting's text" if text.strip() else ""
    print(f"{job.key}: {args.status}" + (f" ({job.display_company}, {job.title}; {how})" if how else ""))
    if same := dupes.check(store, job.key):
        print(f"  Check: {same.line}")
    if offer := suggest.watch_offer(cfg, job, link, suggest.declined(store)):
        name = shlex.quote(offer["company"])
        print(f"  Watch {offer['company']} for new roles? jobwatch suggest --add {name} "
              f"(or --dismiss {name}, and it isn't asked again)")


def cmd_dupes(args, cfg, store):
    """Pairs of tracked jobs that are (maybe) the same opening, where you acted on one: read-only. With --merge, the
    entries that become one with the company board's posting (boardmerge.py): a dry run, or --apply."""
    if args.apply and not args.merge:
        raise ValueError("--apply is for --merge: the pairs alone change nothing")
    if args.merge:
        found = boardmerge.plan(cfg, store)
        for m in found.matches if args.apply else ():
            boardmerge.apply(cfg, store, m)
        print(boardmerge.text(found, args.apply))
        return
    print(dupes.pairs_text(dupes.pairs(store, strong_only=args.strong)))


def cmd_resolve(args, cfg, store):
    """Rows whose client isn't named (Ladders), matched to a named twin: a dry run, or --apply to skip them."""
    if args.name:
        key, company = args.name
        job = resolve.name_client(store, key, company)
        print(f"{job.key}: client named {job.display_company}; Today lists it again.")
        return
    found = resolve.twins(store)
    if args.only:
        found = resolve.only(found, args.only)
    if args.apply:
        resolve.apply(store, found)
    print(resolve.text(found, args.apply))
    if args.explain:
        for job, lines in resolve.near_misses(store, found):
            print(f"\nno match: {job.title}  {job.pay()}  `{job.key}`")
            print("\n".join(f"  {line}" for line in lines))


def cmd_board_first(args, cfg, store):
    """The LinkedIn and Indeed jobs with no text, by what's known of their company's own board (boardfirst.report); with
    --text, the backfill for the ones that already have text: a dry run that looks live, or --apply."""
    if args.probe < 0:
        raise SystemExit("--probe takes a number of companies, 0 or more")
    if args.apply and not args.text:
        raise ValueError("--apply is for --text: it relinks the jobs that already have text")
    if args.text:
        r = boardfirst.backfill_text(cfg, store, scope=args.text_scope, limit=args.limit, dry_run=not args.apply,
                                     **({"every": timedelta(0)} if args.again else {}))
        print(json.dumps(boardfirst.text_dict(r), indent=2) if args.format == "json" else boardfirst.text_summary(r))
        return
    r = boardfirst.report(cfg, store, probe=args.probe, bucket=args.bucket or "", scope=args.scope,
                          text=args.text_scope)
    print(json.dumps(boardfirst.to_dict(r), indent=2) if args.format == "json" else boardfirst.text(r))


def cmd_advice(args, cfg, store):
    """How the queue-or-skip suggestions fall across Today's jobs, by rule; with keys, those jobs' card lines."""
    if args.keys:
        rows = []
        for key in args.keys:
            try:
                rows.append(advice.explain(cfg, store, key))
            except KeyError as e:
                raise SystemExit(e.args[0]) from None
        print(json.dumps(rows, indent=2) if args.format == "json" else "\n\n".join(
            f"{r['title']} ({r['key']})\n  places:  {'; '.join(r['places']) or 'none listed'}\n"
            f"  fit:     {r['fit'] if r['fit'] is not None else 'not scored'}\n{advice.why_text(r['why'])}\n"
            f"  verdict: {r['verdict'] or 'none'}"
            + (f"\n  jobs in {r['link']['city']}:\n  {r['link']['url']}" if r["link"] else "") for r in rows))
        return
    s = advice.summary(cfg, store, build_digest(cfg, store, include_seen=True, score_top=0).entries)
    print(json.dumps(s, indent=2) if args.format == "json" else advice.summary_text(s))


def cmd_hidden(args, cfg, store):
    """What the filters hide from Today, by filter; with a filter's name, its jobs and why: read-only. --without
    NAME: what taking that company off "Leave out companies" would bring back, and the scoring it would ask for."""
    if args.without:
        if args.kind or args.since or args.source:
            raise ValueError("--without looks at companies left out: it goes with --format only")
        p = leftback.preview(cfg, store, args.without)
        print(json.dumps(p, indent=2, ensure_ascii=False) if args.format == "json" else leftback.text(p))
        return
    since = None
    if args.since:
        if not (ago := duration(args.since)):
            raise SystemExit(f"jobwatch: --since looks like 6h, 90m or 1d, got {args.since!r}")
        since = datetime.now(UTC) - ago
    h = hidden(cfg, store, args.kind or "", args.limit, since, args.source or "")
    if args.format == "json":
        print(json.dumps(h, indent=2, ensure_ascii=False))
        return
    print(f"{h['total']} job(s) hidden" + (f" in the last {args.since}" if since else "") + ": "
          + (", ".join(f"{k} {n}" for k, n in h["by"].items()) or "none"))
    for j in h["jobs"]:
        print(f"  {j['company']}: {j['title']}  ({j['kind'] + ': ' if since else ''}{j['why']})  `{j['key']}`")
    if h["more"]:
        print(f"  ...and {h['more']} more (--limit)")


def cmd_yield(args, cfg, store):
    """`jobwatch yield`: per board, jobs read, passed, fit 80+ and applied, plus file size and filtered-out ages."""
    report = boardyield.build(cfg, store, job_fits(cfg, store), args.days)
    if args.format == "json":
        print(json.dumps({**report.__dict__, "boards": [{**b.__dict__, "name": b.name} for b in report.boards]},
                         indent=2, default=str))
        return
    print(boardyield.text(report, args.least))


def cmd_ratings(args, cfg, store):
    """`jobwatch ratings`: company names ending in a job site's star rating, listed; taken off with --apply."""
    found = ratings.plan(cfg, store, tuple(args.also), tuple(args.keep))
    copy = ratings.apply(cfg, store, found) if args.apply else None
    print(ratings.text(found, args.apply, copy))


def cmd_trim_pages(args, cfg, store):
    """`jobwatch trim-pages`: saved posting texts that run on into a job site's sidebar and footer, listed; cut with
    --apply (pagetrim.py)."""
    found = pagetrim.plan(store)
    copy = pagetrim.apply(store, found) if args.apply else None
    if args.format == "json":
        print(json.dumps(pagetrim.to_dict(found, args.apply, copy), indent=2, ensure_ascii=False))
        return
    print(pagetrim.text(found, args.apply, copy))


def cmd_staffing_why(args, cfg, store):
    """`jobwatch staffing-why`: the companies with jobs guessed to be a staffing firm's, and the wording each guess
    rests on (staffingwhy.py). Read-only."""
    found = staffingwhy.scan(cfg, store, args.company or "", include_closed=not args.open)
    if args.format == "json":
        print(json.dumps([c.to_dict() for c in found], indent=2, ensure_ascii=False))
        return
    print(staffingwhy.text(found, args.limit))


def cmd_pay_check(args, cfg, store):
    """Stored jobs whose posted pay is under the plausibility floor (a typo like "$195" for $195,000: the page said
    "$0K–$415K"): read-only. The next fetch of the job's board replaces what is kept."""
    found = []
    for job, rec in store.jobs(include_closed=True):
        if job.salary_min is None or job.is_rate:
            continue
        if sane_pay(job.salary_min, job.salary_max) != (job.salary_min, job.salary_max or job.salary_min):
            found.append({"key": job.key, "company": job.display_company, "title": job.title,
                          "min": job.salary_min, "max": job.salary_max, "status": rec["status"],
                          "closed": bool(rec.get("closed"))})
    if args.format == "json":
        print(json.dumps({"count": len(found), "jobs": found}, indent=2, ensure_ascii=False))
        return
    print(f"{len(found)} job(s) show a posted pay under $20K a year"
          + (": the next fetch of their boards corrects them" if found else ""))
    for j in found:
        print(f"  {j['company']}: {j['title']}  (${j['min']:,}–${j['max'] or j['min']:,}; {j['status']}"
              f"{', closed' if j['closed'] else ''})  `{j['key']}`")


def cmd_logos(args, cfg, store):
    """Look up company logos for the page (logos.py): the companies named, or every one with an open job."""
    jobs = [j for j, _ in store.jobs(include_closed=True)]
    names = args.name or list(dict.fromkeys(j.display_company for j, _ in store.jobs()))
    if args.image:
        if len(args.name) != 1:
            raise SystemExit("--image is one company's logo: name that company")
        try:
            store.save_logo(logos.key(names[0]), *logos.read_image(args.image))
        except (ValueError, OSError, sources.SourceError) as e:
            raise SystemExit(str(e)) from None
        print(f"  {names[0]}: logo kept from {args.image}")
        return
    if args.again or args.why:  # --why looks again: an answer kept from before has no reasons to show
        for n in names:
            store.db.execute("DELETE FROM logos WHERE company=?", (logos.key(n),))
        store.db.commit()
    found = set(logos.look_up(store, names, jobs, **({"say": lambda line: print(f"    {line}")} if args.why else {})))
    for n in dict.fromkeys(names):
        kept = store.logo(logos.key(n))
        line = f"{kept[0]} ({kept[1]}, {len(kept[2]):,} bytes)" if kept and kept[2] else "none found"
        print(f"  {n}: {line}" + ("  (new)" if logos.key(n) in found else ""))


LCA_DONE = ("skipped", "rejected", "withdrawn", "closed")  # `lca jobs` leaves these out


def cmd_lca(args, cfg, store):
    """The H-1B LCA cache (lca.py): `lca update` refreshes it; `lca COMPANY [TITLE]` looks filings up (an
    employer's most filed titles, or the estimate for a title with the filings behind it); `lca jobs` lists the
    tracked jobs that have an estimate; `lca` says what's kept."""
    path = lca.cache_path(cfg)
    what = args.what
    say = lambda line: print(line, flush=True)  # noqa: E731  (a progress line shows at once, even piped)
    if args.links and what != ["update"]:
        raise ValueError("--links goes with update: `jobwatch lca update --links`")
    if what[:1] == ["update"]:
        if args.links:  # one read of the DOL's page, no download: the address of each file the cache was built from
            lca.link_files(path, say=say)
        else:
            lca.update(path, say=say)
        return
    index = lca.Index.open(path)
    if index is None:
        raise ValueError(f"no LCA data yet: run `jobwatch lca update` (about 500 MB to download; it makes {path})")
    try:
        if not what:
            info = index.info()
            print(f"{info['rows']:,} certified full-time filings in {path}, updated {(info['updated'] or '?')[:10]}; "
                  + ", ".join(f"FY{fy}: {n:,}" for fy, n in info["years"].items()))
            if info["unlinked"]:
                print(f"{info['unlinked']:,} filings have no file address kept, so no DOL file is linked for them: "
                      "run `jobwatch lca update --links`")
            return
        if what == ["jobs"]:  # which tracked jobs have an estimate, the way the page and `show` work it out
            rows = [(job, rec) for job, rec in store.jobs() if rec["status"] not in LCA_DONE]
            found = [(job, est) for job, _ in rows
                     if (est := lca.for_job(index, job, cfg.filters_for(job).home_state))]
            for job, est in sorted(found, key=lambda f: -f[1].median):
                print(f"  ${est.median / 1000:.0f}K  {job.display_company}: {job.title} ({est.count} filings, "
                      f"{est.where})  `{job.key}`")
            print(f"{len(found)} of {len(rows)} open jobs have H-1B filings for their title"
                  + ("" if found else " (with filters.home_state set, only filings in that state count)"))
            return
        keys = [lca.employer_key(what[0])]
        if len(what) == 1:
            titles = index.titles(keys)
            if not titles:
                raise ValueError(f"no filings found for {what[0]!r} (filed under another name?)")
            for t in titles:
                print(f"  {t['count']:>4}  median ${t['median']:,}  {t['title']}")
            return
        title = " ".join(what[1:])
        est = index.estimate(keys, title)
        if not est:
            raise ValueError(f"fewer than {lca.MIN_FILINGS} filings by {what[0]!r} for titles like {title!r}")
        print("\n".join(report.lca_lines(est)))
        for r in est.rows[:15]:
            print(f"  {r['title']}, {r['city'].title()} {r['state']}: ${r['wage']:,}"
                  + (f" (level {r['level']})" if r["level"] else "") + (f" {r['year']}" if r["year"] else ""))
    finally:
        index.close()


def cmd_company(args, cfg, store):
    """Everything tracked at one company, whatever status its jobs are in: read-only."""
    name = " ".join(args.name)
    if args.staffing is not None:  # the one thing it writes: the watchlist's staffing_firms
        got = company.mark_staffing(cfg, name, args.staffing)
        print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json" else got["line"])
        return
    if (args.keys or args.count) and args.format == "json":
        raise ValueError(f"{'--keys' if args.keys else '--count'} prints its answer alone: leave --format json out")
    v = company.view(cfg, store, name, every=True if args.all else None, statuses=tuple(args.status or ()),
                     where=tuple(args.where or ()), title=tuple(args.title or ()))
    if args.keys or args.count:  # for scripts: one key a line (or how many jobs), nothing else; no company is an error
        if not v:
            raise ValueError(f"no tracked job is at a company matching {name!r}")
        if args.count:
            print(len(v["jobs"]) + v["more_open"])
        else:
            print("".join(f"{j['key']}\n" for j in v["jobs"]), end="")
    elif args.format == "json":
        print(json.dumps(v, indent=2, ensure_ascii=False))
    else:
        print(company.text(v, name))


def cmd_search(args, cfg, store):
    """Tracked jobs of any status with the text in their note, next step, source, title or company: read-only."""
    text = " ".join(args.text)
    found = company.mentions(store, text, quiet_applications(cfg, store))
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.format == "json" else
          company.mentions_text(found, text))


def cmd_grep(args, cfg, store):
    """A company's tracked jobs whose posting text holds any of the terms as whole words: read-only."""
    v = company.posting_hits(store, " ".join(args.name), args.term, include_closed=args.closed,
                             only_open=args.open, live=company.live_text if args.live else None,
                             quiet_found=quiet_applications(cfg, store))
    print(json.dumps(v, indent=2, ensure_ascii=False) if args.format == "json" else
          company.posting_hits_text(v, " ".join(args.name)))


def cmd_why(args, cfg, store):
    """Why a posting isn't tracked: what the filters say of it, and whether a check's read of its board holds it."""
    v = whynot.explain(cfg, store, args.link)
    print(json.dumps(v, indent=2, ensure_ascii=False) if args.format == "json" else whynot.text(v))


def _stop_on_sigterm():
    """A `kill` ends a long read the way Ctrl-C does: what was found by then is printed."""
    def interrupt(signum, frame):
        raise KeyboardInterrupt
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, interrupt)


def cmd_search_words(args):
    """A board's search words: shown, set or cleared (the watchlist is rewritten, the old one kept as .bak), tried
    without saving (--dry-run), and which watched boards' reads are cut (--cut). See searchwords.py."""
    from .challenge import board_named

    cfg = config.load(args.config)

    def tracked():  # which roles are tracked already, for a dry run: never creates or writes the database
        return Store(cfg.state, read_only=True) if Path(cfg.state).expanduser().is_file() else None

    def progress(line):  # on stderr, at once, even piped: a dry run takes minutes
        print(line, file=sys.stderr, flush=True)

    if args.max_seconds <= 0:
        raise ValueError("--max-seconds is the seconds one board may take: more than 0")
    if args.gap < 0:
        raise ValueError("--gap is the seconds between requests: 0 or more")
    if args.cut:
        words = [w for w in (args.board, *args.words) if w]  # with --cut every word given is a word: no board
        if words and not args.dry_run:
            raise ValueError("--cut tries words only with --dry-run (it saves nothing): add it")
        if not args.dry_run:
            got = searchwords.survey(cfg, limit=args.max_seconds, progress=progress)
            print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json"
                  else searchwords.survey_text(got))
            return
        if not words:
            raise ValueError("name the words to try: jobwatch search-words --cut WORD... --dry-run")
        store = tracked()
        _stop_on_sigterm()
        try:
            # as text, each board's lines are printed as soon as it is done: a run that is stopped has said them
            got = searchwords.try_cut(
                cfg, store, words, read=args.read, limit=args.max_seconds, gap=args.gap, progress=progress,
                show=None if args.format == "json" else lambda text: print(text, flush=True))
        finally:
            if store:
                store.close()
        if args.format == "json":
            print(json.dumps(got, indent=2, ensure_ascii=False))
        return
    if not args.board:
        if args.clear or args.dry_run:
            raise ValueError("name a board and the words: jobwatch search-words BOARD WORD... --dry-run")
        rows = [b for b in cfg.boards if b.search_words]
        print("\n".join(f"{b.entry}  {b.label}: {', '.join(b.search_words)}" for b in rows) if rows else
              "No board has search words. `jobwatch search-words --cut` says which boards' reads are cut.")
        return
    b = board_named(cfg, args.board)
    if args.dry_run:
        words = args.words or list(b.search_words)
        if not words:
            raise ValueError("name a board and the words to try: jobwatch search-words BOARD WORD... --dry-run")
        store = tracked()
        _stop_on_sigterm()
        try:
            got = searchwords.try_words(cfg, store, b, words, read=args.read, limit=args.max_seconds,
                                        gap=args.gap, progress=progress)
        finally:
            if store:
                store.close()
        print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json"
              else searchwords.try_text(got, args.show))
        return
    if args.words or args.clear:
        new = config.set_search_words(cfg.path, b.entry, [] if args.clear else args.words)
        words = board_named(new, b.entry).search_words
        saved = f"({new.path}; the old file is kept as {new.path.name}.bak)"
        print(f"{b.label} now also searches for {', '.join(map(repr, words))} {saved}: the next check reads them."
              if words else f"{b.label} has no search words now {saved}.")
        return
    print(f"{b.entry}  {b.label}: " + (", ".join(b.search_words) if b.search_words else "no search words. Try some: "
                                       + searchwords.command(b.entry)))


def cmd_answers(args, cfg, store):
    """Form answers saved in earlier applications' packages, for questions with the words given: read-only."""
    query = " ".join(args.query)
    found = answers.find(store, query)
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.format == "json" else answers.text(found, query))


def cmd_draft_reply(args, cfg, store):
    """A reply to a recruiter's message thread (a saved text file, or - for stdin), by the local model: nothing is
    sent, and the thread isn't kept."""
    thread = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text()
    got = reply.draft(cfg, store, thread, args.sender, args.company)
    if args.format == "json":
        print(json.dumps(got, indent=2, ensure_ascii=False))
        return
    lines = [f"Warning: {w}" for w in got["warnings"]] + [f"Check: {n}" for n in got["notes"]]
    print("\n\n".join([got["reply"] or "(no draft)", *(["\n".join(lines)] if lines else [])]))


def cmd_profile(args):
    """The roles in a LinkedIn experience page's text that you saved: parsed, never fetched."""
    text = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text()
    if not (found := profile.roles(text)):
        raise ValueError("no roles found (is this the text of the /details/experience/ page?)")
    print(profile.render(found, args.format))


def cmd_certs(args):
    """The profile's certifications as a form gets them, each with its certificate file or none, and what doesn't read
    (certs.py). Exit status 1 when something doesn't."""
    from . import certs
    from .degrees import profile_file
    path = Path(args.profile).expanduser() if args.profile else profile_file(config.load(args.config).path)
    if not path or not path.is_file():
        raise ConfigError("no profile.yaml found (next to the watchlist or in resume-kit's content folder): "
                          "pass --profile FILE")
    print(certs.render(path))
    if certs.problems(certs.read(path), path):
        raise SystemExit(1)


def cmd_alerts(args, cfg, store):
    if args.uninstall:
        print("Stopped the daily alerts read." if alerts_job.uninstall() else "The daily alerts read wasn't installed.")
        return
    if args.install:  # only sets the job up: the first read is the daily one
        if not cfg.imap:
            raise ConfigError("--install reads the mailbox set in alerts.imap in the watchlist, and there's none: "
                              f"see {GUIDE}/applying.md#job-alert-emails")
        senders = tuple(args.sender or alerts_job.SENDER.split())
        days = args.days or alerts_job.DAYS
        print(f"Reading job-alert emails from {', '.join(senders)} (last {days} days) "
              f"{alerts_job.install(cfg.path, senders, days)} ({alerts_job.LABEL}); log: {alerts_job.log_path()}")
        return
    if args.backfill:
        r = alerts.backfill(cfg, store, dry_run=args.dry_run, limit=args.limit,
                            **({"every": timedelta(0)} if args.again else {}))
        print(alerts.backfill_summary(r))
        return
    if not (args.emails or args.imap):
        raise ValueError("give the alert emails: .eml or .mbox files, a folder of them, or - to read stdin; or "
                         "--imap to read them from the mailbox set in alerts.imap")
    msgs = alerts.read(args.emails, sys.stdin) if args.emails else []
    if args.imap:
        if not cfg.imap:
            raise ConfigError("--imap reads the mailbox set in alerts.imap in the watchlist, and there's none: "
                              f"see {GUIDE}/applying.md#job-alert-emails")
        # a dry run records nothing, mail flags included; --days / --sender widen or narrow this one read only
        imap = replace(cfg.imap, **({"mark_read": False} if args.dry_run else {}),
                       **({"days": args.days} if args.days else {}),
                       **({"senders": tuple(args.sender)} if args.sender else {}))
        msgs += alerts.imap_messages(imap)
    r = alerts.intake(cfg, store, msgs, follow=not args.no_follow, dry_run=args.dry_run)
    if args.format == "json":
        print(json.dumps(alerts.to_dict(r), indent=2, ensure_ascii=False))
    else:
        print(alerts.summary(r, every=args.all))


def cmd_import_list(args):
    if args.script:  # needs no watchlist: it's for the browser
        print(joblist.script(), end="")
        return
    cfg = config.load(args.config)
    if args.since and not args.unplaced:
        raise ValueError("--since is for --unplaced")
    if args.history:
        runs = joblist.history(cfg, args.source)
        print(json.dumps(runs, indent=2, ensure_ascii=False) if args.format == "json" else joblist.history_text(runs))
        return
    if args.unplaced:  # what the imports tracked from the list's text alone, newest first
        if not Path(cfg.state).expanduser().is_file():
            raise ValueError(f"no jobs tracked yet: {cfg.state} doesn't exist")
        store = Store(cfg.state)
        try:
            rows = joblist.unplaced(cfg, store, args.source, args.since)
        finally:
            store.close()
        print(json.dumps(rows, indent=2, ensure_ascii=False) if args.format == "json" else
              joblist.unplaced_text(rows, args.source, args.since))
        return
    if not args.file:
        raise ValueError("give the list's records: a JSON file from the extractor (`jobwatch import-list --script` "
                         "prints it), or - to read stdin")
    raw = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text(encoding="utf-8")
    recs = joblist.records(mygreenhouse.records_from_text(raw) if args.applications_text else raw)
    store = Store(cfg.state)
    try:
        r = joblist.take(cfg, store, recs, dry_run=args.dry_run, follow=not args.no_follow,
                         add_applications=args.add_applications)
    finally:
        store.close()
    print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False) if args.format == "json" else joblist.summary(r))


def cmd_inbox(args, cfg, store):
    if not args.emails:
        raise ValueError("give the emails about your applications: .eml or .mbox files, a folder of them, or - to "
                         "read stdin")
    asking = args.apply and not args.yes
    if asking and "-" in args.emails:
        raise ValueError("stdin has the emails, so there's nowhere to ask: save them to files, or give --yes")
    r = inbox.propose(store, alerts.read(args.emails, sys.stdin), cfg)
    if args.format == "json":
        print(json.dumps(inbox.to_dict(r), indent=2, ensure_ascii=False))
    else:
        print(inbox.summary(r))
    if not (args.apply or args.yes):
        if r.proposals and args.format == "text":
            print("\nNothing is recorded. --apply asks about each one; --yes records those the model and the "
                  "patterns agree on.")
        return
    for p in r.proposals:
        if args.yes and not inbox.unattended(p):
            print(f"  {p.key}: not recorded without asking ({p.check}); --apply asks")
        elif args.yes or input(f"\nRecord this for {p.key}? [y/N] ").strip().lower() in ("y", "yes"):
            print(f"  {inbox.apply(store, p)}")


def cmd_suggest(args, cfg, store):
    for which in args.add or []:
        try:
            cfg, s = suggest.accept(cfg, store, which)
        except suggest.AlreadyWatched as e:
            print(f"{e} Nothing added.")
            continue
        except suggest.BoardNotFound as e:
            raise ValueError(f"{e} Run `jobwatch find` with that link, then add what it finds.") from None
        except KeyError as e:
            raise KeyError(f"{e.args[0]}: see `jobwatch suggest`") from None
        print(f"Watching {s.name}: {s.entry} is on {cfg.path} now (the old file is kept as {cfg.path.name}.bak). "
              "`jobwatch fetch` checks it with the rest.")
    for which in args.dismiss or []:
        print(f"{suggest.dismiss(store, which).name} won't be suggested again.")
    if args.add or args.dismiss:
        return
    if args.preview_auto:
        p = suggest.auto_preview(cfg, store, args.min_jobs)
        print(json.dumps(p, indent=2, ensure_ascii=False) if args.format == "json" else suggest.preview_text(p))
        return
    if args.rescan:
        n = suggest.rescan(cfg, store)
        if args.format != "json":
            print(f"Rescanned the HN posts already kept: {n} compan{'y' if n == 1 else 'ies'} noted.\n")
    found = suggest.suggestions(cfg, store, limit=args.limit, look=not args.no_lookup)
    if args.format == "json":
        print(json.dumps([s.to_dict() for s in found], indent=2, ensure_ascii=False))
    else:
        print(suggest.text(found))


def cmd_offices(args, cfg, store):
    if args.jobs:
        there = offices.jobs_there(cfg, store, args.jobs)
        if args.format == "json":
            print(json.dumps([{"key": j.key, "title": j.title, "locations": here, "status": rec["status"],
                               "first_seen": rec["first_seen"], "closed": rec["closed"]} for j, rec, here in there],
                             indent=2, ensure_ascii=False))
            return
        near = ", ".join(offices.wanted_places(cfg)) or "your places"
        print(f"{args.jobs}: {plural(len(there), 'job')} posted in {near}" + (":" if there else "."))
        for j, rec, here in there:
            gone = f", closed {local_day(rec['closed'])}" if rec["closed"] else ", open"
            seen = local_day(rec["first_seen"]) + gone
            print(f"  {j.title}  ({'; '.join(here)})\n    {seen} · {rec['status']} · `{j.key}`")
        return
    if args.drop:
        cfg = offices.drop(cfg, args.drop)
        print(f"No longer counted as having an office near you: {', '.join(args.drop)} ({cfg.path}; the old file is "
              f"kept as {cfg.path.name}.bak).")
        return
    if args.remote_offers:
        offers = offices.remote_offers(cfg, store)
        print(f"Shown only because the posting offers remote by arrangement: {plural(len(offers), 'open job')} "
              f"outside your places" + (":" if offers else "."))
        for j, rec, offer in offers:
            print(f"  {j.display_company}: {j.title}  ({'; '.join(j.locations[:2])})\n    \"{offer}\" · {rec['status']}"
                  f" · `{j.key}`")
        return
    if args.known:
        cfg = offices.add(cfg, args.known, known=True)
        print(f"Known to have a tech office near you: {', '.join(args.known)}. Counted, and not doubted for having no "
              f"tech job seen there ({cfg.path}; the old file is kept as {cfg.path.name}.bak).")
        if not args.no_find:
            officeboards.report(cfg, store, args.known)
        return
    if args.find_boards is not None:
        officeboards.report(cfg, store, args.find_boards or None, add=not args.dry_run, again=args.again,
                            link=args.link or "")
        return
    if args.fetch:
        officeboards.fetch_new(cfg, store)
        return
    if args.boards:
        officeboards.show(cfg, args.format)
        return
    rows = offices.found(cfg, store)
    names = [r["name"] for r in rows] if args.add_all else (args.add or [])
    if names:
        cfg = offices.add(cfg, names)
        print(f"Counted as having an office near you: {', '.join(names)}. Their jobs anywhere now pass your place "
              f"filter, with a warning to ask the recruiter about that office ({cfg.path}; the old file is kept as "
              f"{cfg.path.name}.bak).")
        if not args.no_find:
            officeboards.report(cfg, store, names)
        return
    doubtful = offices.unproven(cfg, store)
    if args.format == "json":
        print(json.dumps({"counted": cfg.filters.nearby_offices, "no_tech_job_seen": doubtful, "found": rows},
                         indent=2, ensure_ascii=False))
    else:
        print(offices.text(cfg, rows, doubtful), end="")


def cmd_applications_reached(args, cfg, store):
    """`applications --status S... --reached interview`: one line each for the applications at these statuses, newest
    first, with the furthest stage reached and the evidence (see reached.py); --stage keeps one stage."""
    wanted = args.status or ([s for s in STAGES if s in ENDED] if args.reached or args.stage else list(STAGES))
    rows = [r for r in store.applications() if r[1]["status"] in wanted]
    found = reached.find(store, rows)
    shown = []
    for job, rec in rows:
        entry = found.get(job.key) or {"company": job.display_company, "title": job.title, "status": rec["status"],
                                       "ended": local_day(rec.get("status_at")), "stage": reached.NONE, "rounds": 0,
                                       "evidence": ["no interview recorded"], "key": job.key}
        if (args.reached and entry["stage"] == reached.NONE) or (args.stage and entry["stage"] != args.stage):
            continue
        shown.append(entry)
    if args.coverage:  # which of the three numbers the Applications table shows they have, as counts
        keys = {e["key"] for e in shown}
        picked = [r for r in rows if r[0].key in keys]
        print("\n".join(appscores.coverage(cfg, store, picked, tuple(args.skip or ()))))
        return
    if args.by_stage:  # how many are at each furthest stage, the page's second row of pills
        for s in reached.stages():
            if n := sum(e["stage"] == s["id"] for e in shown):
                print(f"{s['label']:<24}{n}")
        return
    if args.count:
        print(len(shown))
        return
    if not shown:
        print("No applications" + (" that reached an interview" if args.reached else "")
              + (f" at stage {args.stage}" if args.stage else "") + " at " + "/".join(wanted) + ".")
        return
    for e in sorted(shown, key=lambda e: e["ended"], reverse=True):
        text = reached.line(e)
        print(text if args.width <= 0 or len(text) <= args.width else text[:max(args.width - 1, 0)] + "…")


def cmd_applications(args, cfg, store):
    if args.cold:
        rows = store.applications()
        _write(report.cold_markdown(rows, quiet_applications(cfg, store, rows)), args.out)
        return
    if args.status or args.reached or args.stage or args.count or args.by_stage or args.coverage:
        if args.due or args.out:
            raise ValueError("--status, --reached, --stage, --count, --by-stage and --coverage list applications one "
                             "to a line or count them: not with --due or -o")
        return cmd_applications_reached(args, cfg, store)
    rows = store.applications()
    found = quiet_applications(cfg, store, rows)
    rows, more = quiet.order(rows, found), ""  # snoozed ones sit below the live ones, and aren't quiet (quiet.find)
    if args.due:
        parked = [r for r in rows if report.due(r[1]) and not report.follow_up_due(r[1], found.get(r[0].key))]
        rows = [r for r in rows if report.follow_up_due(r[1], found.get(r[0].key))]
        more = (f"{len(parked)} more past their follow-up day, cold or quiet for {cfg.quiet.long}+ days: "
                "`jobwatch quiet`.") if parked else ""
        if not rows:  # applications there may be; none of them is due
            _write(" ".join(("Nothing to follow up on now.", more)).strip() + "\n", args.out)
            return
    scores = {j.key: resumescore.compact(store.package(j.key).resume_score()) for j, _ in rows}
    _write(report.applications_markdown(rows, homes={j.key: store.candidate_home(j) for j, _ in rows},
                                        quiet=found, more=more, resume_scores=scores,
                                        places=appstatus.for_store(store, rows, found)), args.out)


def cmd_quiet(args, cfg, store):
    rows = store.applications()
    _write(report.quiet_markdown(rows, quiet_applications(cfg, store, rows)), args.out)


def cmd_portals(args, cfg, store):
    """The weekly portal check: open applications by the applicant portal that holds them. Reads only the store."""
    view = portals.build(store, quiet_applications(cfg, store), company=args.company or "", everything=args.all)
    if args.format == "json":
        print(json.dumps(view, indent=2, ensure_ascii=False))
    else:
        _write(portals.markdown(view), None)


def cmd_knockouts(args, cfg, store):
    """The queued and Today's jobs whose posting states a must-have your own files say you'd answer No to (see
    knockout.py), each with the posting's words; --keep KEY applies anyway (it stays in the picks for good), --flag
    KEY takes that back. --counts says only how many, by kind."""
    if args.judge:  # the disputed people-management asks (managejudge.py), read by a model and kept
        d = build_digest(cfg, store, include_seen=True, score_top=0)
        asked, answered = managejudge.judge(cfg, store.path, [*queue(cfg, store), *d.entries, *d.flagged])
        print(f"People-management lines in dispute: {asked}, answered by a model: {answered}")
        return
    if args.keep or args.flag:
        for key in args.keep or args.flag:
            job, _ = store.find(key)
            changed = store.keep_knockout(job.key, keep=bool(args.keep))
            print(f"{job.display_company}: {job.title}: " + (
                ("kept in the picks" if changed else "already kept") if args.keep else
                ("flagged again" if changed else "wasn't kept")))
        return
    truth = knockout.for_config(cfg)
    if args.location:
        truth = replace(truth, location=True)
    skip = tuple(args.skip)
    groups = {"queued": queue(cfg, store)}
    d = build_digest(cfg, store, include_seen=True, score_top=0)
    groups["today"] = [*d.entries, *d.flagged]
    if args.applied:  # to read what it would have said of the postings already applied to
        groups["applied"] = entries_for(cfg, store, store.applications())
    for entries in groups.values():
        entries[:] = [e for e in entries if not any(e.job.key == s or e.job.key.endswith(s) for s in skip)]
        knockout.mark(cfg, store, entries, truth)
    view = {name: {"jobs": len(entries), "flagged": [e for e in entries if e.knockouts]}
            for name, entries in groups.items()}
    if args.format == "json":
        print(json.dumps({name: {"jobs": v["jobs"], "flagged": [
            {"key": e.job.key, "company": e.job.display_company, "title": e.job.title, **knockout.as_dict(e)}
            for e in v["flagged"]]} for name, v in view.items()}, indent=2, ensure_ascii=False))
        return
    for name, label in (("queued", "Queued"), ("today", "Today"), ("applied", "Applied")):
        if name not in view:
            continue
        flagged = view[name]["flagged"]
        kept = sum(e.knockout_kept for e in flagged)
        kinds = Counter(h.kind for e in flagged for h in e.knockouts)
        print(f"{label}: {len(flagged)} of {view[name]['jobs']} flagged" + (f", {kept} kept anyway" if kept else "")
              + (" (" + ", ".join(f"{knockout.LABELS[k].lower()} {n}" for k, n in kinds.most_common()) + ")"
                 if kinds else ""))
        if args.counts:
            continue
        for e in flagged:
            print(f"  {e.job.display_company}: {e.job.title}  [{e.job.key}]" + ("  (kept anyway)" if e.knockout_kept
                                                                                else ""))
            for h in e.knockouts:
                print(f"    {knockout.LABELS[h.kind]}: {h.line}")
        print()


def cmd_musthaves(args, cfg, store):
    """Counts of stored fit scores with no must-have, and of readings that cleared a people-management ask (see
    musthaves.py); --key shows one job's. Reads only."""
    if args.key:
        job, _ = store.find(args.key)
        fit = json.loads(row["result"]) if (row := next((r for r in store.newest_scores() if r["key"] == job.key),
                                                         None)) else None
        if fit is None:
            sys.exit(f"jobwatch musthaves: {job.key} has no fit score")
        print(json.dumps(musthaves.detail(fit, job.description), indent=2, ensure_ascii=False))
        return
    for line in musthaves.lines(musthaves.for_store(store, tuple(args.status) if args.status else None)):
        print(line)


def cmd_rejections(args, cfg, store):
    """Every application by how it ended, to see what the ones rejected unseen have in common. Reads only."""
    try:
        facts = rejections.load_facts(args.facts)
    except (OSError, ValueError, yaml.YAMLError) as e:
        sys.exit(f"jobwatch rejections: {e}")
    view = rejections.build(cfg, store, facts, years=args.years, skip=tuple(args.skip),
                            versions=None if args.no_versions else rejections.versions_of(cfg),
                            check_ats=not args.no_ats, scorer=args.scorer or "")
    if args.unscored:
        print("\n".join(rejections.unscored(view["applications"])))
        return
    if args.csv:
        args.csv.expanduser().write_text(rejections.to_csv(view["applications"]), encoding="utf-8")
        print(f"Wrote {args.csv}", file=sys.stderr)
    if args.html:
        args.html.expanduser().write_text(rejections.html(view), encoding="utf-8")
        print(f"Wrote {args.html}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(view, indent=2, ensure_ascii=False, default=str))
    else:
        _write(rejections.render(view, everything=args.all), args.out)


def cmd_insights(args, cfg, store):
    """The Insights tab as text. Reads only; --check keeps the keyword checks it works out beside the store."""
    try:
        facts = rejections.load_facts(args.facts)
    except (OSError, ValueError, yaml.YAMLError) as e:
        sys.exit(f"jobwatch insights: {e}")
    for given in (args.start, args.end):
        if given:
            date.fromisoformat(given)  # ValueError: said as jobwatch: ...
    rows = insights.rows(cfg, store, skip=tuple(args.skip), facts=facts, check=args.check)
    if args.csv:
        args.csv.expanduser().write_text(rejections.to_csv(insights.in_range(rows, args.start, args.end)),
                                         encoding="utf-8")
        print(f"Wrote {args.csv}", file=sys.stderr)
    view = insights.view(rows, start=args.start, end=args.end, scorer=args.scorer)
    if args.format == "json":
        print(json.dumps(view, indent=2, ensure_ascii=False, default=str))
    else:
        _write(insights.render(view), args.out)


def cmd_backup(args, cfg, store):
    dest = args.dest.expanduser() if args.dest else backup.default_dest()
    also = [path.expanduser().resolve() for path in args.also] or backup.installed_also(dest)
    if args.list:
        print(f"Would go to {dest}:")
        print("\n".join(f"  {name}" for name in backup.contents(cfg, also)))
        for old in backup.archives(dest):
            print(f"  have {old.name} ({old.stat().st_size / 1e6:,.0f} MB)")
        return
    if args.verify:
        newest = backup.archives(dest)
        if not newest:
            raise backup.BackupError(f"no backups in {dest}")
        print("\n".join(backup.verify(newest[0])))
        return
    if str(dest).startswith(str(Path(backup.FALLBACK).expanduser())):
        print("jobwatch: no synced drive found, so this copy stays on this computer: pass --dest", file=sys.stderr)
    made, dropped = backup.backup(cfg, dest, args.keep, also=also)
    print(f"{date.today().isoformat()} wrote {made} ({made.stat().st_size / 1e6:,.0f} MB)"
          + (f"; dropped {len(dropped)} older" if dropped else ""))
    if args.install:
        print(f"Backing up {backup.install(cfg.path, dest, args.keep, also)} to {dest}; log: {backup.log_path()}")


def cmd_notes(args, cfg, store):
    """`notes KEY...`: the note and the notes replaced; --undo brings back the last replaced one; --from-backup reads
    the note out of an archive, and --restore writes it back in front of the one there now (--dry-run: show only);
    --reword changes one passage of it."""
    if args.reword is not None or args.to is not None:
        if args.reword is None or args.to is None:
            raise ValueError("--reword OLD goes with --to NEW")
        if args.undo or args.from_backup or args.restore:
            raise ValueError("--reword changes the note: not with --undo, --from-backup or --restore")
        if len(args.keys) != 1:
            raise ValueError("--reword takes the one job: jobwatch notes KEY --reword OLD --to NEW")
        job, _ = store.find(args.keys[0])
        before, after = store.reword_note(job.key, args.reword, args.to, dry_run=args.dry_run)
        print(f"{job.key}: {args.reword!r}\n  now reads: {args.to!r}")
        if args.dry_run:
            print("Dry run: nothing changed.")
        elif after != before:
            print(f"The note as it was is kept: `jobwatch notes {job.key} --undo` brings it back.")
        return
    if args.undo:
        if args.from_backup or args.restore:
            raise ValueError("--undo brings back a replaced note; --from-backup and --restore read a backup: not both")
        for k in args.keys:
            job, _ = store.find(k)
            restored, was = store.undo_note(job.key)
            print(f"{job.key}: brought back a {len(restored):,}-character note, replacing a {was:,}-character one "
                  f"(`notes {job.key} --undo` again goes back)")
        return
    if args.restore and not args.from_backup:
        raise ValueError("--restore needs --from-backup ARCHIVE (a backup file, or the day it was made)")
    if args.from_backup:
        archive = notes.archive_path(args.from_backup, args.dest.expanduser() if args.dest else None)
        plans = notes.plan(store, archive, args.keys)
        for p in plans:
            print(f"{p.key}: archive {archive.name}: {len(p.archived):,} characters; now {len(p.current):,}; "
                  f"{p.action}" + (f" (would become {len(p.merged):,})" if p.action == "restore" else ""))
            if not args.restore or args.dry_run:
                print(f"  archived: {p.archived or '(none)'}\n  now: {p.current or '(none)'}")
        if args.restore and not args.dry_run:
            for p in notes.restore(store, plans):
                print(f"{p.key}: restored, {len(p.current):,} -> {len(p.merged):,} characters; "
                      f"`jobwatch notes {p.key} --undo` reverses it")
        elif args.restore:
            print("Dry run: nothing changed.")
        return
    for k in args.keys:
        job, rec = store.find(k)
        print(f"{job.key}: {rec.get('note') or '(no note)'}")
        for h in store.note_history(job.key):
            print(f"  replaced {h['replaced_at'][:16]}, {len(h['note']):,} characters: {h['note']}")


def _said_next_step(made: dict):
    """What a round change did to the next step (timeline.change): the new line, or the line it offers."""
    if made.get("next_step"):
        print(f"next step is now: {made['next_step']}")
    elif made.get("next_step_offer"):
        print(f"The next step may be your own words, so it is left. To use the round: "
              f"jobwatch mark KEY --next {made['next_step_offer']!r}")


def cmd_rounds(args, cfg, store):
    """`rounds KEY`: an application's interview rounds, the done ones and the next; --add, --edit, --done and
    --delete change them; --profile keeps a person's LinkedIn link (not a contact); --backfill proposes done rounds
    from the History (a dry run until --apply --only KEY...); --recheck lists the rounds written from it that it no
    longer reads as saying."""
    if args.backfill or args.recheck:
        if args.people_links:
            raise ValueError("--profile goes with the one application: jobwatch rounds KEY --profile \"Name=URL\"")
        if args.keys:
            raise ValueError("--backfill and --recheck take --only KEY..., not keys")
        if args.recheck:
            if args.backfill or args.apply:
                raise ValueError("--recheck only reads: leave --backfill and --apply out")
            found = timeline.unsupported(store, args.only, listed=args.all_written)
            print(timeline.unsupported_text(found, args.all_written))
            if twice := timeline.twice_text(timeline.recorded_twice(store, args.only)):
                print(twice)
            return
        if args.apply and not args.only:
            raise ValueError("--apply writes only for the keys named: --apply --only KEY...")
        found = timeline.proposals(store, args.only)
        if args.apply and not args.dry_run:
            timeline.apply(store, found, args.unsure)
        print(timeline.backfill_text(found, args.apply and not args.dry_run, args.unsure))
        return
    if len(args.keys) != 1:
        raise ValueError("give the one application: jobwatch rounds KEY")
    job, rec = store.find(args.keys[0])
    company, links = job.display_company, [parse_link(given) for given in args.people_links or []]
    saved = store.profile_links() if links else []
    for name, url in links:  # all checked before anything is written
        if url:
            clean_link(name, company, url)
        elif not link_of(saved, name, (company,)):
            raise ValueError(f"no profile link is saved for {name} at {company}")
    fields = {"day": args.date, "time": args.time, "length": args.length, "who": args.who, "mode": args.mode,
              "outcome": args.outcome, "note": args.note}
    fields = {k: v for k, v in fields.items() if v is not None}
    if args.final and args.no_final:
        raise ValueError("--final and --no-final contradict each other")
    if args.final or args.no_final:
        if args.add is None and args.edit is None and not args.done:
            raise ValueError("--final and --no-final go with --add or --edit ID: which round is the last one?")
        fields["final"] = bool(args.final)
    if args.done == "" and args.add is None:
        raise ValueError("--done ID marks a round done; --done alone goes with --add (a round that already happened)")
    if args.kind is not None:
        fields["kind"] = args.kind
    if args.add is not None:
        if args.done == "":
            fields["state"] = "done"
        made = timeline.change(store, job.key, 'add', cfg=cfg, kind=args.add, **fields)
        print(f"added round #{made['id']}" + (" (final)" if fields.get("final") else ""))
        _said_next_step(made)
    elif args.done or args.edit is not None:
        made = timeline.change(store, job.key, "done" if args.done else "edit", int(args.done or args.edit), cfg=cfg,
                               **fields)
        now_final = ", now the final round" if fields.get("final") else ", no longer the final round"
        print(f"round #{args.done or args.edit}: {'done' if args.done else 'changed'}"
              + (now_final if "final" in fields else ""))
        _said_next_step(made)
    elif args.delete is not None:
        timeline.change(store, job.key, "delete", args.delete)
        print(f"deleted round #{args.delete}")
    store.sync_rounds(job.key)
    tl = timeline.for_job(store, *store.find(job.key))
    named = {link_keys(p["name"], company) for r in tl["items"]
             for p in cardfields.who_list(r.get("who"), (company,), None) if p["name"]}
    for name, url in links:
        if not url:
            store.remove_profile_link(name, company)
            print(f"Forgot {name}'s profile link at {company}.")
            continue
        p = store.set_profile_link(name, company, url)
        print(f"{p['name']} at {p['company']}: {p['url']} (a link only, not a contact)")
        if link_keys(name, company) not in named:
            print(f"  note: no round of this application names {p['name']}, so check the spelling against --with")
    if args.invite is not None:
        interviewer.read_invite(cfg, store, job, rec, [dict(r) for r in tl["items"]],
                                sys.stdin.read() if args.invite == "-" else args.invite)
    posted = f", posted as {job.posted_as}" if job.posted_as else ""
    print(timeline.text(f"{company}: {job.title}  ({rec['status']}{posted})", tl))
    # who each person on the rounds is: the model reads the invite text now if it hasn't (cached by the text)
    for line in interviewer.lines(interviewer.view(cfg, store, job, rec, tl["items"], ask_model=True)):
        print(line.replace("KEY", job.key))
    if cfg.prep.sheets:  # which of the sheets you wrote each round ahead opens
        job, rec = store.find(job.key)
        picked = roundsheets.round_sheets(cfg.prep.sheets, job, rec, {"items": [dict(r) for r in tl["items"]]})
        for line in roundsheets.lines(picked):
            print(line)


def cmd_notify_closed(args, cfg, store):
    if args.uninstall:
        print("Stopped the daily popup." if closed_notice.uninstall() else "The daily popup wasn't installed.")
        return
    if args.clear:
        closed_notice.collect(store)
        print(f"Cleared {store.dismiss_closed_notices()} closed-posting notices (your applications are unchanged).")
        return
    if args.recheck:
        print(closed_notice.recheck(cfg, store))
        return
    if args.install:  # only sets the job up: the first popup is the daily one, so nothing is told early
        print(f"Popping up closed postings {closed_notice.install(cfg.path)} ({closed_notice.LABEL}); "
              f"log: {closed_notice.log_path()}")
        return
    if not args.dry_run:
        _live_only(args, cfg, "notify-closed")
    print(closed_notice.run(cfg, store, dry_run=args.dry_run, test=args.test))


def cmd_prune(args, cfg, store):
    """Shrink the state file: old closed jobs nobody acted on go, old open ones lose their posting's text."""
    size = store.path.stat().st_size
    p = prune.plan(store, args.days, keep=prune.candidate_keys(cfg, store))
    print(f"Jobs posted over {args.days} days ago that nobody acted on:")
    print(f"  delete (off their board for over {args.days} days): {len(p.delete):,}  ({p.bytes_delete / 1e6:,.0f} MB)")
    print(f"  drop the posting text (still posted or lately closed, stay known): {len(p.slim):,}  "
          f"({p.bytes_slim / 1e6:,.0f} MB)")
    for why, n in p.kept.items():
        print(f"  left alone, {why}: {n:,}")
    print(f"About {p.bytes / 1e6:,.0f} MB of the {size / 1e6:,.0f} MB can go")
    if not args.apply:
        print("Nothing changed: add --apply to do it (after a copy of the database, then VACUUM).")
        return
    print(f"Copy of the database: {prune.copy_before(store)}")
    prune.apply(store, p)
    print(f"State file {size / 1e6:,.0f} MB -> {store.path.stat().st_size / 1e6:,.0f} MB")


def cmd_remove(args, cfg, store):
    """Take one wrongly tracked job out, with what was kept about it: a dry run, or --apply (see remove.py)."""
    p = remove.plan(store, args.key)
    print(f"{p.label}  `{p.key}`")
    if p.blocked:
        raise SystemExit(f"jobwatch: not removable: {p.blocked}")
    if p.held:
        print(f"It holds {', '.join(p.held)}" + ("." if args.force else ": --force removes it with them."))
    if not args.apply:
        print("Nothing changed: add --apply to remove it (after a copy of the database).")
        return
    if p.held and not args.force:
        raise SystemExit(f"jobwatch: {p.key} holds {', '.join(p.held)}: add --force to remove it with them")
    print(f"Copy of the database: {prune.copy_before(store)}")
    remove.apply(store, p, force=args.force)
    print(f"Removed {p.key}.")


def _tidy_line(found: dict) -> str:
    """What a tidy clears from one ended application, in words: its next step, follow-up day, round and length, and
    the rounds still ahead."""
    bits = []
    if found.get("next_step"):
        step = " ".join(found["next_step"].split())
        bits.append(f"next step ({step[:70] + '...' if len(step) > 70 else step})")
    if found.get("follow_up"):
        bits.append(f"follow-up {found['follow_up']}")
    if found.get("round") or found.get("length"):
        bits.append("the step's round and length")
    if dropped := len(found.get("rounds_dropped", ())):
        bits.append(f"{dropped} unfinished round{'s' * (dropped != 1)} dropped")
    return ", ".join(bits)


def cmd_tidy(args, cfg, store):
    """Clear what belongs to a live application from the rejected and withdrawn ones: see Store.tidy."""
    found = store.tidy(args.dry_run)
    if args.format == "json":
        print(json.dumps({"dry_run": args.dry_run, "jobs": found}, indent=2))
    elif not found:
        print("Nothing to tidy: no rejected or withdrawn application has a next step, follow-up day or "
              "unfinished round left.")
    else:
        n = len(found)
        print(f"{'Would tidy' if args.dry_run else 'Tidied'} {n} ended application{'s' * (n != 1)}:")
        for f in found:
            print(f"  {f['key']}  {f['company']}: {f['title']} ({f['status']})")
            print(f"    clears {_tidy_line(f)}")
        print("Nothing changed: run `jobwatch tidy` to do it. Notes, done rounds and history stay." if args.dry_run
              else "Notes, done rounds and history stay.")
    if not args.dry_run and found:
        reminders.refresh(cfg, store, [f["key"] for f in found])


def cmd_discard(args, cfg, store):
    """`jobwatch discard BOARD`: the board's saved jobs the filters would not keep, listed; dropped with --apply."""
    from . import challenge, discard
    from .watch import ACTIVITY_LINES

    p = discard.unwatched(cfg, store, args.board) or discard.plan(cfg, store, challenge.board_named(cfg, args.board))
    plural = lambda n: f"{n:,} job{'s' * (n != 1)}"  # noqa: E731
    if p.unwatched:
        print(f"{p.entry} (not on your watchlist): {plural(p.saved)} saved")
        print(f"  to drop: {len(p.drop):,}")
        print(f"  left alone (you acted on or noted them): {p.left:,}")
        for key, title in p.held:
            print(f"    {title}  {key}")
    else:
        print(f"{p.label} ({p.entry}): {plural(p.saved)} saved")
        print(f"  your filters would not keep: {len(p.drop):,}")
        print(f"  pass your filters: {p.kept:,}  (Today shows these, and scoring reads them)")
        print(f"  left alone (acted on, noted or scored): {p.left:,}")
    print(f"  scored: {p.scored:,} of the {p.saved:,}")
    if not p.drop:
        print("Nothing to drop.")
        return
    if not args.apply:
        for key, title in p.drop:
            print(f"  {title}  {key}")
        print("Nothing changed: add --apply to drop these (after a copy of the database)." + ("" if p.unwatched else
              " A check saves them again if the board still lists them: read it narrower first (a plain word in your "
              "location filters, or max_pages)."))
        return
    print(f"Copy of the database: {discard.apply(store, p)}")
    print(f"Dropped {plural(len(p.drop))}.")
    what = (f"saved under {p.entry}, a board that isn't on your watchlist" if p.unwatched
            else f"{p.label}'s read saved that your filters would not keep")
    store.log("boards", f"Dropped {plural(len(p.drop))} {what}", by="cli",
              detail=[f"{title}  {key}" for key, title in p.drop[:ACTIVITY_LINES]])


def cmd_snooze(args, cfg, store):
    """Every name is tried: one that is ambiguous or not open is reported, the rest still snooze, and the exit
    status is nonzero at the end."""
    failed, snoozed = 0, []
    for k in args.keys:
        try:
            print(f"{k}: follow up {store.snooze(k, args.days)}")
            snoozed.append(k)
        except (KeyError, ValueError) as e:
            if len(args.keys) == 1:
                raise  # main() words it
            print(f"jobwatch: {e.args[0] if isinstance(e, KeyError) else e}", file=sys.stderr)
            failed += 1
    reminders.refresh(cfg, store, snoozed)
    if failed:
        raise SystemExit(1)


def cmd_reminders(args, cfg, store):
    if not reminders.enabled(cfg):
        raise ValueError("follow-up reminders are off: add `follow_ups: reminders` to the watchlist "
                         "(macOS only)")
    dry = getattr(args, "dry_run", False)
    if not dry:
        _live_only(args, cfg, "reminders sync")
    try:
        done = reminders.sync(cfg, store, dry_run=dry)
    except reminders.RemindersError as e:
        raise ValueError(str(e)) from None
    if dry:
        for step in done.get("plan", []):
            day = f"{datetime.fromtimestamp(step['due']):%Y-%m-%d %H:%M}" if step["due"] else "no day"
            print(f"  would {step['what']}: {day}  {step['title']}")
        print(f"Reminders, dry run (nothing changed): {done['created']} to create, {done['moved']} to update, "
              f"{done['deleted']} to delete, {done['kept']} already right")
    else:
        print(f"Reminders: {done['created']} created, {done['moved']} moved, {done['deleted']} deleted, "
              f"{done['kept']} already right")
    if done.get("skipped"):
        print(reminders.left_alone(done["skipped"]))
    if done.get("via") == "scripting":
        print(reminders.SLOW)


def cmd_calendar(args, cfg, store):
    feed = ics.calendar(store.applications(), remind=cfg.calendar.remind)
    if args.out:
        args.out.write_bytes(feed.encode())  # bytes: the lines end in CRLF whatever the platform
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(feed)


def _stream(pieces) -> dict:
    """Print a reply as it's written (what the model reports goes to stderr); returns the dicts it yielded."""
    got = {}
    for piece in pieces:
        if isinstance(piece, dict):  # what it's waiting for, or what the model reports at the end
            got.update(piece)
            if "answered" in piece:  # llm.order: who it was, and why not the ones before
                print("(" + " ".join([f"{s}." for s in piece["skipped"]] + [f"Answered by {piece['answered']}"]) + ")",
                      file=sys.stderr)
            elif "status" in piece or "output_tokens" in piece:
                print(f"({piece['status']}…)" if "status" in piece else "\n(" + chat.stats_line(piece) + ")",
                      file=sys.stderr)
            continue
        sys.stdout.write(piece)
        sys.stdout.flush()
    sys.stdout.write("\n")
    return got


def cmd_mock(args, cfg, store):
    """A mock interview for one job: a question, your answer, feedback; skip, repeat and quit work at any prompt."""
    session = mock.start(cfg, store, args.job)
    print(f"({session.where['label']}: {session.where['model']})", file=sys.stderr)
    print(f"Mock interview: {len(session.questions)} questions. Type your answer, or skip, repeat, quit.\n")
    answered, skipped, kept = 0, 0, []
    for n, item in enumerate(session.questions, 1):
        answer = "repeat"
        while answer.lower() == "repeat" or not answer:  # a blank line isn't an answer: ask again
            if answer:
                print(f"Question {n} of {len(session.questions)}: {item['question']}")
            try:
                answer = input("> ").strip()
            except EOFError:
                answer = "quit"
        if answer.lower() == "quit":
            break
        if answer.lower() == "skip":
            skipped += 1
            print()
            continue
        answered += 1
        print()
        got = _stream(mock.feedback(session, item["question"], answer))
        if got.get("note"):
            print(f"({got['note']})")
        if got.get("improved"):
            try:
                keep = input("\nSave the tightened answer to the prep sheet? [y/N] ").strip().lower() == "y"
            except EOFError:
                keep = False
            if keep:
                mock.save(store, session.key, item["question"], answer, got["improved"])
                kept.append(item["question"])
        print()
    print(f"Done: {answered} answered, {skipped} skipped, {len(kept)} saved."
          + (f" See them with: jobwatch prep {args.job}" if kept else ""))


def _say(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return "quit"


def cmd_story(args, cfg, store):
    """Find a story: pick one of the prep sheet's gaps (or type your own), answer the model's questions, and save
    the story it proposes once you've checked it. quit ends it at any prompt."""
    gap = " ".join(args.question)
    if not gap:
        found = storyfind.gaps(prep.build(cfg, store, args.job))
        print("What should the story show?" if found else storyfind.NOTHING)
        for n, g in enumerate(found, 1):
            print(f"  {n}. {g['ask']} ({g['why']})")
        pick = _say("Pick a number, or type your own: " if found else "Type what it should show: ")
        if pick.lower() in ("quit", ""):
            return
        gap = found[int(pick) - 1]["ask"] if pick.isdigit() and 1 <= int(pick) <= len(found) else pick
    session = storyfind.start(cfg, store, args.job, gap)
    print(f"({session.where['label']}: {session.where['model']})", file=sys.stderr)
    print(f"Finding a story for: {session.gap}\nAnswer each question; quit ends it. Nothing is saved unless you "
          "say yes.\n")
    def kept(pieces, reply: list[str]):  # the reply's text, kept for the next turn as it's printed
        for p in pieces:
            if isinstance(p, str):
                reply.append(p)
            yield p
    messages: list[dict] = []
    while True:
        reply: list[str] = []
        got = _stream(kept(storyfind.talk(session, messages), reply))
        messages.append({"role": "assistant", "content": "".join(reply)})
        if got.get("note"):
            print(f"({got['note']})")
        if got.get("story"):
            if _say("\nSave this story to your story file? [y/N] ").lower() == "y":
                saved, path = storyfind.save(cfg, got["story"])
                return print(f"Saved {saved.id} to {path}. Drafted answers use it from now on: "
                             f"jobwatch prep {args.job} --draft")
        answer = _say("\n> ")
        while not answer:
            answer = _say("> ")
        if answer.lower() == "quit":
            return print("Nothing saved.")
        messages.append({"role": "user", "content": answer})
        print()


def cmd_stories(args, cfg, store):
    """Check the story file the way drafting reads it (after editing it by hand), and list its stories."""
    if not cfg.stories:
        raise ConfigError("no story file: set `stories:` in the watchlist")
    bank = stories.load(cfg.stories)
    print(f"{cfg.stories}: {len(bank)} stories, all fine")
    for s in bank:
        print(f"  {s.id}: {s.title}")


def cmd_ask(args, cfg, store):
    if args.story:
        if not args.job:
            raise SystemExit("--story needs --job KEY: which job's prep sheet to find a story for")
        return cmd_story(args, cfg, store)
    if args.mock:
        if not args.job:
            raise SystemExit("--mock needs --job KEY: which job to practise for")
        return cmd_mock(args, cfg, store)
    if not args.question:
        raise SystemExit("ask what? e.g. jobwatch ask \"What follow-ups are due?\"")
    info, pieces = chat.start(cfg, store, chat.clean([{"role": "user", "content": " ".join(args.question)}]),
                              args.job)
    print(f"({info['label']}: {info['model']})", file=sys.stderr)
    _stream(pieces)


def _club(cards, judged: bool, cfg=None):
    """The review before a drill is rendered: questions that share an answer are asked together over it, said once.
    With llm.order in cfg, its steps judge instead of the local model."""
    ordered = cfg is not None and bool(cfg.llm.order)
    try:
        judge = None
        if judged:
            judge = drillclub.local_judge(_order_judge(cfg) if ordered else None, cfg)
        out = drillclub.club(cards, judge)
    except drillclub.JudgeUnavailable as e:
        who = "llm.order" if ordered else "the local model"
        print(f"reworded answers not judged, only near-copies are put together ({who}: {e})", file=sys.stderr)
        out = drillclub.club(cards)
    for line in drillclub.report(out):
        print(line, file=sys.stderr)
    return out


def _order_judge(cfg):
    """drillclub's judge asked through llm.order."""
    def ask(system: str, prompt: str) -> str:
        try:
            return llmorder.complete(cfg, llmorder.Prompt(system, [{"role": "user", "content": prompt}], 200))[0]
        except chat.ChatUnavailable as e:
            raise drillclub.JudgeUnavailable(str(e)) from None
    return ask


def cmd_drill(args, cfg, store):
    """A drill video, from a job's prep sheet or (KEY is a file) from a prep sheet written by hand."""
    page = Path(args.key).expanduser()
    if page.suffix.lower() in (".html", ".htm") and page.is_file():
        title, cards = drill.from_page(page.read_text(encoding="utf-8"), page.parent)  # pictures sit next to the sheet
        title = title or page.stem
    else:
        sheet = prep.build(cfg, store, args.key, draft=args.draft)
        title, cards = f"{sheet.title}, {sheet.company}", drill.from_sheet(sheet, stories.load(cfg.stories))
    if not cards:
        raise SystemExit("no questions with answers to drill: add --draft (answers from your stories and resume), "
                         f"or practise some with: jobwatch ask --job {args.key} --mock")
    pause = 0 if args.no_pause else args.pause
    print(f"({len(cards)} questions, {'no pause' if not pause else f'{pause:g} s to answer each'}; "
          "Kokoro speaks on this computer)", file=sys.stderr)
    theme = drill.resolve_theme(args.theme)
    if not args.no_club:
        cards = _club(cards, args.club_judge, cfg)
    out = drill.render(drillclub.segments(cards, title, pause, theme), args.drill)
    print(f"wrote {out}", file=sys.stderr)


def cmd_prep(args, cfg, store):
    if args.drill:
        return cmd_drill(args, cfg, store)
    ranked = args.ranked or args.rehearse
    sheet = prep.build(cfg, store, args.key, draft=args.draft, questions=args.questions, ranked=ranked)
    if args.draft:
        print(f"({sheet.draft_note})", file=sys.stderr)
    if args.questions and sheet.questions_note:
        print(f"({sheet.questions_note})", file=sys.stderr)
    if ranked and sheet.ranked_note:
        print(f"({sheet.ranked_note})", file=sys.stderr)
    if args.cues:
        return cmd_cues(args, cfg, sheet)
    if args.rehearse:  # the ranked questions as a rehearsal page, to practise them out loud
        cards = questions.cards(sheet)
        if not cards:
            raise SystemExit("jobwatch: no ranked questions to rehearse: " + (sheet.ranked_note or "none are saved"))
        page = args.out or Path(tempfile.mkdtemp(prefix="jobwatch-")) / "rehearse.html"
        out = rehearse.write_cards(f"{sheet.company}: {sheet.title}", cards, page, args.ui)
        print(f"wrote {out}", file=sys.stderr)
        if _should_open(args):
            webbrowser.open(out.resolve().as_uri())
        return
    if args.open:  # the browser needs a file to open; --out names it, otherwise it's a temp file
        out = args.out or Path(tempfile.mkdtemp(prefix="jobwatch-")) / "prep.html"
        _write(prep.html(sheet, cfg.theme, cfg.width), out)
        webbrowser.open(out.resolve().as_uri())
    else:
        _write(prep.html(sheet, cfg.theme, cfg.width) if args.format == "html" else prep.markdown(sheet), args.out)


def cmd_cues(args, cfg, sheet):
    """The one-page cue sheet (cues.py): the sheet's questions, a cue word each and your story's short label, on
    this computer with no model. Exits 1 when it can't fit one page at the smallest size."""
    bank, problems = storyfit.load_bank(cfg)
    for p in problems:
        print(f"({p}: left out)", file=sys.stderr)
    if not bank:
        print("(no stories to match: set stories: in the watchlist, and each line shows only its question and cue "
              "word)", file=sys.stderr)
    if not sheet.ranked_questions:
        print("(no ranked questions saved for this job: using " + ("the drafted" if sheet.drafted else "the role's or "
              "generic") + " ones; `jobwatch prep KEY --ranked --cues` writes better ones with the local model)",
              file=sys.stderr)
    try:
        got, page, pdf = cues.write(sheet, bank, args.out, cues.find_browser())
    except ValueError as e:
        raise SystemExit(f"jobwatch: {e}") from None
    print(cues.report(got, page, pdf), file=sys.stderr)
    if got.fits and _should_open(args):
        webbrowser.open((pdf or page).resolve().as_uri())
    if not got.fits:
        raise SystemExit(1)


def cmd_rehearse(args):
    """A rehearsal page from a hand-written prep sheet, opened in the browser when a person runs it at a terminal."""
    if args.list:
        print(rehearse.listing(args.sheet))
        return
    try:  # the person's own helper scripts, only when the watchlist names their folder (prep.scripts)
        scripts = config.load(args.config).prep.scripts
    except (ConfigError, OSError, yaml.YAMLError):
        scripts = None
    out = rehearse.write(args.sheet, args.out, args.ui, natural=not args.browser_voice, scripts=scripts)
    print(f"wrote {out}", file=sys.stderr)
    if why := rehearse.refresh_round_links(args.sheet, scripts):
        print(f"jobwatch: {why}", file=sys.stderr)
    if _should_open(args):
        webbrowser.open(out.resolve().as_uri())


def cmd_transcribe(args):
    """A recording of a practice answer (a voice memo, say) as text, through the local speech-to-text server, with
    how it was delivered: length against the 60 to 90 second target, words a minute and filler words."""
    path = Path(args.audio).expanduser()
    if not path.is_file():
        raise SystemExit(f"jobwatch: no such recording: {path}")
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    try:
        said = speech.transcribe(path.read_bytes(), kind, path.name)
    except speech.SpeechUnavailable as e:
        raise SystemExit(f"jobwatch: {e}") from None
    print(said["text"])
    row = mock.delivery({"question": args.question or "", "answer": said["text"], "seconds": said["duration"]})
    pace = f", {row['wpm']} words a minute" if row["wpm"] is not None else ""
    fillers = ", ".join(f"{w} x{n}" for w, n in row["fillers"].items()) or "no filler words"
    print(f"\n{row['seconds']:g} seconds, {row['words']} words{pace}; {fillers}"
          + (f"\nTo change: {row['flag']}" if row["flag"] else ""), file=sys.stderr)


def cmd_skills(args, cfg, store):
    _write(learn.markdown(learn.gather(cfg, store, args.timeline), include_covered=args.all), args.out)


def cmd_profile_gaps(args, cfg, store):
    """Names the fit scorer lists as gaps that the profile states but the resume doesn't show, and the real gaps."""
    from .degrees import profile_file
    from .resume import resume_text
    path = args.profile or profile_file(cfg.path)
    if not path or not path.is_file():
        raise ConfigError("no profile.yaml found (next to the watchlist or in resume-kit's content folder): "
                          "pass --profile FILE")
    resume = args.resume or cfg.resume
    text = resume_text(resume)
    if not text.strip():
        raise ConfigError(f"can't read the resume at {resume}: set `resume:` or pass --resume FILE "
                          "(a PDF needs jobwatch[score])")
    facts = profilegaps.load_facts(path)
    if args.job:
        job, _ = store.find(args.job)
        fit = (store.score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id))
               if cfg.resume and cfg.resume.is_file() else None)
        rows = profilegaps.job_view(fit, facts, text)
        _write(json.dumps(rows, indent=2, ensure_ascii=False) if args.format == "json"
               else profilegaps.render_job(job.key, rows), args.out)
        return
    scored = [(r["key"], scoreread.as_read(json.loads(r["result"]), cfg.education)) for r in store.newest_scores()]
    found = profilegaps.audit(scored, facts, text, args.min_jobs)
    _write(profilegaps.to_json(found, len(scored)) if args.format == "json"
           else profilegaps.render(found, len(scored), args.top), args.out)


def cmd_queue(args, cfg, store):
    if args.keys:
        args.status = "queued"
        return cmd_mark(args, cfg, store)
    entries = queue(cfg, store, pay_budget=levels.QUEUE)
    _write(report.queue_markdown(entries, applynext.order(cfg, store, entries)), args.out)


def _still_open(args, cfg, store):
    """Look that the job is still open before anything is built for it (stillopen.py); stop when it isn't, or when
    that can't be told, unless --anyway."""
    if not (got := stillopen.stop(cfg, store, args.key, args.anyway)):
        return
    link = f"\nOpen the posting:\n  {got['url']}" if got["url"] else ""
    raise SystemExit(f"{got['say']}\nNothing was built.{link}\nTo build it anyway (you looked, or the check is "
                     "wrong), run the command again with --anyway.")


def cmd_tailor(args, cfg, store):
    _still_open(args, cfg, store)
    r = ats.tailor_and_check(cfg, store, args.key)
    print(f"{'Drafted' if r['new'] else 'Rebuilt'} {r['version']}: {r['pages']} page(s), "
          f"{'ok' if r['ok'] else 'NOT ok'}; kept {r['pdf']} with {r['key']}")
    for line in r["problems"]:
        print(f"  {line}")
    if r.get("added"):
        print(f"  Keywords you confirmed that this posting asks for, added: {', '.join(r['added'])}")
    if kw := r.get("keywords"):  # the keyword pass of what was built: what to do before applying
        print("", kw["error"] if "error" in kw else ats.render(kw), sep="\n")
    print("\nReview the PDF before you apply.")
    if not r["ok"]:
        raise SystemExit(1)


def cmd_resume_credit(args, cfg, store):
    """`resume-credit`: what resume-kit asks when you run its `resume score` yourself and the watchlist's Claude credit
    renews monthly, so the caps and the ledger hold there too (resumechain.py). `plan --backend LIST` prints, as JSON,
    the scorers to try ({backend, credit, passed}: the credit entry that may be spent, "" for none, and why not).
    `spend --entry ENTRY` reads the score's JSON on standard input and puts what Claude's calls used in the ledger."""
    if args.action == "plan":
        if not args.backend:
            raise ValueError("plan takes --backend, the scorers asked for")
        plan = resumechain.plan(cfg, store, args.backend)
        print(json.dumps({"backend": plan.backend, "credit": plan.credit, "passed": list(plan.passed)}))
        return
    if args.entry not in cfg.score_fallback or not credit.is_dated(args.entry):
        raise ValueError(f"spend takes --entry, a credit entry of scoring.fallback; got {args.entry!r}")
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ValueError("spend reads the JSON of `resume score --json` on standard input")
    print(json.dumps({"spent": resumescore.spend(store, args.entry, data)}))


def cmd_resume_score(args, cfg, store):
    """`resume-score KEY`: score the job's built resume against its posting (minutes), or --record one made already
    (the JSON of `resume score --json`, or the text of `resume score --brief`; "-" reads standard input). Several
    keys are scored one after another, each in the foreground; one that fails is said and the rest go on. With
    --missing it is a backfill (see resumescore.run)."""
    keys = args.keys
    if args.missing:
        keys = [k for k in keys if not store.package(k).resume_score()]
        if skipped := len(args.keys) - len(keys):
            print(f"Left out {skipped} job(s) that already have a resume score")
    batch = resumescore.batch_start() if args.missing and not (args.record or args.background or args.version) else ""
    if len(args.keys) > 1 or batch:
        if args.record or args.background or args.version:
            raise ValueError("--record, --background and --version are for one job at a time")
        failed = older = 0
        for i, key in enumerate(keys, 1):
            try:
                made = resumescore.run(cfg, store, key, "", args.backend or "", batch=batch)
            except resumescore.OlderThanFacts as e:
                older += 1
                print(f"[{i}/{len(keys)}] {key}: {e}", flush=True)
                continue
            except (resumescore.ResumeScoreError, KeyError, ValueError) as e:
                failed += 1
                print(f"[{i}/{len(keys)}] {key}: not scored: {e}", flush=True)
                continue
            print(f"[{i}/{len(keys)}] {key}: {made['score']:.0f}/100, must-haves {made['must_haves_met']}/"
                  f"{made['must_haves_total']}, by {made['scored_by'] or 'unknown'}, read {made.get('pdf') or '?'}",
                  flush=True)
        if older:
            print(f"{older} of {len(keys)} {resumescore.SENT_OLDER}")
        if failed:
            raise SystemExit(f"{failed} of {len(keys)} not scored")
        return
    if not keys:
        return
    args.key = keys[0]
    if args.record:
        if args.background or args.backend:
            raise ValueError("--record keeps a score that was made: not with --background or --backend")
        path = args.record
        text = sys.stdin.read() if path == "-" else Path(path).expanduser().read_text(encoding="utf-8")
        when = None if path == "-" else datetime.fromtimestamp(Path(path).expanduser().stat().st_mtime)
        made = resumescore.record(store, args.key, text, args.version or "", args.scored_at or when)
        print(f"Kept: {made['score']:.0f}/100, must-haves {made['must_haves_met']}/{made['must_haves_total']}, "
              f"scored {made['scored_at'][:10]}")
        return
    if args.background:
        name, pid = resumescore.start_background(cfg, store, args.key, args.version or "", args.backend or "")
        print(f"Scoring {name} in the background (process {pid}): it keeps the score and logs it in the Activity tab "
              f"by itself; nothing to wait for")
        return
    made = resumescore.run(cfg, store, args.key, args.version or "", args.backend or "")
    print("\n".join(resumescore.lines(made)))


def cmd_ats(args, cfg, store):
    """Which of the posting's keywords the job's resume lacks, as a parser reads its text, and what to do about each
    (--add, --confirm with --said, --remove, --ignore, --gap, --undo)."""
    if args.ignored:
        rows = atsterms.ignored_list(store)
        if args.format == "json":
            print(json.dumps(rows, indent=2, ensure_ascii=False))
            return
        for r in rows:
            learned = "; no keyword anywhere now" if r["learned"] else ""
            print(f"{r['term']}: ignored at {len(r['jobs'])} job(s){learned}")
        if not rows:
            print("No keyword has been ignored yet.")
        return
    if args.drop_general:
        gone = prepare.drop_general_ats(store, apply=not args.dry_run)
        print(f"{len(gone)} saved keyword check(s) of the general resume " + ("found" if args.dry_run else "removed"))
        return
    if not args.key:
        raise ValueError("name a job: jobwatch ats KEY")
    chosen = [(a, t) for a in ats.ACTIONS if (t := getattr(args, a))]
    if len(chosen) > 1:
        raise ValueError("one of --add, --confirm, --remove, --ignore, --gap or --undo at a time")
    if args.said and not (chosen and chosen[0][0] == "confirm"):
        raise ValueError("--said goes with --confirm TERM")
    if chosen:
        if args.resume:
            raise ValueError("--resume checks another file: it can't change the job's resume")
        r = ats.act_all(cfg, store, args.key, chosen[0][0], chosen[0][1], said=args.said or "")
    else:
        r = ats.check(cfg, store, args.key, args.resume)
    print(json.dumps(r, indent=2, ensure_ascii=False) if args.format == "json" else ats.render(r))
    if r.get("already") and args.format != "json":
        print(f"\nAlready on the resume, so nothing to add: {', '.join(r['already'])}")
    if r.get("done") and args.format != "json":
        print(f"Added: {', '.join(d['term'] for d in r['done'])}")
        for d in r["done"]:
            line = d.get("line") or {}
            for said in (line.get("note"), line.get("limit") and f"limit: {line['limit']}"):
                if said:
                    print(f"  {d['term']}: {said}")


def cmd_followup(args, cfg, store):
    """A follow-up or thank-you email for the job, printed as a draft: nothing is sent or saved."""
    got = followup.draft(cfg, store, args.key, thanks=args.thanks, interviewers=args.interviewer)
    print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json" else followup.render(got))


def cmd_contact(args, cfg, store):
    """Whom to contact about a job and a note to one of them, printed as a draft: nothing is sent or saved."""
    try:
        if args.no_draft:
            got = outreach.who(cfg, store, args.key)
        else:
            got = outreach.draft(cfg, store, args.key, to=args.to or "", role=args.role or "",
                                 index=None if args.pick is None else args.pick - 1)
    except KeyError as e:
        raise SystemExit(e.args[0]) from None
    except ValueError as e:
        raise SystemExit(str(e)) from None
    print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json" else outreach.render(got))


def cmd_draft_answer(args, cfg, store):
    """One form answer for a tracked job, drafted as the extension's panel drafts it: to test and compare drafts
    without a browser. Nothing is filled in or kept."""
    try:
        job, _ = store.find(args.key)
    except KeyError as e:
        raise SystemExit(f"jobwatch: {e.args[0] if e.args else e}") from None
    try:
        got = autofill.draft(cfg, store, job.url, args.question, args.words, help=args.help_text, job=job)
    except ValueError as e:
        raise SystemExit(f"jobwatch: {e}") from None
    if args.format == "json":
        print(json.dumps(got, indent=2))
        return
    if args.steps and got.get("first_draft"):
        print(f"First draft ({len(got['first_draft'].split())} words):\n{got['first_draft']}\n\nFinal:")
    print(got.get("answer") or f"(no answer: {got.get('blocked') or 'nothing to stand on'})")
    for k in ("note", "model"):
        if got.get(k):
            print(f"\n{k}: {got[k]}", file=sys.stderr)


def cmd_cover(args, cfg, store):
    """A cover letter draft for the job, kept as a numbered version; or the saved versions, or two of them side by
    side. Nothing is sent."""
    if args.versions:
        vs = cover.versions(store, args.key)
        print(json.dumps([{k: v for k, v in x.items() if k != "letter"} for x in vs], indent=2)
              if args.format == "json" else cover.render_versions(vs))
        return
    if args.compare is not None:
        if len(args.compare) not in (0, 2):
            raise SystemExit("--compare takes two version numbers (or none, for the last two)")
        try:
            got = cover.compare(store, args.key, *args.compare)
        except ValueError as e:
            raise SystemExit(str(e)) from None
        print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json"
              else cover.render_side_by_side(got))
        return
    if args.check is not None:
        try:
            text = Path(args.check).expanduser().read_text(encoding="utf-8") if args.check else None
            got = cover.check_letter(cfg, store, args.key, text, verify=not args.no_verify)
        except (OSError, ValueError) as e:
            raise SystemExit(str(e)) from None
        print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json" else cover.render_check(got))
        return
    _still_open(args, cfg, store)
    got = cover.draft(cfg, store, args.key, tone=args.tone, emphasis=args.emphasis or "", prefer=args.story,
                      keep=not args.no_save, verify=not args.no_verify)
    print(json.dumps(got, indent=2, ensure_ascii=False) if args.format == "json" else cover.render(got))


def cmd_referrals(args, cfg, store):
    if args.add:
        if not args.company:
            raise ValueError("--add needs --company: where they work")
        p = referrals.add(cfg, store, args.add, args.company, args.title or "", args.note or "", args.reach or "",
                          args.url or "", args.email or "", args.phone or "")
        print(f"Added {p['name']} at {p['company']} (added by hand)."
              + ("" if p["tracked"] else f" No job you track is at {p['company']} yet: they show in the list once "
                 "one is."))
    for name in args.remove or []:
        p = referrals.remove(cfg, store, name)
        print(f"Removed {p['name']} ({p['company']}).")
    for verdict, who in (("use", args.use), ("skip", args.skip), ("clear", args.clear)):
        for name in who or []:
            p = referrals.rate(cfg, store, name, verdict, args.note or "")
            print({"use": f"{p['name']} sorts first when suggesting who to ask.",
                   "skip": f"{p['name']} won't be suggested.",
                   "clear": f"{p['name']} is back to the usual order."}[verdict])
    if args.use or args.skip or args.clear or args.add or args.remove:
        return
    v = referrals.view(cfg, store)
    print(json.dumps(v, indent=2, ensure_ascii=False) if args.format == "json" else referrals.text(v))


def cmd_comp(args, cfg, store):
    job = store.find(args.key)[0]
    key = job.key
    if args.estimate:  # read-only: a guess from what's kept, never written
        if args.clear or any(getattr(args, f) is not None for f in COMP_FIELDS):
            raise SystemExit("--estimate only reads: leave out the fields and --clear (nothing is saved)")
        print(estimate.render(job, estimate.for_job(cfg, store, job)))
        return
    if args.clear:
        store.set_comp(key, **{f: "" for f in COMP_FIELDS})
    store.set_comp(key, **{f: getattr(args, f) for f in COMP_FIELDS})
    kept = store.comp(key)
    said = "; ".join(f"{f} {kept[f]}" for f in COMP_FIELDS if kept[f]) if kept else ""
    print(f"{key}: {said or 'no compensation kept'}")


def cmd_health(args, cfg, store):
    name = comps.company_of(store, args.company)
    if args.clear:
        store.set_health(name, **{f: "" for f in HEALTH_FIELDS})
    store.set_health(name, **{f: getattr(args, f) for f in HEALTH_FIELDS})
    kept = comps.aged(store.health(name))
    print(f"{name}: " + ("; ".join(f"{label} {value}" for label, value in comps.health_lines(kept))
                         if kept else "no company health kept"))


def cmd_comps(args, cfg, store):
    stages = tuple(s for s in STAGES if s in comps.LIVE + (("applied",) if args.applied else ()))
    v = comps.view(cfg, store, stages, args.keys, args.company)
    if args.missing:
        print(json.dumps(comps.missing(v), indent=2, ensure_ascii=False) if args.format == "json"
              else comps.missing_text(v))
        return
    print(json.dumps(v, indent=2, ensure_ascii=False) if args.format == "json" else comps.text(v))


def cmd_check(args, cfg, store):
    if args.keys:  # these jobs only, whatever their status (one closed by mistake reopens if it's up)
        checks = check_postings(store, watched=cfg.boards, jobs=[store.find(k) for k in args.keys])
    elif args.closed_on:
        checks, left = reopen.recheck(cfg, store, args.closed_on)
        if left:
            print(f"{left} not asked: the site stopped answering. Run it again later.", file=sys.stderr)
    elif args.daily:  # what the scheduled check does: Today's alert jobs too, a day's cap, none twice in a day
        checks = check_daily(store, watched=cfg.boards)
    else:
        checks = check_postings(store, tuple(args.status or CHECKED), watched=cfg.boards)
    order = {"closed": 0, "reopened": 1, "unknown": 2, "open": 3}
    for c in sorted(checks, key=lambda c: order[c.result]):
        if c.result != "open" or args.all:
            print(f"{c.result:8}  {c.job.key}  {c.job.display_company}: {c.job.title}"
                  + (f"  ({c.detail})" if c.detail else ""))
    counts = {r: sum(c.result == r for c in checks) for r in order}
    print(", ".join(f"{n} {r}" for r, n in counts.items() if n) or "nothing to check", file=sys.stderr)


def wait_for_interrupt():
    """Block until Ctrl+C (a server running in its own thread is all there is to wait for)."""
    threading.Event().wait()


@contextlib.contextmanager
def _killable():
    """Inside, a `kill` or a closed terminal ends things the way Ctrl+C does, so what was made on the way (a copy of
    the store, hundreds of MB) is removed. Only the first one counts: a second must not cut the clearing up short."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    caught = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None))
              if s is not None and signal.getsignal(s) != signal.SIG_IGN]  # under nohup a hangup stays ignored

    def interrupt(signum, frame):
        for s in caught:
            signal.signal(s, signal.SIG_IGN)
        raise KeyboardInterrupt

    before = {s: signal.signal(s, interrupt) for s in caught}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def cmd_ui(args):
    from .web import serve

    log = getattr(args, "log", None)
    if log:  # what the Windows service passes: pythonw has no console, so its output goes to a file
        log.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(log, "a", buffering=1, encoding="utf-8", errors="replace")
    if getattr(args, "demo", False):  # sample data on a throwaway folder (jobwatch/demo): none of your own is read
        from .demo import session

        with _killable():
            return session.run(args)
    if args.copy:  # the page over a copy of the store, with none of the background work (see timing.serve_here)
        from . import timing

        cfg_path = config.locate(args.config)
        server = None
        with _killable(), timing.scratch("copy") as folder:
            try:
                copied = timing.copy_store(config.load(cfg_path).state, folder / "state.db")
                server, _ = timing.serve_here(cfg_path, copied, port=args.port, band=not args.no_band)
                url = f"http://{APP_HOST}:{server.server_address[1]}/"
                print(f"jobwatch is showing a copy of your store at {url}  (nothing you do here changes your data). "
                      "Press Ctrl+C to stop.", file=sys.stderr, flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
                wait_for_interrupt()
            except KeyboardInterrupt:
                pass
            finally:
                if server:
                    server.shutdown()
                    server.server_close()
        return
    server = serve(config.locate(args.config), port=args.port, open_browser=not args.no_browser,
                   role="prod" if getattr(args, "prod", False) else "", band=not getattr(args, "no_band", False))
    lifeline = getattr(args, "lifeline", False)
    if lifeline:  # started by the MCP server's open_page (pagelaunch.py): stop when the program that started it ends
        threading.Thread(target=_on_lifeline_end, args=(server,), name="jobwatch-lifeline", daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    if lifeline:  # the background work's threads must not keep a page nobody can reach alive
        os._exit(0)


def _on_lifeline_end(server):
    """Wait for stdin, a pipe from the program that started the page, to close (it ends, however it ends), then stop."""
    try:
        sys.stdin.buffer.read()
    except (OSError, ValueError):
        pass
    print("jobwatch ui: the program that started it has ended: stopping", file=sys.stderr, flush=True)
    server.shutdown()


def cmd_timing(args):
    from urllib.parse import urlparse

    from . import costs, timing

    server = copied = None
    if args.load and (args.cold or args.url):
        raise ValueError("--load runs in the server started here: not with --cold or --url")
    if args.cold and (args.url or not args.copy):
        raise ValueError("--cold starts a server of its own and builds indexes in the store: use it with --copy, "
                         "not --url")
    if args.cpu and args.url:
        raise ValueError("--cpu counts this process's CPU and the programs it starts: not with --url")
    with _killable(), contextlib.ExitStack() as held:
        if args.url:
            u = urlparse(args.url if "//" in args.url else f"//{args.url}")
            host, port = u.hostname or "127.0.0.1", u.port or 8765
            token = timing.page_token(host, port)
        else:
            if args.demo:   # made-up data on a throwaway folder: none of your own is read
                from .demo import session

                cfg_path = session.make()
                held.callback(session.remove, cfg_path)
            else:
                cfg_path = config.locate(args.config)
            if not cfg_path.is_file():
                raise ValueError(f"no watchlist at {cfg_path}")
            if args.copy:
                folder = held.enter_context(timing.scratch("timing"))
                copied = timing.copy_store(config.load(cfg_path).state, folder / "state.db")
            if args.cold:
                for path in args.profile:   # each on a fresh app: the first call's cost, not a warm one's
                    where = timing.profile_cold(cfg_path, copied, path, after_write=args.after_write,
                                                after=tuple(args.after))
                    print(f"-- where the {'call after a write to' if args.after_write else 'first'} {path} "
                          f"spends its time\n{where}", file=sys.stderr)
                steps = timing.cold_start(cfg_path, copied)
                rounded = {k: round(v) for k, v in steps.items()}
                print(json.dumps(rounded, indent=2) if args.json else timing.render_cold(steps))
                return
            server, token = timing.serve_here(cfg_path, copied)
            host, port = "127.0.0.1", server.server_address[1]
        try:
            client = timing.Client(host, port, token, gzip=not args.no_gzip)
            tabs = {t.lower() for t in args.tab or ()}
            company = args.company or ("" if tabs and "company" not in tabs else timing.pick_company(client))
            job = args.job or ("" if tabs and "job" not in tabs else timing.pick_job(client))
            with timing.busy(args.load):
                rows = timing.measure(client.get, timing.calls(args.tab, company, args.combined, job), args.runs,
                                      meter=costs.watch if args.cpu else None,
                                      prepare=lambda p: timing.as_page(p, client.json))
            for path in args.profile if server else ():
                print(f"-- where {path} spends its time\n{timing.profile(server.app, path, args.top)}",
                      file=sys.stderr)
        finally:
            if server:
                server.shutdown()
                server.server_close()
    print(timing.to_json(rows) if args.json else timing.render(rows))


def ui_running(port: int, host: str = APP_HOST) -> bool:
    """Whether a jobwatch page already answers on this port (a quick probe, as the browser would reach it)."""
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        conn.request("GET", "/", headers={"Host": f"{host}:{port}"})
        return conn.getresponse().getheader("Server", "").startswith("jobwatch/")
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def cmd_open(args):
    """Bare `jobwatch`: open the page. One that is already running (say, the login item) just gets a browser tab;
    otherwise this starts it, as `jobwatch ui` does."""
    from . import service

    args.port = service.installed_port() or 8765
    args.no_browser = False
    if ui_running(args.port):
        url = f"http://{APP_HOST}:{args.port}/"
        print(f"jobwatch is already running: opening {url}", file=sys.stderr)
        webbrowser.open(url)
        return
    return cmd_ui(args)


def cmd_mcp(args):
    try:
        from . import mcp_server
    except ImportError as e:
        if e.name != "mcp" and not str(e.name).startswith("mcp."):
            raise
        raise SystemExit("jobwatch: the MCP server needs the mcp package: "
                         "pip install --upgrade 'jobwatch[mcp]'") from None
    if args.config:
        os.environ["JOBWATCH_CONFIG"] = str(args.config)
    mcp_server.main()


def cmd_service(args):
    from . import service

    try:
        if args.action == "install":
            url = service.install(config.locate(args.config), args.port)
            print(f"jobwatch ui now starts when you log in and restarts if it stops: {url}\n"
                  f"Log: {service.log_path()}. Undo with `jobwatch service uninstall`.")
            if service.note():
                print(service.note())
        elif args.action == "uninstall":
            print("Removed: jobwatch ui no longer starts at login." if service.uninstall() else "Not installed.")
        else:
            s = service.status()
            if not s["installed"]:
                print("Not installed. `jobwatch service install` starts jobwatch ui at login.")
            else:
                state = (("running" + (f" (pid {s['pid']})" if s["pid"] else "")) if s["running"]
                         else "installed, not running: see the log")  # Windows has no pid to give
                print(f"{state}\n{s['url'] or ''}\nLog: {s['log']}")
                for key, label in (("job_state", "Job state"), ("exit_reason", "Last exit reason")):
                    if s.get(key):
                        print(f"{label}: {s[key]}")
                if s.get("hint"):
                    print(s["hint"])
    except service.ServiceError as e:
        raise SystemExit(f"jobwatch: {e}") from None


def _prod_watchlist(args) -> Path:
    """The real watchlist: -c, else the one the page's launchd job runs with, else the usual places."""
    from . import service

    if args.config:
        return Path(args.config).expanduser()
    try:
        import plistlib

        run = plistlib.loads(service.plist_path().read_bytes()).get("ProgramArguments", [])
        return Path(run[run.index("-c") + 1])
    except (OSError, ValueError, IndexError, plistlib.InvalidFileException):
        return config.locate(None)


def _deploy_activity(cfg_path: Path, text: str, ok: bool = True, detail=(), by: str = "deploy"):
    """A plain line in the page's Activity (kind "deploy"); never fails the deploy."""
    try:
        cfg = config.load(cfg_path)
        store = Store(cfg.state)
        try:
            store.log("deploy", text, ok=ok, detail=[str(d) for d in detail][:30], by=by)
        finally:
            store.close()
    except Exception as e:  # the deploy is done either way
        print(f"jobwatch: not noted in Activity: {type(e).__name__}: {e}", file=sys.stderr)


def _switch_steps(staged: list[Path]) -> str:
    domain = f"gui/{os.getuid()}"
    agents = Path.home() / "Library" / "LaunchAgents"
    by_hand = [f"  cp {p} {agents}/" for p in staged]
    for p in sorted(staged, key=lambda p: p.stem == "io.github.jobwatch.ui"):
        by_hand.append(f"  launchctl bootout {domain}/{p.stem}; launchctl bootstrap {domain} {agents / p.name}")
    return ("Prod is set up; nothing that runs was changed. To switch over (when you're not in the page: it restarts "
            "once), run\n  jobwatch deploy --switch\nwhich does this (keeping each job's old plist as "
            ".plist.before-prod), the page last:\n" + "\n".join(by_hand))


def cmd_deploy(args):
    """`jobwatch deploy`: move the prod page to the newest tested commit of origin/main (see deploy.py)."""
    from . import deploy, extension_folder, service

    if args.untested and args.if_idle:
        raise SystemExit("jobwatch: --untested is a choice you make yourself: the --if-idle job never takes it")
    prod = Path(args.prod).expanduser() if args.prod else deploy.prod_dir()
    history = deploy.history_path()
    cfg_path = _prod_watchlist(args)
    port = service.installed_port() or 8765
    target = args.target or deploy.REF
    by = "schedule" if args.if_idle else "deploy"
    reference = deploy.reference_python()  # the main checkout's virtualenv: what prod's must be able to do too

    def restart() -> str:
        if not deploy.loaded(deploy.PROD_LABEL):
            return f"{deploy.PROD_LABEL} isn't loaded, so nothing was restarted"
        deploy.kickstart(deploy.PROD_LABEL)
        time.sleep(1)  # the old page lets go of the port
        if deploy.wait_for(lambda: ui_running(port)):
            return f"the page is back at http://{APP_HOST}:{port}/"
        return f"the page hasn't answered on port {port} yet: see ~/Library/Logs/jobwatch-ui.log"

    try:
        if args.install:
            print(_switch_steps(deploy.install(prod, cfg_path, history=history, target=target)))
            return
        if args.switch:
            deploy.switch(history, wait=lambda: deploy.wait_for(lambda: ui_running(port)))
            return
        if args.repair_env:
            report = deploy.install_env(prod, reference)
            print(report.line())
            print("Nothing was restarted: a page that is already running doesn't see a package installed after it "
                  f"started. Restart it when you can (a deploy with changes does): launchctl kickstart -k "
                  f"gui/{os.getuid()}/{deploy.PROD_LABEL}")
            if report.missing or report.have is None:
                raise SystemExit(1)
            return
        if args.status:
            st = deploy.status(prod, target)
            if args.json:
                tests = deploy.ci_checks(prod, st.commit, st.target_commit, target != deploy.REF) if st.behind else None
                print(json.dumps(deploy.pill_answer(st, tests), indent=2))
                return
            print(st.line())
            if st.behind and not st.ahead:
                print(deploy.test_lines(deploy.ci_checks(prod, st.commit, st.target_commit, target != deploy.REF)))
            print(deploy.environment(prod, reference).line())
            folder = extension_folder.sync(prod, st.commit, move=False)
            if folder and folder.line:
                print(folder.line)
            return
        if args.if_idle and not args.dry_run:
            free, since = deploy.idle(deploy.used_file(config.load(cfg_path).state), args.idle_minutes)
            if not free:
                print(f"Deploy skipped: you are in the page (last used {since:.0f} min ago)")
                _deploy_activity(cfg_path, "Deploy skipped: you are in the page", by=by)
                return
        if args.rollback:
            r = deploy.rollback(prod, history=history, restart=None if args.dry_run else restart)
            print(r.line)
            _deploy_activity(cfg_path, f"Rolled prod back to {r.commit[:7]}", detail=r.changes, by=by)
            return
        r = deploy.deploy(prod, target, history=history, dry_run=args.dry_run, restart=restart, reference=reference,
                          untested=args.untested)
        print(r.line)
        if r.ci:
            print(r.ci)
        if folder := r.extension:  # after the result, so it is what is read last
            if folder.line:
                print(folder.line)
            if folder.stale:
                _deploy_activity(cfg_path, "Extension folder not updated: it still has older code", ok=False,
                                 detail=[folder.line], by=by)
            elif folder.reload:
                _deploy_activity(cfg_path, "Extension folder updated: reload the extension in chrome://extensions",
                                 detail=[folder.line], by=by)
        if r.deployed:
            said = " without passed tests" if r.untested else ""
            _deploy_activity(cfg_path, f"Deployed prod{said}: {deploy.plural(len(r.changes), 'change')}",
                             detail=([r.ci] if r.untested else []) + [deploy.short(t) for t in r.changes], by=by)
        elif r.held and not args.dry_run:
            _deploy_activity(cfg_path, "Deploy held back: no newer version has passed its tests", ok=not r.failed,
                             detail=r.ci.splitlines(), by=by)
            if not args.if_idle:  # the daily job tries again tomorrow; a person asked for a deploy and got none
                raise SystemExit(1)
    except deploy.GateFailed as e:
        print("\n".join(e.lines), file=sys.stderr)
        _deploy_activity(cfg_path, "Deploy stopped: the safety gate failed", ok=False, detail=e.lines[-12:], by=by)
        raise SystemExit(f"jobwatch: {e}") from None
    except deploy.DeployError as e:
        raise SystemExit(f"jobwatch: {e}") from None


def cmd_dev(args):
    """`jobwatch dev`: the dev page on a copy of the data, from a tree you name (see devmode.py)."""
    from . import DEV_HOST, deploy, devmode

    try:
        if args.serve:
            return devmode.serve_dev(args.port, online=args.online)
        if args.stop:
            print("Stopped the dev page." if devmode.stop() else "The dev page wasn't installed.")
            return
        where = devmode.home()
        if args.copy_only:
            devmode.snapshot(_prod_watchlist(args), where)
            print(f"copied your data to {where}")
            return
        if args.screenshot:
            for path in devmode.screenshot(devmode.url(args.port), Path(args.screenshot).expanduser()):
                print(f"saved {path}")
            return
        if args.status:
            job = devmode.installed()
            run = (job or {}).get("ProgramArguments", [])
            port = int(run[run.index("--port") + 1]) if "--port" in run else args.port
            print(f"dev page: {devmode.url(port)} ({'answering' if ui_running(port, DEV_HOST) else 'not answering'})"
                  if job else "dev page: not installed (`jobwatch dev` starts it)")
            if job:
                print(f"from: {job.get('WorkingDirectory')}" + ("  (online)" if "--online" in run else ""))
            try:
                snap = devmode.load_snapshot(where)
                print(f"data: a copy taken {snap.taken_day}, in {where}")
            except devmode.DevError as e:
                print(f"data: {e}")
            return
        tree = Path(args.tree).expanduser().resolve() if args.tree else (deploy.main_repo() or deploy.own_tree())
        if not (tree / "jobwatch" / "cli.py").is_file():
            raise devmode.DevError(f"{tree} isn't a jobwatch checkout (no jobwatch/cli.py in it)")
        if args.refresh_data or not (where / devmode.SNAPSHOT).exists():
            devmode.stop()  # the copy is replaced under it
            devmode.snapshot(_prod_watchlist(args), where)
        devmode.start(tree, args.port, args.online, where)
        up = deploy.wait_for(lambda: ui_running(args.port, DEV_HOST), seconds=60)
        print(f"dev page: {devmode.url(args.port)} from {tree}" if up else
              f"the dev page hasn't answered on port {args.port} yet: see {devmode.log_path()}")
        if not up:
            raise SystemExit(1)
    except (devmode.DevError, deploy.DeployError, ConfigError) as e:
        raise SystemExit(f"jobwatch: {e}") from None


def cmd_list(args, cfg, store):
    rows = [(job, rec) for job, rec in store.jobs(tuple(args.status) if args.status else None, include_closed=True)
            if company.located(job, args.where or ())]
    if args.count:
        print(len(rows))
        return
    for job, rec in rows:
        closed = {"closed": " [closed]", "checking": " [checking: closed once]"}.get(closed_state(rec), "")
        place = f" · {p}" if (p := company.place_text(job.places)) else ""
        note = f"  ({rec['note']})" if rec.get("note") else ""
        came = f"({origin.line(job, rec)}, ingested {local_when(rec['first_seen'])})"
        print(f"{rec['status']:8} {local_day(rec['status_at'] or rec['first_seen'])}  {job.display_company}: "
              f"{job.title}{place}{closed}{note}  `{job.key}`  {came}")
    if not rows:
        print("no jobs")


def _tracking(p: argparse.ArgumentParser):
    p.add_argument("--note", help="REPLACES the whole note, and the history in it with it (the one replaced is kept: "
                   "`jobwatch notes KEY --undo`). To record news, use --add-note")
    p.add_argument("--add-note", metavar="TEXT", help="adds a dated line to the note, keeping what's there (the "
                   "normal way to record news)")
    p.add_argument("--on", metavar="DAY", help="the day you applied, if not today (YYYY-MM-DD)")
    p.add_argument("--next", metavar="STEP", help="what happens next, e.g. 'check in with the recruiter'")
    p.add_argument("--round", choices=[*ROUNDS, ""], metavar="ROUND", help="which interview the next step is "
                   f"({', '.join(ROUNDS)}): a meeting on the Interviews tab and calendar, whatever its words; "
                   "'' clears it")
    p.add_argument("--length", metavar="TIME", help="how long the meeting lasts when its next step gives no end "
                   "time, e.g. 15m, 45 min, 1h30m (else a length the step states, else 30 minutes for a recruiter "
                   "screen or informal chat and an hour for the rest); '' clears it")
    p.add_argument("--follow-up", metavar="DAY", help="when to act on it: YYYY-MM-DD, tomorrow or +N days; "
                   "none clears it")


def _at_least(lowest: int):
    """An argparse type for how many jobs to score or list: a whole number, `lowest` or more. A 0 where it would
    read as "no limit", or a negative number cutting from the end of a list, is refused before anything is spent."""
    def number(text: str) -> int:
        try:
            n = int(text)
        except ValueError:
            n = None
        if n is None or n < lowest:
            raise argparse.ArgumentTypeError(f"a whole number, {lowest} or more, not {text!r}")
        return n
    return number


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="jobwatch",description="Run jobwatch alone to open the app in your browser. "
                                 "Watch company job boards (Greenhouse, Lever, "
                                 "Ashby, Workable, Workday, Eightfold, Jibe, Rippling, Google Careers, Amazon, "
                                 "Oracle Recruiting Cloud, SmartRecruiters, Avature, iCIMS, Jobvite, Taleo, Comeet, "
                                 "Gem, Recruitee, "
                                 "careers sites with a job sitemap, HN's Who is hiring, VC portfolio job boards) "
                                 "and get a ranked digest "
                                 "of new matches.")
    ap.add_argument("--version", action="version", version=f"jobwatch {__version__}")
    ap.add_argument("-c", "--config", help="watchlist file (default: ./jobwatch.yaml, $JOBWATCH_CONFIG, "
                    "~/.config/jobwatch/config.yaml)")
    sub = ap.add_subparsers(dest="command", title="commands", metavar="COMMAND")

    p = sub.add_parser("init", help="write an example watchlist")
    p.add_argument("path", nargs="?", help="where to write it (default: ~/.config/jobwatch/config.yaml, which the "
                   "page and the extension use, or ./jobwatch.yaml when this folder has one)")
    p.add_argument("--force", action="store_true")
    p.add_argument("--share-data", action="store_true", help="read and write the default database even if it holds "
                   "another watchlist's data (otherwise a new watchlist elsewhere gets its own, beside it)")
    p.set_defaults(func=cmd_init, needs_config=False)

    p = sub.add_parser("find", help="find a company's job board (by name, or a job/careers link)")
    p.add_argument("company", nargs="+")
    p.add_argument("--try-variants", action="store_true", help="when the name as given finds no board, try its "
                   "variants in turn (without Inc, LLC, Corp, Ltd or Holding, cut to its first words, split into "
                   "words) and say which one found a board; --add watches that board")
    p.add_argument("--roles", metavar="TEXT", help="also list each board's open roles with TEXT in the title, "
                   "with place, pay and posted day")
    p.add_argument("--add", action="store_true", help="watch the board found (the watchlist is rewritten, the old "
                   "one kept as .bak); with several found, give the one to add as source:board")
    p.add_argument("--name", metavar="COMPANY", default="", help="with --add: the company's name to show, for a board "
                   "given as a link or source:board")
    p.set_defaults(func=cmd_find, needs_config=False)

    p = sub.add_parser("returnships", help="return-to-work programs (returnships) for people coming back after a "
                                           "career break: each with its official page and the day it was last read")
    p.add_argument("--check", action="store_true", help="read every program's page again and say which still "
                   "describe a program, which are gone and which couldn't be read; exits 1 when one is gone or changed")
    p.add_argument("--mark", action="store_true", help="with --check: put today's date on the programs that passed, "
                   "in the list's file (a jobwatch checkout's jobwatch/data/returnships.yaml)")
    p.set_defaults(func=cmd_returnships, needs_config=False)

    p = sub.add_parser("directory", help="the starter directory a first run reads to find companies hiring for "
                       "your titles: public boards of large employers and of venture funds' portfolios")
    p.add_argument("--resolve", action="store_true", help="look up the board of each company that has none yet "
                   "(from its careers page, else its name, as `find` does) and write it into the directory")
    p.add_argument("--check", action="store_true", help="peek at every board and say which still list open roles; "
                   "exits 1 when one is gone")
    p.add_argument("--mark", action="store_true", help="with --check: put today's date on the boards that listed "
                   "open roles, in the directory's file (a jobwatch checkout's jobwatch/data/directory.yaml)")
    p.set_defaults(func=cmd_directory, needs_config=False)

    p = sub.add_parser("discover", help="find companies hiring for your titles and places, with no company named: "
                       "reads the starter directory's boards (see `jobwatch directory`) and says which have matching "
                       "jobs; --add watches them")
    p.add_argument("--add", action="store_true", help="watch the boards with a matching job, keep the jobs found, "
                   "and turn on suggestions.auto_watch (the watchlist is rewritten, the old one kept as .bak)")
    p.add_argument("--no-nearby", action="store_true", help="skip the employers near your places (see `jobwatch "
                   "nearby`)")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("nearby", help="employers near your places that hire for your titles, from public registries "
                       "(hospitals and health systems, from Medicare's hospital list, for clinical titles); discover "
                       "reads their boards first")
    p.add_argument("--place", action="append", metavar="PLACE", help="look near this place instead (\"Millbrook, "
                   "OH\", or a state); give it more than once for more places")
    p.add_argument("--boards", action="store_true", help="look up each employer's job board, as `find` does, and say "
                   "which have none jobwatch reads and why (kept in the cache for a month)")
    p.set_defaults(func=cmd_nearby)

    p = sub.add_parser("scan", help="check a list of companies (a post naming who's hiring, an investor's "
                       "portfolio) against your filters: each one's board, its jobs that pass, and with --add, "
                       "watch the ones with any")
    p.add_argument("company", nargs="*", help="company names, careers-page links or source:board entries")
    p.add_argument("--file", action="append", metavar="FILE",
                   help="a file of them, one a line (# starts a comment); - reads them from stdin")
    p.add_argument("--add", action="store_true", help="watch each company's board that has --min matching jobs "
                   "(the watchlist is rewritten, the old one kept as .bak)")
    p.add_argument("--min", type=int, default=1, metavar="N", help="matching jobs that get a board added (default "
                   "1: a list you picked is worth more than an alert's sample, which suggestions.min_jobs judges)")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("fetch", help="check every board and record new roles")
    p.add_argument("--reread", nargs="+", default=[], metavar="BOARD",
                   help="read these boards' postings again, even ones already stored (by name or entry, as "
                        "`jobwatch list` shows them): after a jobwatch update that reads their pages better")
    p.add_argument("--all", action="store_true", help="read the slow boards too, even if they aren't due yet (see "
                                                      "slow_boards in the watchlist)")
    p.add_argument("--only", metavar="BOARD", default="",
                   help="read just this board (by name or entry), paused or not, and nothing else: the page's Retry "
                        "now. A board whose check you passed in a window is read in jobwatch's own browser")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("solve", help="a board Blocked by a \"prove you are human\" check: open its careers page in a "
                       "browser window of jobwatch's own, wait while you pass the check there, then read its jobs. "
                       "Later checks read it in that browser while the site lets them (needs jobwatch[browser])")
    p.add_argument("board", metavar="BOARD", help="the board, by name or entry, as `jobwatch list` shows it")
    p.add_argument("--timeout", type=float, default=300, metavar="SECONDS",
                   help="how long the window waits for you to pass the check (default 300: 5 minutes)")
    p.add_argument("--trace", type=Path, metavar="FILE",
                   help="write what the window saw to FILE, as JSON (never cookie values): each link read (how it "
                        "answered, how it began), what each step of an Avature board's sitemap, feed and search "
                        "pages found, and the window's page and the board's search page as a visitor sees them: to "
                        "see why a board read nothing")
    p.set_defaults(func=cmd_solve)

    for name, func, help_ in (("digest", cmd_digest, "ranked list of new matching jobs"),
                              ("run", cmd_run, "fetch, then digest (for a daily schedule)")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--score", type=_at_least(0), default=None, metavar="N",
                       help="score the N most relevant unscored jobs with shortlist-ai (0: none; default: config)")
        p.add_argument("--all", action="store_true", help="every matching job: past the top display.today, and "
                       "those already shown in an earlier digest")
        p.add_argument("--peek", action="store_true", help="don't mark the listed jobs as shown")
        p.add_argument("--limit", type=_at_least(1), default=None, metavar="N",
                       help="list the top N (default: display.today in the watchlist, 10 unless set)")
        p.add_argument("--company", default="", metavar="NAME",
                       help="only this company's jobs (its name or board), best first: to pick among its roles")
        p.add_argument("--role", action="append", choices=[k for k, _ in rolekinds.labels()], metavar="KIND",
                       help="only jobs whose title names this kind of work, as Today's Roles checkboxes sort them: "
                       + ", ".join(f"{k} ({label})" for k, label in rolekinds.labels()) + "; repeatable")
        p.add_argument("--format", choices=["md", "json"], default="md")
        p.add_argument("-o", "--out", type=Path)
        p.add_argument("--notify", action="store_true", help="instead of the list: a macOS notification naming the "
                       "best matches first seen since the last digest (with fit or pay), and a digest page the "
                       "notification opens; nothing new, nothing shown. -o writes the page to a file. The scheduled "
                       "check does this by itself once a day unless `morning: {notify: off}` (see the guide)")
        p.add_argument("--dry-run", action="store_true", help="with --notify: print what it would say; show nothing, "
                       "save nothing")
        p.add_argument("--really-notify", action="store_true", help=REALLY_HELP)
        p.set_defaults(func=func)

    p = sub.add_parser("score", help="score Today's unscored jobs against your resume, most relevant first")
    p.add_argument("key", nargs="?", default=None, metavar="KEY",
                   help="score only this job (a job whose posting is closed is not scored unless --force)")
    p.add_argument("--force", action="store_true",
                   help="with KEY: score it even though its posting is closed or being checked, or it has a score "
                   "already; one call, your choice")
    p.add_argument("--limit", type=_at_least(1), default=None, metavar="N", help="stop after N jobs")
    p.add_argument("--context",choices=config.SCORE_CONTEXTS, default=None,
                   help="what the scorer reads about you this time (default: scoring.context in the watchlist): "
                   "resume, resume_facts or resume_facts_stories; see `jobwatch scores --show-context`")
    p.add_argument("--dry-run", action="store_true",
                   help="with KEY: score it and print the new score and gaps beside the stored one; nothing is saved "
                   "(the call is still paid for)")
    p.add_argument("--show-prompts", action="store_true",
                   help="print the prompts scoring sends (edited ones from scoring.prompts) and stop")
    p.add_argument("--backend", default=None, metavar="BACKEND",
                   help=f"score with this backend this time ({', '.join(BACKENDS)}, or a provider from "
                   "scoring.providers; default: scoring.backend in the watchlist)")
    p.add_argument("--model", default=None, help="score with this model this time (default: scoring.model, or "
                   "shortlist-ai's own for the backend)")
    p.add_argument("--rescore", type=float, nargs="?", const=0, default=None, metavar="MIN",
                   help="score again, best first, Today's and queued jobs whose score another model made (the other "
                   "backend, a fallback, or before scores said who made them), scoring at least MIN; no daily limit")
    p.add_argument("--compare", type=_at_least(1), default=0, metavar="N",
                   help="score N already-scored jobs again (lowest to highest score) with --backend/--model and "
                   "show the old and new scores side by side; nothing is saved")
    p.add_argument("--stored-by", default=None, metavar="BACKEND",
                   help="with --compare: only jobs this backend scored (say, Claude's scores as the reference)")
    p.add_argument("--prompts", type=Path, default=None, metavar="FILE",
                   help="with --compare: edited prompts to try (YAML, name: text, as --show-prompts names them), "
                   "for this run only; the watchlist's prompts and every stored score stay as they are")
    p.add_argument("--batch-api", action="store_true",
                   help="score with Claude through the Message Batches API: half price, results in minutes (at most "
                   "a day); for big runs nobody is waiting on. A stopped run collects its batch next time")
    p.add_argument("--incomplete", action="store_true",
                   help="score again the jobs whose score left requirements unjudged (each counted as not met), "
                   "saved before such a result counted as a failure")
    p.add_argument("--redo-kept", action="store_true",
                   help="score again, with the scorer in use, the jobs whose score --keep-old kept from an earlier "
                   "one (with --batch-api: half price)")
    p.add_argument("--keep-old", nargs="?", const="", default=None, metavar="SCORER",
                   help="after a scorer change that doesn't change what scores mean (say, a prompt reordered for "
                   "caching), keep one earlier scorer's scores as current instead of scoring those jobs again: by "
                   "default the scorer in use just before, or the one whose id (after 'scorer-') is given. Scores "
                   "from other, replaced scorers stay set aside. Scores nothing")
    p.add_argument("--cost", action="store_true",
                   help="what scoring has used and cost (as Settings shows it: jobs per backend, the Claude API's "
                   "dollars this month, the recorded runs by day) and stop")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("credit", help="the Claude credit entry of scoring.fallback (an API credit that ends or renews "
                       "monthly): its end or renewal day, spend against the caps, and --test, one real call through it")
    p.add_argument("--entry", default=None, metavar="'claude:MODEL monthly DAY'",
                   help="look at or test this entry (or 'claude:MODEL until YYYY-MM-DD') instead of the watchlist's "
                   "(it is not saved)")
    p.add_argument("--test", action="store_true",
                   help="score the one unscored job with the shortest posting through it alone, and show the "
                   "ledger's charge for the call (saved as that job's score)")
    p.add_argument("--job", default=None, metavar="KEY",
                   help="with --test: this job (a key from `unscored`, which lists jobs left to the Score "
                   "button too) instead of the shortest posting")
    p.set_defaults(func=cmd_credit)

    p = sub.add_parser("scorers", help="each quota pool as an on/off flag (claude_api, agy_claude_gpt, agy_gemini, "
                       "local) and each step of the scoring chain, active or paused (until when, why, who set it); "
                       "--pause and --resume hold or free a step or a pool by hand. Calls no model")
    p.add_argument("--pause", nargs="?", const="", default=None, metavar="STEP",
                   help="hold this step (as listed, e.g. agy:claude-sonnet-5-5-high), or with --pool a whole pool, "
                   "until --until: the chain skips it with no call, as when its quota runs out")
    p.add_argument("--until", default=None, metavar="'YYYY-MM-DD HH:MM'", help="with --pause: your local time")
    p.add_argument("--reason", default="", metavar="TEXT", help="with --pause: what the list says about it")
    p.add_argument("--resume", nargs="?", const="", default=None, metavar="STEP",
                   help="end this step's pause now (or with --pool, the pool's)")
    p.add_argument("--pool", default=None, metavar="NAME",
                   help="with --pause or --resume: act on this quota pool (as listed) instead of one step")
    p.set_defaults(func=cmd_scorers)

    p = sub.add_parser("cloud-check", help="with llm.order: ask each cloud model a tiny made-up question now, and say "
                       "whether it's back, still out, or held by jobwatch's own cap or end date. A back one is used "
                       "again at once")
    p.add_argument("--status", action="store_true", help="only what jobwatch last learned; calls no model")
    p.add_argument("--rescore-local", action="store_true",
                   help="once back, mark the scores the local model stood in for, to be scored again")
    p.set_defaults(func=cmd_cloud_check)

    p = sub.add_parser("unscored", help="Today's jobs with no fit score yet, and why (in line, no posting text...)")
    p.add_argument("--no-text", action="store_true", help="only the jobs waiting for their posting's text, each with "
                   "its link: give them the text with `mark KEY --url LINK` or `mark KEY --text FILE`")
    p.set_defaults(func=cmd_unscored)

    p = sub.add_parser("fill-text", help="give queued, new and shown jobs with no posting text some: from the "
                       "company's board, then the job's own link; LinkedIn and Indeed pages only your browser can "
                       "read (--open lists them; --set saves what a browser read)")
    p.add_argument("--open", action="store_true", help="only list the jobs whose link is a LinkedIn or Indeed "
                   "posting, one link a line, to open each in a new tab for the extension's Read posting button (or "
                   "Chrome) to read; nothing is looked up")
    p.add_argument("--set", metavar="KEY", help="save the text a browser read from this LinkedIn or Indeed job's page "
                   "(its description is cut out of the page's text; a sign-in wall or captcha is refused)")
    p.add_argument("--page-text", type=Path, metavar="FILE", help="with --set: the page's text (- reads stdin)")
    p.add_argument("--status", action="append", choices=("new", "shown", "queued"),
                   help="which jobs to look at (repeat; default new, shown and queued)")
    p.add_argument("--limit", type=int, default=filltext.CAP, help=f"jobs looked at in a run (default {filltext.CAP})")
    p.add_argument("--dry-run", action="store_true", help="say what would be filled in; record nothing")
    p.set_defaults(func=cmd_fill_text)

    p = sub.add_parser("relink", help="give a tracked job a different link (a recruiter's posting for a LinkedIn "
                       "alert's): the old link stays as its second; the text is read from the new link")
    p.add_argument("key", help="the job's key, posting id or company")
    p.add_argument("url", help="the new link (http or https, no sign-in in it)")
    words = p.add_mutually_exclusive_group()
    words.add_argument("--text", type=Path, metavar="FILE", help="the posting's text, instead of reading it from the "
                       "link (- reads stdin); it replaces the text there")
    words.add_argument("--keep-text", action="store_true", help="keep the text jobwatch has and never read the link "
                       "(a site that doesn't allow it, or the same posting)")
    p.add_argument("--keep-old", dest="keep_old", action="store_true", default=True, help="keep the old link as the "
                   "job's second link, the card's Also on link (the default)")
    p.add_argument("--drop-old", dest="keep_old", action="store_false", help="don't keep the old link as the second "
                   "link (it is still in the note line)")
    p.add_argument("--reason", default="", metavar="WORDS", help='say where the link came from in the note line '
                   '("from the recruiter")')
    p.add_argument("--dry-run", action="store_true", help="read the link and say what would change; record nothing")
    p.set_defaults(func=cmd_relink, read_only_when_dry=True)

    p = sub.add_parser("client", help="name the end client of a job found through a staffing firm: the client becomes "
                       "its company (card, comps, health, comp, calendar), the firm stays as \"via\" in the title and "
                       "keeps the Staffing firm tag; the key and everything kept on the job stay")
    p.add_argument("key", help="the job's key, posting id or company")
    p.add_argument("name", nargs="?", default="", help="the client's name (an empty name does what --clear does)")
    p.add_argument("--clear", action="store_true", help="undo it: the staffing firm is the company again and the "
                   "via is taken off the title")
    p.set_defaults(func=cmd_client)

    p = sub.add_parser("card-facts", help="keep the pay and posted age a job site shows beside a posting, or count "
                       "the LinkedIn jobs missing them")
    p.add_argument("key", nargs="?", help="the job's key, posting id or company")
    p.add_argument("--pay", metavar="WORDS", help='the pay chip as the site writes it: "$150K/yr", "$50/hr - $60/hr"')
    p.add_argument("--posted", metavar="WORDS", help='the age as the site writes it: "2 weeks ago"')
    p.add_argument("--as-of", dest="as_of", metavar="YYYY-MM-DD", help="the day the site said it (default: today)")
    p.add_argument("--gaps", action="store_true", help="only count the open LinkedIn jobs missing pay or a date")
    p.set_defaults(func=cmd_card_facts)

    p = sub.add_parser("repay", help="read a job's posted pay again from its saved posting text, when it has none")
    p.add_argument("key", help="the job's key, posting id or company")
    p.add_argument("--text", type=Path, metavar="FILE", help="read the pay from this text instead (what the posting's "
                   "page shows outside its description: \"Pay: $150,000 - $160,000 a year\"); the saved posting text "
                   "is left as it is (- reads stdin)")
    p.set_defaults(func=cmd_repay)

    p = sub.add_parser("repay-smartrecruiters", help="read the posted pay of stored SmartRecruiters jobs that have "
                       "none from their pages again")
    p.add_argument("key", nargs="?", help="one job's key, posting id or company (default: every such job)")
    p.set_defaults(func=cmd_repay_smartrecruiters)

    p = sub.add_parser("place", help="say where a job added by hand or from an alert really is, when what the alert "
                       "said is wrong (an on-site job tagged remote by a search for \"remote\")")
    p.add_argument("key", nargs="?", help="the job's key, posting id or company")
    p.add_argument("places", nargs="*", metavar="PLACE", help='the places, replacing the job\'s ("Boulder, CO")')
    p.add_argument("--alert-tags", action="store_true",
                   help="every job tagged remote on a LinkedIn alert's word while naming a city: set hybrid or on-site "
                        "where its own place, title or text says so, else drop the tag (a dry run without --apply)")
    p.add_argument("--apply", action="store_true", help="with --alert-tags: make the changes")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--onsite", dest="remote", action="store_false", default=None,
                       help="not remote: take the tag off, and a later alert never puts it back")
    where.add_argument("--remote", dest="remote", action="store_true", help="remote")
    p.add_argument("--reason", default="", metavar="WORDS",
                   help='say how you know in the note line ("from the posting")')
    p.set_defaults(func=cmd_place)

    p = sub.add_parser("text-gaps", help="list the jobs whose saved posting text states a pay they don't have or "
                       "ties a remote tag to the company's offices, and the ones tagged remote on a LinkedIn alert's "
                       "word alone. Read-only unless --apply (sets the pays)")
    p.add_argument("--status", action="append", choices=STATUSES, metavar="STATUS",
                   help="only jobs in this status (repeatable; default new, shown and queued)")
    p.add_argument("--all", action="store_true", help="the jobs your filters hide too (slower)")
    p.add_argument("--apply", action="store_true", help="set each pay found (a pay that is there is never changed); "
                   "place gaps are never changed")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_text_gaps)

    p = sub.add_parser("text-cover", help="Today's candidate jobs (open, passing every filter) counted by where they "
                       "came from: how many have no posting text (and how many of those prune dropped), no fit "
                       "score, are older than 30 days, were never checked to still be posted. Counts only; "
                       "read-only")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_text_cover, read_only=True)

    p = sub.add_parser("text-fetch", help="read the posting text of Today's and queued jobs that have none and "
                       "link to a company's board or careers page (never LinkedIn or Indeed), newest first, then "
                       "the background scorer takes them. Every check does this by itself, a few at a time; this "
                       "is the one-time catch-up. A dry run (counts only) unless --apply")
    p.add_argument("--apply", action="store_true", help="read the postings and keep their text")
    p.add_argument("--limit", type=int, default=textfetch.CAP, metavar="N",
                   help="the most postings to read (default %(default)s)")
    p.add_argument("--again", action="store_true", help="read postings tried in the past day too")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_text_fetch, read_only=True)  # read-only unless --apply (main's rule)

    p = sub.add_parser("rules", help="the title and text filters in plain words, as Settings shows them: words, "
                       "sentences, and the advanced rules it can't put in words. Read-only")
    p.add_argument("--counts", action="store_true", help="only how each list reads: how many words, sentences and "
                   "advanced rules (says nothing of what they are)")
    p.add_argument("--try", dest="try_title", metavar="TITLE", help="whether a job with this title would show, and why")
    p.add_argument("--examples", action="store_true", help="add what each rule finds in the saved jobs")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_rules, needs_config=False)

    promptcli.add_parser(sub)

    p = sub.add_parser("title-order", help="compare title matching as written with matching a title's words in any "
                       "order, on the open jobs already stored: how many roles it adds or drops, with their titles. "
                       "Read-only")
    p.add_argument("--titles", nargs="+", metavar="TITLE", help="try these titles instead of the watchlist's")
    p.add_argument("--status", action="append", choices=STATUSES, metavar="STATUS",
                   help="only jobs in this status (repeatable; default every open job)")
    p.add_argument("--skip", action="append", metavar="KEY", help="leave out jobs whose key holds this (repeatable)")
    p.add_argument("--shown", type=int, default=titleorder.SHOWN, metavar="N",
                   help=f"titles listed per group (0: all; default {titleorder.SHOWN})")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_title_order, read_only=True)

    p = sub.add_parser("posted-dates", help="find the jobs a board's first read stored as posted that day though they "
                       "were older, and read each one's true date from its board. Read-only unless --apply (writes "
                       "posting dates only: the true one, or unknown)")
    p.add_argument("--offline", action="store_true", help="only list and count them: read no board")
    p.add_argument("--apply", action="store_true", help="write the dates (take a backup first: jobwatch backup)")
    p.add_argument("--reposts", action="store_true", help="instead: the roles a later read of a searched board gave "
                   "that day's date; --apply sets them to unknown, reading no board (--save keeps the old values)")
    p.add_argument("--later",action="store_true", help="also count, by board, the roles given that day's date at a "
                   "later read (the repost rule: left as they are)")
    p.add_argument("--later-sample", type=int, default=0, metavar="N", help="read N of those from their boards (the "
                   "ones queued or acted on first) to see how old they really are; never written")
    p.add_argument("--save", type=Path, metavar="FILE", help="keep what was read, to check and then --apply --from it")
    p.add_argument("--from", dest="from_file", type=Path, metavar="FILE",
                   help="use what --save kept instead of reading the boards again")
    p.add_argument("--reread", action="append", metavar="KEY", help="with --from: read again the jobs whose key "
                   "holds this (repeatable)")
    p.add_argument("--date", action="append", metavar="KEY=DATE", help="say one affected job's date yourself, as its "
                   "posting's page shows it: YYYY-MM-DD, or unknown (repeatable)")
    p.add_argument("--check-pages", type=int, default=0, metavar="N",
                   help="check N of the proposed changes against each posting's own public page")
    p.add_argument("--skip", action="append", metavar="KEY", help="leave out jobs whose key holds this (repeatable)")
    p.add_argument("--shown", type=int, default=20, metavar="N", help="rows listed (0: all; default 20)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_posted_dates, read_only=True)

    p = sub.add_parser("link-activity", help="link the Activity rows that name no job yet to the one job each "
                       "names (company and title, when exactly one job has them)")
    p.set_defaults(func=cmd_link_activity)

    p = sub.add_parser("scored", help="fit scores made from a day on, best first, with who made each (Claude, "
                       "agy, or the on-device model as a fallback)")
    p.add_argument("--since", default="today", metavar="DAY",
                   help="from this day on: YYYY-MM-DD, today, yesterday or -N days (default: today)")
    p.add_argument("--min", type=float, default=0, metavar="SCORE", help="only scores of at least SCORE")
    p.add_argument("--by", choices=BACKENDS, default=None, help="only scores this backend made")
    p.add_argument("--resume", action="store_true",
                   help="the resume scores kept with jobs instead, newest first, with why a preferred scorer didn't")
    p.add_argument("--skip", action="append", default=None, metavar="KEY",
                   help="with --resume: don't open jobs whose key contains KEY (repeatable)")
    p.set_defaults(func=cmd_scored, read_only=True)

    p = sub.add_parser("scores", help="whether the fit scores still stand against your resume: how many were made "
                       "under an older one, and the decision to mark them stale (score again) or keep them")
    what = p.add_mutually_exclusive_group()
    what.add_argument("--stale", action="store_true",
                      help="mark scores stale, so they are scored again (by the page's background scoring, the Score "
                      "button or `score --rescore`); all of them, or with --min and --queued the ones picked")
    what.add_argument("--keep", action="store_true",
                      help="keep the scores as made: the current resume becomes their baseline, nothing is scored")
    what.add_argument("--unmark", action="store_true", help="take back the marks still waiting to be scored again")
    what.add_argument("--log", action="store_true", help="the decisions made so far")
    what.add_argument("--closed", action="store_true",
                      help="how many scores were not made because the job's posting is closed (today, this week, this "
                      "month, in all), and about what that saved")
    what.add_argument("--story-check", action="store_true",
                      help="check the gaps fit scores found against your stories, on this computer only (a dry run "
                      "unless --apply): how many jobs your stories would cover gaps for, the top 10 by change. "
                      "Scores are never changed")
    what.add_argument("--judge-gaps", action="store_true",
                      help="have a model read each gap line that trips a guardrail, so a list like \"A, B or C\" isn't "
                      "a hard gap for the one you never claim (new scores are checked as they are made)")
    what.add_argument("--show-context", action="store_true",
                      help="print exactly what the fit scorer is sent about you (scoring.context: the resume text, and "
                      "the profile facts and story digest when on), with its size in tokens and what was left out "
                      "and why; nothing is sent")
    p.add_argument("--context", choices=config.SCORE_CONTEXTS, default=None,
                   help="with --show-context: show this setting instead of the watchlist's (to see it before "
                   "switching it on)")
    what.add_argument("--recompute", action="store_true",
                      help="after shortlist-ai changes how verdicts become a number (its weights or core caps), work "
                      "each job's newest score out again from its own verdicts with the scorer in use: free, no model "
                      "call. A dry run unless --apply: how many change, by how much, and the moved ones (--limit N)")
    what.add_argument("--drift", action="store_true",
                      help="why the scores moved, read only: their spread week by week, by who scored and the "
                      "context sent, jobs scored more than once by what changed between, the mix of roles, and "
                      "what the 90+ scores rest on")
    what.add_argument("--degrees", action="store_true",
                      help="what reading the scores with your profile's degrees changes, read only: the degree "
                      "requirements counted as met, the numbers that move and those that cross --cut")
    what.add_argument("--save", metavar="FILE",
                      help="keep every job's score as read now in FILE, to compare with --since after a change")
    what.add_argument("--since", metavar="FILE",
                      help="what moved since --save: how many scores, and which crossed --cut")
    p.add_argument("--cut", type=float, default=80, metavar="SCORE",
                   help="with --degrees or --since: list the jobs that move across SCORE (default: 80)")
    p.add_argument("--years-short", action="store_true",
                   help="with --recompute: only the scores with a years line partly met, credited the share of the "
                   "years held, with no cap for them")
    p.add_argument("--missed", action="store_true",
                   help="with --degrees: also the degree lines still a gap though you hold a degree at their level")
    p.add_argument("--split", default=None, metavar="DAY",
                   help="with --drift: compare the mix of roles before and from this day (default: the first score "
                   "made with facts or stories)")
    p.add_argument("--json", action="store_true", help="with --show-context: as JSON")
    p.add_argument("keys", nargs="*", metavar="KEY", help="with --story-check: only these jobs")
    p.add_argument("--all", action="store_true", help="with --story-check --apply: every scored job")
    p.add_argument("--apply", action="store_true",
                   help="with --story-check: keep what it finds for the jobs named (or --all), for the page, `show` "
                   "and the digest; with --recompute: save the recomputed scores (or with --undo, remove them); with "
                   "--stale --by: mark them")
    p.add_argument("--undo", action="store_true",
                   help="with --recompute: remove the scores it saved, so each job shows the one it was worked out "
                   "from (a dry run unless --apply)")
    p.add_argument("--by", choices=("auto", "tags", "claude", "agy", "local"), default="auto",
                   help="with --story-check: tags (skills and words, fast), local (also a model: llm.order, else the "
                   "local one; one call per job) or auto (a model for jobs named or kept with --apply, tags for a dry "
                   "run over every job); with --stale: only "
                   "the scores this backend made (claude, agy or local), a dry run with the cost of scoring them "
                   "again unless --apply")
    p.add_argument("--min", type=float, default=None, metavar="SCORE",
                   help="with --stale: only scores of at least SCORE (and the --queued ones, with --queued)")
    p.add_argument("--queued", action="store_true", help="with --stale: the queued jobs' scores (and --min's)")
    p.add_argument("--reason", default="", metavar="WHY", help="with --stale or --keep: why, for the log")
    p.add_argument("--limit", type=int, default=None, metavar="N",
                   help="with --log: the newest N (default: 20); with --recompute or --degrees: list the N biggest "
                   "changes (default: all)")
    p.set_defaults(func=cmd_scores)

    p = sub.add_parser("activity", help="what the page and the schedule did (board checks, mail read, scores, "
                       "failures), as the page's Activity lists it")
    p.add_argument("--since", default=None, metavar="DAY",
                   help="from this day on: YYYY-MM-DD, today, yesterday or -N days")
    p.add_argument("--kind", default="", help="only this kind, or kinds (score,mail,boards...)")
    p.add_argument("--notable", action="store_true", help="only what the page alerts about")
    p.add_argument("--match", action="append", default=[], metavar="REGEX",
                   help="only entries whose text matches (case-insensitive; with --details, their detail lines "
                   "too); repeat for any of several: --match 'automatic|auto-read' --match failed")
    p.add_argument("--limit", type=int, default=50, metavar="N",
                   help="the newest N, after --since, --kind and --match (default: 50)")
    p.add_argument("--details", action="store_true", help="each one's detail lines too")
    p.add_argument("--width", type=int, default=0, metavar="N",
                   help="cut each line to N characters, ending in … (default: 0, no cutting)")
    p.add_argument("--count", action="store_true",
                   help="only how many entries match (all of them, whatever --limit says)")
    p.set_defaults(func=cmd_activity, read_only=True)

    p = sub.add_parser("doctor", help="why a draft failed, in one screen: the UI log's errors by root cause and its "
                       "draft requests with their times, the local model server (a tiny completion: cold or warm), "
                       "its launchd job, the scoring chain, and a likely cause")
    p.add_argument("--since", default="", metavar="WHEN",
                   help="only the log from then on: today, or a time ago such as 30m, 1h, 2d (default: all of it)")
    p.add_argument("--drafts", type=int, default=10, metavar="N",
                   help="the last N draft requests, slowest first (default: 10)")
    p.add_argument("--log", type=Path, default=None, metavar="FILE",
                   help="the UI log to read (default: ~/Library/Logs/jobwatch-ui.log)")
    p.add_argument("--no-probe", action="store_true",
                   help="don't ask the local model for a completion (the probe loads it if it is idle)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_doctor, read_only=True)

    p = sub.add_parser("show", help="a job's full posting text")
    p.add_argument("key", help="job key, its posting id, or its company")
    p.add_argument("--posting", nargs="?", const="-", metavar="FILE",
                   help="only the posting text, without the tracking lines; with FILE, save it there")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("mark", help="record that you queued, applied to or skipped jobs, or how an application "
                       "is going (screening, interviewing, offer, rejected, withdrawn, closed: the company took the "
                       "posting down); without a status, each job "
                       "keeps its own and only the rest changes")
    p.add_argument("what", nargs="+", metavar="[STATUS] KEY", help="the job: its key, its posting id, or its "
                   "company when that names one job (the one you queued or applied to there); and the status, "
                   f"before or after it: {', '.join(STATUSES)}")
    _tracking(p)
    p.add_argument("--final", action="store_true", help="the next step's round is the last of the process: "
                   "'Round 3 of 3 · final' (the round --next sets; for another round, `jobwatch rounds KEY --edit ID "
                   "--final`)")
    p.add_argument("--no-final", action="store_true", help="the next step's round is not the last after all")
    p.add_argument("--url", metavar="LINK", help="the link for a job you added by hand: its posting, or the "
                   "company's careers site once the posting is gone. For a job from LinkedIn or Indeed, the "
                   "company's own posting (a Zoho Recruit page, a supported board): jobwatch reads it, and its "
                   "text and pay replace what LinkedIn showed; the LinkedIn link stays as the second")
    p.add_argument("--text", type=Path, metavar="FILE", help="the posting's text for a job you added by hand (found "
                   "later, or from a copy once the posting is gone), to score and prep it (- reads stdin)")
    p.add_argument("--title", metavar="TITLE", help="your own title for one job (a candidacy moved to another role "
                   "during the process): shown everywhere in place of the posting's, which shows as \"posted as\", and "
                   "kept through later reads of the posting; \"\" goes back to the posting's")
    p.add_argument("--attach", type=Path, action="append", metavar="FILE",
                   help="keep a copy of what you sent (the resume, a cover letter); repeat for more")
    p.add_argument("--company", metavar="NAME", help="instead of one job, every job at this company (its name, or "
                   "the one it matches), whatever its status: `mark skipped --company Initech`. Jobs you applied to "
                   "(applied or any later stage) are left alone unless --include-active; the keys changed are "
                   "printed")
    p.add_argument("--only-status", action="append", choices=STATUSES, metavar="STATUS",
                   help="with --company: only the jobs now in this status (repeatable)")
    p.add_argument("--include-active", action="store_true", help="with --company: change the jobs you applied to "
                   "(applied, screening, interviewing, offer, rejected, withdrawn, closed) too")
    p.add_argument("--dry-run", action="store_true", help="with --company: show what would change, and change "
                   "nothing")
    p.set_defaults(func=cmd_mark)

    p = sub.add_parser("add", help="add a job found elsewhere (LinkedIn, a referral, a recruiter): `add <link>` "
                       "reads the posting from Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Google "
                       "Careers, amazon.jobs, Oracle Recruiting Cloud, SmartRecruiters, Avature, iCIMS, Jobvite, "
                       "Taleo, Zoho Recruit or "
                       "a careers site's job page; "
                       "`add <company> "
                       "<title>` for anything else, a LinkedIn link included (--url; LinkedIn's robots.txt doesn't "
                       "allow reading it, so jobwatch looks for the job on the company's own board). "
                       "--status queued to consider it, --status new to just track it as a fresh find (it shows in the "
                       "digest and Today, to judge later), else it's an application")
    p.add_argument("job", nargs="+", metavar="LINK | COMPANY TITLE")
    p.add_argument("--url", help="link to the posting, with a company and title")
    p.add_argument("--company", help="with a link: the company's name, when the board doesn't give it (Workday)")
    p.add_argument("--text", type=Path, metavar="FILE", help="the posting's text, to score it (- reads stdin)")
    p.add_argument("--status", choices=("new", "queued", *STAGES), default="applied",
                   help="default applied; new: a fresh find, as a board fetch would add it, no applied date")
    p.add_argument("--location")
    _tracking(p)
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("alerts", help="track the jobs in job-alert emails (LinkedIn, Built In, Indeed and others): "
                       "each is looked for on the company's own board and goes into the digest like any other new "
                       "job. Pages are read only where robots.txt allows; jobwatch never asks for your mail "
                       "password", description="Track the jobs in job-alert emails. Give saved emails (.eml), an "
                       "mbox export, a folder of them, or - to read one email (or an mbox) from stdin. Each job "
                       "whose title, place and pay pass your filters is looked for on the company's own board "
                       "(a link to a supported board is read from there); job sites' pages are read only when "
                       "their robots.txt allows (LinkedIn's and Indeed's don't, so the email's details are used). "
                       "Jobs already tracked are left alone. --imap reads the last few days' alerts from the "
                       "mailbox set in alerts.imap (off unless set; the password comes from an environment variable "
                       "or the macOS keychain, never the watchlist).")
    p.add_argument("emails", nargs="*", metavar="FILE | FOLDER | -", help=".eml or .mbox files, folders of them, "
                   "or - for stdin")
    p.add_argument("--imap", action="store_true", help="also read the last few days' alerts from the mailbox set in "
                   "alerts.imap (read-only: nothing is marked read, moved or deleted)")
    p.add_argument("--days", type=int, default=0, metavar="N", help="with --imap: read the last N days' alerts "
                   "instead of alerts.imap.days (to catch up after a gap, or when a sender's mail moved folders)")
    p.add_argument("--sender", action="append", metavar="ADDRESS | DOMAIN", help="with --imap: read only alerts "
                   "from this sender (repeatable) instead of alerts.imap.senders")
    p.add_argument("--install", action="store_true", help="read the mailbox daily at 9:15 through launchd (macOS): "
                   "the last 7 days (or --days) of alerts from builtin.com (or --sender), so mail that skips the "
                   "Inbox is still taken even when the page isn't running")
    p.add_argument("--uninstall", action="store_true", help="stop the daily read and remove it")
    p.add_argument("--backfill", action="store_true", help="instead of reading emails, look again on the company's "
                   "own board for the jobs tracked from alerts with no posting text, and fill in the ones found "
                   "(every check does this too, for a few jobs a day)")
    p.add_argument("--limit", type=int, default=alerts.BACKFILL_CAP, metavar="N",
                   help="with --backfill: the most jobs to look for (default %(default)s)")
    p.add_argument("--again", action="store_true", help="with --backfill: look for jobs tried in the past day too "
                   "(after a fix, or once a board's been added)")
    p.add_argument("--dry-run", action="store_true", help="show what would be tracked, and record nothing")
    p.add_argument("--no-follow", action="store_true", help="read no links: track each job as the email has it")
    p.add_argument("--all", action="store_true", help="list every new job, also the ones your filters leave out")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_alerts)

    p = sub.add_parser("import-list", help="take in a LinkedIn, Indeed or Ladders job list you had open (\"Jobs based "
                       "on your preferences\", \"Jobs for you\", \"Recommended Jobs\", a search): how many jobwatch "
                       "already tracked (its coverage, per site), and the rest tracked from the company's own board. "
                       "jobwatch never fetches linkedin.com, indeed.com or theladders.com",
                       description="Take in the jobs on a LinkedIn, Indeed or Ladders job list page, read in your own "
                       "browser "
                       "by the extractor (`--script` prints it; the extension's Read the jobs on this list button "
                       "runs it too): "
                       "JSON records {source, id, title, company, location, pay, posted}. Each job already tracked "
                       "(its link on the site, or its company and title) is counted; each new one is looked for on "
                       "the company's own board and tracked from there as new, whatever your filters say (they "
                       "decide what Today shows); one not found there is tracked from the list's text and listed as "
                       "couldn't place. A Ladders job's page there is only a reference, kept in a note: apply on the "
                       "company's own site, never through Ladders. Each company counts toward `jobwatch suggest`. "
                       "Every run is kept, for --history.")
    p.add_argument("file", nargs="?", metavar="FILE | -", help="the extractor's JSON, or - for stdin")
    p.add_argument("--script", action="store_true", help="print the extractor (JavaScript) to run on the list's page")
    p.add_argument("--history", action="store_true", help="each run's counts and coverage per site, and the trend")
    p.add_argument("--source", metavar="SITE", help="with --history or --unplaced: only this site's (linkedin, "
                   "indeed, ladders)")
    p.add_argument("--unplaced", action="store_true", help="instead of importing, list the jobs the imports tracked "
                   "from the list's text alone (not found on the company's board), newest first: company, title, "
                   "place, site, key and why (no board found under its name, or not on its board)")
    p.add_argument("--since", metavar="DAY", help="with --unplaced: only jobs first seen on or after this day "
                   "(YYYY-MM-DD, today, yesterday or -N days)")
    p.add_argument("--dry-run", action="store_true", help="show what would be tracked, and record nothing")
    p.add_argument("--no-follow", action="store_true", help="look for no boards: track each new job as listed")
    p.add_argument("--applications-text", action="store_true", help="the file is the visible text of MyGreenhouse's "
                   "Applications page (a browser tool's page-text read), not the extractor's JSON records")
    p.add_argument("--add-applications", action="store_true", help="for MyGreenhouse's Applications page: track the "
                   "applications jobwatch is missing as applied (the day worked out from the page's \"Last week\" "
                   "and so on, said to be approximate in the note); without it the page is only reported on")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_import_list, needs_config=False)

    p = sub.add_parser("inbox", help="status updates from application emails (confirmations, rejections, interview "
                       "invitations, assignments, offers): proposes each application's new status and note; records "
                       "only what you confirm", description="Read emails about your applications and propose what "
                       "changes: the new status (only ever forward), a dated note quoting the decisive phrase, and "
                       "the next step. Give saved emails (.eml), an mbox export, a folder of them, or - to read one "
                       "email (or an mbox) from stdin. Each is matched to an application by its sender, company, "
                       "req id and title; the ones that match none are listed so you can add the application. "
                       "A model reads each of those emails too (llm.order, else chat.backend; with no model the "
                       "patterns stand alone). Nothing is recorded unless you give --apply (asks about each "
                       "proposal) or --yes (only where the model and the patterns agree).")
    p.add_argument("emails", nargs="*", metavar="FILE | FOLDER | -", help=".eml or .mbox files, folders of them, "
                   "or - for stdin")
    p.add_argument("--apply", action="store_true", help="ask y/n about each proposal and record the ones you accept")
    p.add_argument("--yes", action="store_true", help="record the proposals without asking, but only a status the "
                   "model and the patterns agree on (a note alone too); any other waits for --apply")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("suggest", help="companies to watch: those whose jobs came in from alerts, `add` or HN "
                       "posts while their board isn't on the watchlist, most matching jobs first, with the board to "
                       "add",
                       description="Companies to watch. Each job from a job-alert email, `jobwatch add` or a post "
                       "in HN's Who is hiring thread (one that passes your filters) whose company's board isn't on "
                       "the watchlist is noted; the companies with the most jobs that pass your filters (recent "
                       "ones counting more) are listed with their board: the one a job was found on or its HN post "
                       "links to, or one found under the company's name the way `find` looks (once per company, "
                       "kept). --add puts a board on the watchlist (the file is rewritten, the old one kept as "
                       ".bak); --dismiss stops suggesting a company; --rescan notes the HN posts already kept first "
                       "(after changing your filters, or for posts fetched before they were noted).")
    p.add_argument("--add", action="append", metavar="COMPANY", help="watch this company's board (its name as "
                   "listed, or the board's entry); repeatable")
    p.add_argument("--dismiss", action="append", metavar="COMPANY", help="don't suggest this company again; "
                   "repeatable")
    p.add_argument("--limit", type=int, default=None, metavar="N",
                   help="list N (default: suggestions.limit in the watchlist, 10 unless set; 0: all)")
    p.add_argument("--no-lookup", action="store_true", help="look for no boards: list what's known")
    p.add_argument("--rescan", action="store_true", help="first note the companies of the HN posts already kept "
                   "that pass your filters (still open; nothing is read from the web)")
    p.add_argument("--preview-auto", action="store_true", help="what suggestions.auto_watch would watch, by where "
                   "each board stands, and the agencies and colleges it leaves out; nothing is added or looked up")
    p.add_argument("--min-jobs", type=int, default=None, metavar="N", help="with --preview-auto: as if "
                   "suggestions.min_jobs were N (1: any matching job)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_suggest)

    vcgapcli.add_parser(sub)
    limitcli.add_parser(sub)

    p = sub.add_parser("offices", help="companies with an office near you: their jobs elsewhere pass your place "
                       "filter, to ask the recruiter about working from that office",
                       description="Companies that have posted jobs in your places (the location filter's places "
                       "that aren't remote) have an office there. Counted ones (filters.nearby_offices) get their "
                       "jobs anywhere past the place filter, with a warning on the queue to ask the recruiter in the "
                       "phone screen about working from that office. Lists the ones found and not counted yet; --add "
                       "counts one (the file is rewritten, the old one kept as .bak).")
    p.add_argument("--add", action="append", metavar="COMPANY", help="count this company; repeatable")
    p.add_argument("--add-all", action="store_true", help="count every company listed")
    p.add_argument("--drop", action="append", metavar="COMPANY", help="stop counting this company; repeatable")
    p.add_argument("--known", action="append", metavar="COMPANY", help="count a company you know has a tech office "
                   "near you, and don't doubt it for having no tech job seen there; repeatable")
    p.add_argument("--remote-offers", action="store_true", help="the open jobs outside your places that pass "
                   "because the posting offers remote by arrangement (\"unless designated remote\")")
    p.add_argument("--jobs", metavar="COMPANY", help="the jobs this company has posted in your places, open or "
                   "closed (counted or not)")
    p.add_argument("--find-boards", nargs="*", metavar="COMPANY", help="look for the board of each counted company "
                   "with none watched (or of those named), check that it's theirs, and watch it; say what was found "
                   "or why not")
    p.add_argument("--link", metavar="URL", help="with --find-boards COMPANY: a careers page of theirs you know, "
                   "tried first and checked like any other")
    p.add_argument("--dry-run", action="store_true", help="with --find-boards: report only, watch nothing")
    p.add_argument("--again", action="store_true", help="with --find-boards: look again for companies looked for "
                   "before")
    p.add_argument("--boards", action="store_true", help="what the last look for boards found, the companies "
                   "without one grouped by careers system")
    p.add_argument("--no-find", action="store_true", help="with --add, --add-all or --known: don't look for the "
                   "newly counted companies' boards")
    p.add_argument("--fetch", action="store_true", help="read the counted companies' boards not read yet and say how "
                   "many roles pass your filters and wait for a fit score; scores nothing")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_offices)

    p = sub.add_parser("applications", aliases=["apps"],help="where each application stands, follow-ups first")
    p.add_argument("--due", action="store_true", help="only applications to follow up on now")
    p.add_argument("--cold", action="store_true",
                   help="the cold applications (applied, no recruiter call or round on record), with how many would "
                   "be under Your move without that rule; changes nothing")
    p.add_argument("--status", action="append", default=[], choices=STAGES, metavar="STATUS",
                   help="one line each for the applications at this status (" + ", ".join(STAGES) + "), newest "
                   "first; repeat for any of several: --status rejected --status withdrawn")
    p.add_argument("--reached", choices=["interview"], default=None,
                   help="only those with evidence of getting to an interview stage (screening, interviewing, a "
                   "round done or scheduled, or notes that say one was held), each with the evidence; alone it "
                   "looks at the ended ones: rejected, withdrawn, closed")
    p.add_argument("--stage", choices=[*ROUNDS, reached.OTHER, reached.UNKNOWN, reached.NONE], default=None,
                   help="only those whose furthest stage is this round kind (recruiter_screen, coding_assessment, "
                   "hiring_manager, technical...), other (a round of no kind), unknown (evidence, but no round "
                   "held) or none (nothing recorded); like --reached, alone it looks at the ended ones")
    p.add_argument("--width", type=int, default=0, metavar="N",
                   help="with --status or --reached: cut each line to N characters, ending in … (default: 0, no "
                   "cutting)")
    p.add_argument("--count", action="store_true", help="with --status or --reached: only how many")
    p.add_argument("--skip", action="append", metavar="KEY", help="with --coverage: never open a job whose key "
                   "contains this (repeat for several)")
    p.add_argument("--by-stage", action="store_true",
                   help="with --status, --reached or --stage: how many are at each furthest stage, not the lines")
    p.add_argument("--coverage", action="store_true", help="counts only, no names: how many have a fit score, a "
                   "resume score and a keyword pass, the medians, how many lack each, and days to rejection (narrow it "
                   "with --status and --stage)")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_applications, read_only=True)

    p = sub.add_parser("calendar", help="your follow-up days and interviews as an iCalendar (.ics) file to import "
                       "into a calendar app; `jobwatch ui` serves the same feed to subscribe to")
    p.add_argument("-o", "--out", type=Path, help="write the file here (default: print it)")
    p.set_defaults(func=cmd_calendar, read_only=True)

    p = sub.add_parser("quiet", help="applications with no news for a few weeks (see `quiet:` in the watchlist), "
                       "and what to do next: a check-in, or mark it closed. Changes nothing")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_quiet)

    p = sub.add_parser("portals", help="the weekly check for a rejection no email announced: the applications still "
                       "open, by the applicant portal that holds each (Workday, Greenhouse, iCIMS...), with its link, "
                       "the posting id the portal shows, the day applied and what to look for. Reads only what "
                       "jobwatch keeps: no sign-in, no network, changes nothing",
                       description="Some companies close an application in their portal and never write: a Workday "
                       "candidate home shows \"Process Completed\" under Inactive, MyGreenhouse a status of not "
                       "selected. Open each portal's link, find the applications listed under it, and for one that is "
                       "closed run the `jobwatch mark rejected` line printed at the end. Applications you snoozed "
                       "are left out unless you give --all; cold and quiet ones are in, marked quiet.")
    p.add_argument("--company", metavar="NAME", help="only the applications at this company (any spelling)")
    p.add_argument("--all", action="store_true", help="snoozed applications too")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.set_defaults(func=cmd_portals, read_only=True)

    p = sub.add_parser("knockouts", help="the queued and Today's jobs whose posting states a must-have your own files "
                       "say you'd answer No to (years managing people, a tool you have 0 years of, a clearance), "
                       "with the posting's words: they are left out of the digest, Today's picks and Apply next. "
                       "Reads only, unless --keep or --flag",
                       description="What counts and where your answers come from: see knockout.py (the answers "
                       "file's experience_years, leadership, screening and work_authorization; the profile's roles "
                       "and degrees; guardrails a fit score's unmet must-haves trip too). Your files saying nothing "
                       "is never a No.")
    p.add_argument("--keep", nargs="+", metavar="KEY", help="apply anyway: keep these jobs in the picks for good")
    p.add_argument("--flag", nargs="+", metavar="KEY", help="take back --keep: flag these jobs again")
    p.add_argument("--counts", action="store_true", help="only how many are flagged, by kind")
    p.add_argument("--applied", action="store_true", help="also the postings you applied to: what it would have said")
    p.add_argument("--location", action="store_true", help="this run, also check the place, as knockouts.location: "
                   "on does")
    p.add_argument("--skip", action="append", default=[], metavar="KEY", help="leave this job out (a key or its "
                   "ending)")
    p.add_argument("--judge", action="store_true", help="have a model read the requirement lines whose people-"
                   "management ask the fit scorer's reading calls optional (managejudge.py), and keep its answers")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_knockouts)

    p = sub.add_parser("musthaves", help="how many stored fit scores read a posting's requirements as optional (no "
                       "must-have at all) and how many of those cleared a people-management ask: counts only. Reads "
                       "only: no model, changes nothing")
    p.add_argument("--key", default=None, help="one job instead: its must-haves, the reading's people-management asks "
                   "and the lines in dispute")
    p.add_argument("--status", action="append", default=None, metavar="STATUS",
                   help="only jobs in this status (repeatable: queued, new, ...)")
    p.set_defaults(func=cmd_musthaves, read_only=True)

    p = sub.add_parser("rejections", help="every application by how it ended (rejected with no screen or interview, "
                       "rejected after one, in process, still open): days to the rejection, applicant system, "
                       "referral or not, where found, level, kind of work, posted pay against your target, remote, "
                       "the posting's age, cover letter, the ATS keyword check of the resume kept with it and the "
                       "stored fit and resume scores, with what the rejected-unseen ones have in common. Reads only "
                       "what jobwatch keeps: no network, no model, changes nothing",
                       description="To test a hunch such as \"most of my rejections were an ATS filter\". The summary "
                       "compares the applications rejected with no screen or interview against the ones that "
                       "reached a person, measure by measure: how many have it, its median and spread, and of each "
                       "kind (system, channel, level...) how many reached a person. The day rejected is the day it "
                       "was marked unless --facts gives the mail's. A package's form answers are never opened.")
    p.add_argument("--all", action="store_true", help="list every application, not only the rejected ones")
    p.add_argument("--csv", type=Path, metavar="FILE", help="also write one row per application to this CSV file")
    p.add_argument("--html", type=Path, metavar="FILE",
                   help="also write a page of charts (each measure by group, days to a rejection, each kind's share "
                        "that reached a person) to this file, to open in a browser")
    p.add_argument("--facts", type=Path, metavar="FILE",
                   help="YAML of what the mails say, by job key: applied and rejected (a day or a time), channel "
                        "(referral, recruiter or cold)")
    p.add_argument("--years", type=int, help="your years of experience, to flag postings that ask more (default: "
                                             "pay.years in the watchlist)")
    p.add_argument("--skip", action="append", default=[], metavar="KEY",
                   help="an application whose package folder is left closed (no resume, letter or score read); "
                        "repeat for more")
    p.add_argument("--no-ats", action="store_true", help="leave out the keyword check (quicker)")
    p.add_argument("--scorer", metavar="NAME", help="compare only the resume scores this scorer made (as the "
                                                    "summary's \"by scorer\" line names it), not a mix of models")
    p.add_argument("--unscored", action="store_true",
                   help="only print the keys of the applications rejected unseen or that reached a person whose "
                        "built resume has no resume score yet, one a line: give them to `jobwatch resume-score "
                        "--missing` to compare like with like")
    p.add_argument("--no-versions", action="store_true",
                   help="don't ask resume-kit whose headline and summary each resume carried")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_rejections, read_only=True)

    p = sub.add_parser("insights", help="numbers, trends and comparisons from your own applications, as the page's "
                       "Insights tab shows them: applied, heard back, reached a person, rejected unseen, the funnel, "
                       "month by month, and what reached a person more or less often. Works on this computer only",
                       description="The page's Insights tab as text (or JSON). A difference is called out only when "
                       "it holds after allowing for every comparison made; days to a rejection leave out days on "
                       "which many rejections were marked at once.")
    p.add_argument("--from", dest="start", metavar="DAY", default="", help="only applications applied on or after "
                                                                           "this day (YYYY-MM-DD)")
    p.add_argument("--to", dest="end", metavar="DAY", default="", help="... and on or before this day")
    p.add_argument("--scorer", default="", help="whose resume scores to compare (default: the one that scored most)")
    p.add_argument("--check", action="store_true",
                   help="first work out the keyword checks not done yet (on this computer: the resume sent against "
                        "the posting's keywords) and keep them for the page")
    p.add_argument("--skip", action="append", default=[], metavar="KEY",
                   help="an application whose package folder is left closed (no resume, letter or answers read); "
                        "repeat for more")
    p.add_argument("--facts", type=Path, metavar="FILE",
                   help="YAML of what the mails say, by job key (see `jobwatch rejections --help`)")
    p.add_argument("--csv", type=Path, metavar="FILE", help="also write one row per application to this CSV file")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_insights, read_only=True)

    p = sub.add_parser("backup", help="a dated copy of the database, what you sent with each application and the "
                                      "watchlist, in a synced drive's folder (Google Drive, Dropbox, OneDrive)")
    p.add_argument("--dest", type=Path, help="the folder (default: <drive>/Backups/jobwatch/<this computer>)")
    p.add_argument("--also", type=Path, action="append", default=[], metavar="PATH",
                   help="another file or folder to keep in the archive, such as one a private repo ignores; repeat it "
                        "for more, and give it with --install so the daily job keeps it too")
    p.add_argument("--keep", type=int, default=backup.KEEP,
                   help=f"archives to keep, newest first (default {backup.KEEP})")
    p.add_argument("--list", action="store_true", help="say what would go in and what's there, writing nothing")
    p.add_argument("--verify", action="store_true",
                   help="unpack the newest archive somewhere temporary, as a restore would, and open what's in it")
    p.add_argument("--install", action="store_true", help="back up now, and then daily through launchd (macOS)")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("notes", help="a job's note and the notes `mark --note` replaced; --undo brings the last one "
                       "back, --reword changes one passage, and --from-backup reads a note out of a backup (--restore "
                       "writes it back)")
    p.add_argument("keys", nargs="+", metavar="KEY", help="the jobs: key, posting id, or company when it names one")
    p.add_argument("--undo", action="store_true", help="bring back the note the last replacement dropped (the note "
                   "there now takes its place in the history, so undoing again goes back)")
    p.add_argument("--reword", metavar="OLD", help="change one passage of the note, with --to: OLD has to be in it "
                   "exactly once, every other character stays, and --undo brings the note back as it was")
    p.add_argument("--to", metavar="NEW", help="with --reword: what the passage should say")
    p.add_argument("--from-backup", metavar="ARCHIVE", help="read these jobs' notes from a backup archive (a file, or "
                   "the day it was made, YYYY-MM-DD, in --dest) without touching the database, and show them next "
                   "to the notes now")
    p.add_argument("--restore", action="store_true", help="with --from-backup: write the archived note back, "
                   "followed by the note now, so nothing newer is lost (the one replaced goes to the history)")
    p.add_argument("--dry-run", action="store_true",
                   help="with --restore or --reword: show what would change, and change nothing")
    p.add_argument("--dest", type=Path, help="with a day for --from-backup: the backup folder (default: as `backup`)")
    p.set_defaults(func=cmd_notes)

    p = sub.add_parser("rounds", help="an application's interview rounds: the done ones, the next one and what isn't "
                       "scheduled yet; add, edit, finish or delete one; --backfill, when you ask, proposes done rounds "
                       "from the History lines in your notes",
                       description="Rounds are written when `mark --next` (with --round) sets or moves the next step: "
                       "once its time has passed and the step is replaced, the round is done. Add one that "
                       "happened or is booked with --add. --backfill reads the dated History lines of every "
                       "application for rounds that were held and only proposes them (a dry run); --apply "
                       "--only KEY... writes the ones for those applications, marked as inferred. A round already "
                       "recorded on another application at the same company isn't proposed; one that only may be "
                       "counted already says why, and is written only with --unsure.")
    kinds = [*ROUNDS, "other"]
    p.add_argument("keys", nargs="*", metavar="KEY",
                   help="the application: key, posting id, or company when it names one")
    p.add_argument("--add", choices=kinds, metavar="KIND", help=f"add a round ({', '.join(kinds)}; coding_assessment: "
                   "a take-home or timed online coding test; other: an interview or call that says no more); "
                   "with --date today or earlier it is done")
    p.add_argument("--edit", type=int, metavar="ID", help="change round ID with --kind, --date, --time and the rest")
    p.add_argument("--done", nargs="?", const="", metavar="ID", help="mark round ID done, with --outcome; "
                   "without an ID, with --add: the round already happened")
    p.add_argument("--delete", type=int, metavar="ID", help="delete round ID")
    p.add_argument("--kind", choices=kinds, metavar="KIND", help="with --edit: the round's kind")
    p.add_argument("--date", metavar="DAY", help="the day: YYYY-MM-DD, today, tomorrow, yesterday, +N or -N days")
    p.add_argument("--time", metavar="TIME", help="when it starts: 14:30 or 2:30 PM")
    p.add_argument("--length", metavar="TIME", help="how long, e.g. 45m, 1h")
    p.add_argument("--with", dest="who", metavar="PEOPLE", help="who you met or will meet")
    p.add_argument("--profile", dest="people_links", action="append", metavar="NAME=URL", help="keep the "
                   "linkedin.com/in/ link of someone you are meeting at this company, so their name on the card opens "
                   "it; they are not made a contact or suggested for a referral. NAME= forgets it; repeatable")
    p.add_argument("--invite", metavar="TEXT", help="an invite's text (- reads it from standard input), read for what "
                   "each person on the rounds does (recruiter, hiring manager...); the text isn't kept")
    p.add_argument("--mode", metavar="WHERE", help="Teams, Zoom, Phone, Onsite...")
    p.add_argument("--outcome", metavar="TEXT", help="how it went, in a few words")
    p.add_argument("--note", metavar="TEXT", help="what you want to remember about it")
    p.add_argument("--final", action="store_true", help="with --add or --edit: this is the last round of the process, "
                   "so the application says 'Round 3 of 3 · final' and not 'of ?'")
    p.add_argument("--no-final", action="store_true", help="with --edit: it is not the last round after all")
    p.add_argument("--backfill", action="store_true", help="propose done rounds from the dated History lines of "
                   "every application (or those in --only): a dry run unless --apply")
    p.add_argument("--recheck", action="store_true", help="list the rounds written from your notes that the notes no "
                   "longer read as saying, and the ones that look counted on two applications at one company "
                   "(read-only)")
    p.add_argument("--all", dest="all_written", action="store_true", help="with --recheck: every round written from "
                   "your notes, to look through")
    p.add_argument("--only", nargs="+", metavar="KEY", help="with --backfill or --recheck: just these applications")
    p.add_argument("--apply", action="store_true", help="with --backfill and --only: write the proposals")
    p.add_argument("--dry-run", action="store_true", help="with --backfill: write nothing (the default without "
                   "--apply)")
    p.add_argument("--unsure", action="store_true", help="with --backfill --apply: also write the rounds that may be "
                   "counted already")
    p.set_defaults(func=cmd_rounds)

    p = sub.add_parser("notify-closed", help="one macOS popup summing up the postings of your applications and queued "
                       "jobs that were taken down since the last one (the Closed postings strip on Applications "
                       "keeps them until you dismiss them)",
                       description="Checks the open applications' and queued jobs' postings (a posting checked in the "
                       "last 12 hours isn't checked again), then pops up one notification: 'jobwatch: N postings "
                       "closed' and up to 3 'Company: Title' lines, applications first. Only notices not told before "
                       "are told, once, and only after the posting was found closed twice (a blip, a maintenance "
                   "page or a redirect home never counts) and once more just before the popup. --install runs it "
                   "daily at 9:00 through launchd (macOS).")
    p.add_argument("--dry-run", action="store_true", help="print what the popup would say; check nothing, tell no one")
    p.add_argument("--test", action="store_true", help="pop up a sample notification")
    p.add_argument("--really-notify", action="store_true", help=REALLY_HELP)
    p.add_argument("--install", action="store_true", help="run it daily at 9:00 through launchd (macOS)")
    p.add_argument("--uninstall", action="store_true", help="stop the daily job and remove it")
    p.add_argument("--recheck", action="store_true",
                   help="look again at every job marked closed now: keep the mark only where the posting is "
                   "positively closed; reopen the rest (open, or couldn't be told: maintenance, an outage)")
    p.add_argument("--clear", "--dismiss", dest="clear", action="store_true",
                   help="clear every closed-posting notice, as the page's 'Got it, all' does: it only hides the "
                   "notices; no application or job is removed or changed")
    p.set_defaults(func=cmd_notify_closed)

    p = sub.add_parser("snooze", help="push an application's follow-up out, keeping its stage; noted in its history")
    p.add_argument("keys", nargs="+", metavar="KEY", help="the application: its key, posting id or company")
    p.add_argument("--days", type=int, default=7, help="days from today (default 7)")
    p.set_defaults(func=cmd_snooze)

    p = sub.add_parser("reminders", help="follow-ups in Apple Reminders (follow_ups: reminders in the watchlist)")
    p.add_argument("action", choices=["sync"], help="sync: make Reminders match every follow-up day now "
                   "(creates, moves and completes jobwatch's own reminders only; safe to repeat)")
    p.add_argument("--dry-run", action="store_true",
                   help="only read Reminders, and list what a sync would create, update and delete")
    p.add_argument("--really-notify", action="store_true", help=REALLY_HELP)
    p.set_defaults(func=cmd_reminders)

    p = sub.add_parser("unmark-copy", help="take the copy mark off the state file: for a copy put back as the real "
                       "file (jobwatch's own copies are marked, and show no notification or reminder)")
    p.set_defaults(func=cmd_unmark_copy)

    p = sub.add_parser("attach", help="keep what you sent with an application: the resume, a cover letter, the "
                                      "form's answers (copies, so later edits don't change them)")
    p.add_argument("key")
    p.add_argument("files", nargs="*", type=Path)
    p.add_argument("--kind", choices=["resume", "letter", "other"], help="default: guessed from the file name")
    p.add_argument("--answers", type=Path, metavar="FILE",
                   help="YAML or JSON: question: answer pairs; replaces the answers already kept, so include them all")
    p.add_argument("--message", type=Path, metavar="FILE", help="a cover letter or message you pasted in, as text")
    p.add_argument("--remove", action="append", metavar="NAME",
                   help="take this file, by the name it is kept under, out of the package (repeat for more); it is "
                        "moved to the package's .removed folder, not deleted")
    p.set_defaults(func=cmd_attach)

    p = sub.add_parser("package", help="what you sent with an application")
    p.add_argument("key")
    p.set_defaults(func=cmd_package)

    p = sub.add_parser("ask", help="ask about today's jobs and your applications, or one job (--job), with the "
                                   "model set in scoring.backend")
    p.add_argument("question", nargs="*")
    p.add_argument("--job", metavar="KEY", help="ask about this job (its key, or the end of it)")
    p.add_argument("--mock", action="store_true", help="with --job: a mock interview, one question at a time from "
                   "its prep sheet, with feedback and a tightened answer you can save to the sheet")
    p.add_argument("--story", action="store_true", help="with --job: find a story for one of its prep sheet's gaps "
                   "(or the words given): the model asks, you answer, and you save the story it writes up")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("prep", help="a prep sheet for a recruiter call or interview: their asks next to your "
                                    "resume lines, gaps to be honest about, what you sent, questions to expect")
    p.add_argument("key")
    p.add_argument("--format", choices=["md", "html"], default="md",
                   help="html is a standalone page that prints on Letter paper")
    p.add_argument("--open", action="store_true", help="write the HTML page (to -o, or a temp file) and open it "
                                                       "in the browser; with --rehearse, open that page even when "
                                                       "not run at a terminal")
    p.add_argument("--draft", action="store_true", help="also draft likely questions for this role, with answer "
                   "outlines from your stories and resume only, with the chat's model (slow; kept for next time)")
    p.add_argument("--questions", action="store_true", help="also have the chat's model write questions for this "
                   "role from the posting's asks (no resume or stories are sent; kept for next time)")
    p.add_argument("--ranked", action="store_true", help="also have the local model (never Claude: nothing "
                   "leaves this computer) write likely questions, technical, behavioral and why-us, ranked most "
                   "likely first for this stage; from the posting's asks only, kept for next time")
    p.add_argument("--rehearse", action="store_true", help="with --ranked (implied): instead of the sheet, write "
                   "a rehearsal page from the ranked questions (to -o, or a temp file) and open it when run at a "
                   "terminal; each answer side is your closest resume line, never written by a model")
    p.add_argument("--no-open", action="store_true", help="with --rehearse or --cues: write the page without "
                   "opening it (it is opened only when run at a terminal, unless --open forces it)")
    p.add_argument("--cues", action="store_true", help="instead of the sheet, write a one-page, large-print cue "
                   "sheet to keep by your notebook: each likely question, one cue word to write down, and the "
                   "label of your story to tell (matched from your story file by rules, no model, nothing leaves "
                   "this computer). HTML to -o (default cues-<job>.html) and a PDF beside it when Chrome, "
                   "Chromium or Edge is found; exits 1 when it can't fit one page at 12 pt. Combine with "
                   "--ranked for the local model's questions")
    p.add_argument("--ui", default=rehearse.UI, metavar="URL", help=f"with --rehearse: `jobwatch ui`'s address, which "
                   f"the page's mic sends recordings to (default {rehearse.UI})")
    p.add_argument("-o", "--out", type=Path)
    p.add_argument("--drill", type=Path, metavar="OUT.mp4", help="make a drill video instead: each question asked, "
                   "a pause to answer it out loud, then the sheet's answer on screen while a second voice reads it "
                   "(needs jobwatch[video]; KEY may be a hand-written prep sheet's .html)")
    p.add_argument("--pause", type=float, default=drill.PAUSE, metavar="SECONDS",
                   help=f"with --drill: seconds to answer each question (default {drill.PAUSE:g})")
    p.add_argument("--no-pause", action="store_true", help="with --drill: no pause, for a quick review")
    p.add_argument("--no-club", action="store_true", help="with --drill: read every question's answer, even a repeat "
                   "(by default questions that share an answer are asked together and it is read once)")
    p.add_argument("--club-judge", action="store_true", help="with --drill: also ask the local model server on this "
                   "computer (llm.order's, when set) which answers are one answer reworded (without it only "
                   "near-copies are put together)")
    p.add_argument("--theme", choices=("light", "dark", "system"), default="dark",
                   help="with --drill: slide theme (default dark); system follows this Mac's Light/Dark setting")
    p.set_defaults(func=cmd_prep)

    p = sub.add_parser("rehearse", help="practise a hand-written prep sheet's answers out loud in the browser: "
                                        "each question read aloud, a countdown, an optional recording, key points")
    p.add_argument("sheet", type=Path, help="the prep sheet, as HTML")
    p.add_argument("-o", "--out", type=Path, help="where to write the page (default: next to the sheet, "
                                                  "<name>-rehearse.html)")
    p.add_argument("--open", action="store_true", help="open the page even when not run at a terminal (by default "
                   "it opens only when a person runs this at one, never from an agent, script or pipe)")
    p.add_argument("--no-open", action="store_true", help="write the page without opening it")
    p.add_argument("--list", action="store_true", help="instead of writing the page, list every card the sheet "
                   "gives and which ones the page asks, rewords or leaves out")
    p.add_argument("--ui", default=rehearse.UI, metavar="URL",
                   help=f"`jobwatch ui`'s address, which the page's mic sends recordings to for feedback "
                        f"(default {rehearse.UI})")
    p.add_argument("--browser-voice", action="store_true", help="skip the natural voice: every question is said "
                   "with the browser's own voice (default: each is rendered with the local Kokoro voice the drills "
                   "use, one male and one female, and embedded in the page)")
    p.set_defaults(func=cmd_rehearse, needs_config=False)

    p = sub.add_parser("transcribe", help="a recorded practice answer as text, through the local speech-to-text "
                                          "server, with its length, pace and filler words")
    p.add_argument("audio", type=Path, help="the recording (webm, m4a, mp3, wav, ogg)")
    p.add_argument("--question", help="the question it answers, for the record")
    p.set_defaults(func=cmd_transcribe, needs_config=False)

    p = sub.add_parser("skills", help="skills your matching jobs ask for that your resume doesn't show, and "
                                      "courses and certifications to learn them")
    p.add_argument("--timeline", choices=config.TIMELINES,
                   help="how soon: week, month, quarter (default, or learning.timeline) or any")
    p.add_argument("--all", action="store_true", help="also skills your resume already shows")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_skills)

    p = sub.add_parser("profile-gaps", help="names fit scores list as gaps, checked against your resume-kit profile "
                       "(profile.yaml) and your resume: the ones your profile states but your resume doesn't show "
                       "(fix candidates), the ones on your resume that still come up, and the real gaps; with how "
                       "many jobs list each. Scores nothing")
    p.add_argument("--job", metavar="KEY", help="only this job's gaps, each with the names it asks for")
    p.add_argument("--min-jobs", type=int, default=2, metavar="N", help="only names at least N jobs list (default 2)")
    p.add_argument("--top", type=int, default=15, metavar="N", help="names shown per list (default 15)")
    p.add_argument("--profile", type=Path, metavar="FILE",
                   help="the profile to check (default: profile.yaml next to the watchlist, else resume-kit's)")
    p.add_argument("--resume", type=Path, metavar="FILE",
                   help="check this resume instead of `resume:` (say, a rebuilt one before it replaces it)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_profile_gaps, read_only=True)

    p = sub.add_parser("stories", help="check your story file (after editing it by hand) and list its stories")
    p.set_defaults(func=cmd_stories, read_only=True)

    p = sub.add_parser("queue", help="jobs to apply to next: `queue <key>...` adds, `queue` lists them in the order to "
                                     "apply (referral first, then freshness, then value), with why")
    p.add_argument("keys", nargs="*")
    p.add_argument("--note", help="e.g. 'ask Ana for a referral first'")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("tailor", help="tailor a resume to one job with resume-kit and keep the PDF with the job "
                                      "(drafts a version the first time, rebuilds it after); review it before applying")
    p.add_argument("key")
    p.add_argument("--anyway", action="store_true", help="build it without first checking the job is still open (you "
                   "looked, or the check is wrong)")
    p.set_defaults(func=cmd_tailor)

    p = sub.add_parser("resume-score", help="score a job's built resume against its posting the way a screener would "
                                            "(resume-kit and shortlist-ai: ten minutes or more) and keep the result "
                                            "with the job, or --record one made already; several jobs are scored one "
                                            "after another")
    p.add_argument("keys", nargs="+", metavar="key")
    p.add_argument("--missing", action="store_true",
                   help="a backfill: leave out the jobs that already have a resume score, so none is replaced; the "
                        "Activity rows of applications say they are a backfill, and a sent resume that fails "
                        "today's fact checks is skipped, not failed")
    p.add_argument("--version", help="the resume-kit version to score (default: the one built for this job)")
    p.add_argument("--backend", help="scorers for resume-kit to try in order, e.g. agy,local (default: its own chain)")
    p.add_argument("--background", action="store_true",
                   help="start the score detached and return at once: it keeps the result and logs it in the "
                        "Activity tab itself, so nothing needs to wait for it")
    p.add_argument("--record", metavar="FILE",
                   help="keep a score that was made already: the JSON of `resume score VERSION --json` or the text "
                        "of `resume score VERSION --brief` (\"-\" reads standard input)")
    p.add_argument("--scored-at", metavar="TIME",
                   help="with --record: when it was made, as ISO (default: the file's time)")
    p.set_defaults(func=cmd_resume_score)

    p = sub.add_parser("resume-credit", help="what resume-kit's own `resume score` asks with a monthly Claude credit: "
                                             "which scorers to try while the caps allow (plan), and put what Claude "
                                             "used in the ledger (spend)")
    p.add_argument("action", choices=("plan", "spend"))
    p.add_argument("--backend", default="", help="with plan: the scorers asked for, in order")
    p.add_argument("--entry", default="", help="with spend: the credit entry the plan named")
    p.set_defaults(func=cmd_resume_credit)

    p = sub.add_parser("ats", help="which of a job's posting keywords its resume lacks, read the way an applicant "
                                   "tracking system's parser reads the built PDF's text (nothing leaves this "
                                   "computer), the hard requirements a form screens on, and what to do about each "
                                   "missing one")
    p.add_argument("key", nargs="?")
    p.add_argument("--resume", type=Path, metavar="FILE", help="check this file instead of the resume kept with the "
                   "job (else your general resume)")
    p.add_argument("--add", action="append", metavar="TERM", help="a missing keyword your facts show (in its words, "
                   "or in others as a model judged them, the quoted fact confirming it): add it to the "
                   "job's resume version (its Key skills line) and rebuild, within the page target; repeatable, as are "
                   "--remove, --ignore, --gap and --undo")
    p.add_argument("--confirm", action="append", metavar="TERM", help="a missing keyword no fact was found to show, "
                   "which is true of you: give --said, your own words for where and how, then it is added as --add "
                   "does")
    p.add_argument("--said", metavar="TEXT", help="with --confirm: where and how the keyword is true of you")
    p.add_argument("--remove", action="append", metavar="TERM",
                   help="take an added keyword off the version again and rebuild")
    p.add_argument("--ignore", action="append", metavar="TERM", help="no real requirement of this posting: stop "
                   "counting it here (one ignored at two jobs stops counting anywhere)")
    p.add_argument("--gap", action="append", metavar="TERM", help="not true of you: kept as a real gap, for every job")
    p.add_argument("--undo", action="append", metavar="TERM", help="forget an --ignore or --gap")
    p.add_argument("--ignored", action="store_true", help="list every ignored keyword and where: what the counter "
                   "got wrong")
    p.add_argument("--drop-general", action="store_true", help="remove every saved check that read your general "
                   "resume (no resume was built for the job), so no card shows it as the job's; --dry-run counts them")
    p.add_argument("--dry-run", action="store_true", help="with --drop-general: only count")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_ats)

    p = sub.add_parser("followup", help="draft a follow-up email for an application (a week after applying), or a "
                       "thank-you after an interview with --thanks: a draft to read and send yourself",
                       description="Claude writes the email from an allowlist of what jobwatch keeps for the job: the "
                       "company, title, stage and round, the day applied, a first name and the note's dated lines "
                       "that say nothing about pay, your employer, immigration, health or contact details. Those "
                       "lines, the resume, form answers and cover letter are never sent. With reply.followup_agy: true "
                       "agy writes it from the same text when Claude can't. With no API key (or reply.followup: local "
                       "in the watchlist) the local model writes it from the same lines. "
                       "It prints the draft and sends and saves nothing; warnings list what to check (a figure the "
                       "tracker doesn't hold, a stock opener, no interviewer's name).")
    p.add_argument("key")
    p.add_argument("--thanks", action="store_true", help="a thank-you after an interview or call instead of a "
                   "follow-up on the application")
    p.add_argument("--interviewer", action="append", metavar="NAME", help="address this person (repeat for several); "
                   "else a name in the next step or note after 'call with', 'interviewer:', 'met'...")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_followup)

    p = sub.add_parser("contact", help="whom to contact about a job (named in its posting, in your notes, people you "
                       "know there, LinkedIn searches to open) and a short note to one of them: a draft to send "
                       "yourself", description="Lists the people the job's posting names (hiring manager, recruiter, "
                       "interviewers, team lead), the ones your notes name at the company and the people you know "
                       "there, with LinkedIn people searches for you to open (jobwatch never reads linkedin.com), "
                       "then drafts a LinkedIn connection note (300 characters or less) and an email to the first "
                       "one, or to --pick N or --to NAME, ending with a short ask (a referral to this role, for "
                       "someone you know there). Claude writes it from an allowlist (company, title, stage, day "
                       "applied, the first name, what the person is to the job and the ask), and with "
                       "reply.followup_agy: true agy does from the same text when Claude can't; with reply.followup: "
                       "local, or when neither answers, the local model writes it with your resume's confirmed lines, "
                       "else a fixed template. Sends and saves nothing; warnings list what to check.")
    p.add_argument("key")
    p.add_argument("--pick", type=int, metavar="N", help="write to the Nth person listed (default: the first)")
    p.add_argument("--to", metavar="NAME", help="write to this person: one listed, or one you found yourself")
    p.add_argument("--role", choices=outreach.KINDS, help="what --to is to the job, for the ask (default: contact)")
    p.add_argument("--no-draft", action="store_true", help="only list the people and the searches")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_contact)

    p = sub.add_parser("draft-answer", help="draft one application form answer for a tracked job, as the browser "
                       "extension does: to test and compare drafts without a browser",
                       description="Writes the answer from the posting, your resume and your stories with the essay "
                       "model (chat.essay_model, else chat.claude_model; llm.order applies), checks it in a second "
                       "pass and keeps it within a word or character limit the question or --help-text states. "
                       "Prints the answer, then a note on its length and checking. Nothing is filled in or kept.")
    p.add_argument("key")
    p.add_argument("question")
    p.add_argument("--help-text", default="", help="the form's help text under the question, where limits often are")
    p.add_argument("--words", type=int, default=autofill.WORDS,
                   help=f"the most words when the question states no limit (default {autofill.WORDS})")
    p.add_argument("--steps", action="store_true", help="print the first draft too, before its check and fitting")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_draft_answer)

    p = sub.add_parser("cover", help="draft a cover letter for a job in a tone you pick, leaning on what you say, "
                       "kept as versions you can compare side by side",
                       description="Writes the letter from the posting, your resume and your stories with the local "
                       "model, so none of it leaves this computer. Each draft is kept as a version (v1, v2...) "
                       "under covers/ beside jobwatch's history and printed with what changed since the last one; "
                       "`--compare` shows two side by side. Warnings list what to check (a number that isn't in "
                       "your resume, a stock opener, a detail a story says not to say, and each claim sentence that "
                       "doesn't trace to a resume or story line: a stronger word, another team, two pieces of work "
                       "joined into one). `--check` runs those checks on a saved letter or a file. It never sends "
                       "anything: `jobwatch attach KEY --message FILE` keeps the one you used.")
    p.add_argument("key")
    p.add_argument("--tone", choices=list(cover.TONES), default=cover.DEFAULT_TONE,
                   help=f"the letter's register (default {cover.DEFAULT_TONE})")
    p.add_argument("--emphasis", metavar="TEXT", help="what to lean on, e.g. 'my incident-response work'")
    p.add_argument("--story", action="append", metavar="ID", help="lead with this story (repeat for several)")
    p.add_argument("--no-save", action="store_true", help="print the draft without keeping it as a version")
    p.add_argument("--versions", action="store_true", help="list the saved versions instead of drafting")
    p.add_argument("--compare", nargs="*", type=int, metavar="N", help="two saved versions side by side (none: the "
                   "last two) instead of drafting")
    p.add_argument("--check", nargs="?", const="", metavar="FILE", help="check the claims of the newest saved "
                   "version, or of FILE (a letter you edited or sent), against your resume and stories instead of "
                   "drafting; saves nothing")
    p.add_argument("--no-verify", action="store_true", help="skip the local model's claim pass (the code's checks "
                   "still run)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--anyway", action="store_true", help="draft it without first checking the job is still open")
    p.set_defaults(func=cmd_cover)

    p = sub.add_parser("referrals", help="the people you know at companies you're tracking, and whom to ask for "
                       "a referral: `--use NAME` puts someone first, `--skip NAME` never suggests them, "
                       "`--clear NAME` undoes it; `--add NAME --company CO` adds someone who isn't on LinkedIn",
                       description="The connections (see `connections:` in the watchlist) and the people you added "
                       "by hand who work at companies with a new, queued or open job, closest ties first. --use "
                       "puts a person ahead of closer ties wherever 'You know...' is shown; --skip never suggests "
                       "them (like connections_skip in the watchlist, but changeable here and in the page's "
                       "Referrals tab); --clear forgets either. NAME is a full name or a linkedin.com/in/ link; "
                       "--note keeps a few words with it. --add NAME --company COMPANY adds someone who isn't a "
                       "LinkedIn connection (a friend, an ex-colleague), with --title, --note, --reach, --url, "
                       "--email and --phone if you like; they are kept in jobwatch's own state, listed like a "
                       "connection (marked 'added by hand') and never dropped by a fresh LinkedIn export. --remove "
                       "NAME forgets someone added by hand (a LinkedIn connection can only be skipped).")
    p.add_argument("--use", action="append", metavar="NAME", help="ask this person first; repeatable")
    p.add_argument("--skip", action="append", metavar="NAME", help="never suggest this person; repeatable")
    p.add_argument("--clear", action="append", metavar="NAME", help="forget what was said about this person; "
                   "repeatable")
    p.add_argument("--note", help="e.g. 'doesn't check LinkedIn; reach on WhatsApp' (with --use, --skip or --add)")
    p.add_argument("--add", metavar="NAME", help="add someone who isn't a LinkedIn connection; needs --company")
    p.add_argument("--company", help="where the person you --add works (any spelling: 'Globex Corporation')")
    p.add_argument("--title", help="their job title (with --add)")
    p.add_argument("--reach", choices=list(REACH), help="how you reach them (with --add)")
    p.add_argument("--url", help="their linkedin.com/in/ link (with --add)")
    p.add_argument("--email", help="their email (with --add)")
    p.add_argument("--phone", help="their phone number (with --add)")
    p.add_argument("--remove", action="append", metavar="NAME", help="forget someone added by hand; repeatable")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_referrals)

    p = sub.add_parser("comp", help="keep what a recruiter told you about pay for a job (base, bonus, equity, "
                       "sign-on, what you asked for, what they offered, a note), to compare in `comps`",
                       description="Compensation details for one job, as you'd write them: --base 165-195K "
                       "--bonus '10% target' --equity '40K RSUs over 4 years' --signon 15K --asked 210-230K "
                       "--offered 180K --note '195K most likely their max' --role product --career-note "
                       "'observability product, staff IC'. A field you leave out stays; an empty one "
                       "('') clears it; --clear forgets them all. Amounts like 165-195K are read, so `comps` "
                       "can mark the highest. What you type is kept as typed; `comps` works the pay out by the "
                       "year (base, bonus, equity a year, the one-time sign-on apart, total a year, first year).")
    p.add_argument("key", metavar="KEY", help="the job: its key, posting id or company")
    p.add_argument("--base", help="the base salary range they gave (a year)")
    p.add_argument("--bonus", help="the bonus: a percent of base is a year's, however often it is paid ('7%% "
                   "target paid twice a year'), or a yearly figure")
    p.add_argument("--equity", help="equity as said: '40K RSUs over 4 years', or '2000 ISO at 10 strike + 1000 RSU; "
                   "secondary 20/share'; valued a year over its vesting (4 years when none is said), or not valued "
                   "when a price or the vesting is missing")
    p.add_argument("--signon", help="sign-on bonus (one-time: never in the yearly total)")
    p.add_argument("--asked", help="what you asked for")
    p.add_argument("--offered", help="what they offered")
    p.add_argument("--note", help="a few words, e.g. '195K most likely their max'")
    p.add_argument("--glassdoor", help="the pay Glassdoor shows for this job or title, as you read it there, "
                   "e.g. '170-210K' (typed in by you: jobwatch never fetches Glassdoor)")
    p.add_argument("--role", choices=(*ROLES, ""), help="what the job is: product (builds the company's own "
                   "product), customer (forward-deployed, solutions, customer-facing engineering) or internal "
                   "(builds internal tools for the business); the career part of the `comps` suggestion reads it")
    p.add_argument("--career-note", dest="career_note", help="a few words on its career value, e.g. "
                   "'observability product, staff IC'")
    p.add_argument("--likelihood", choices=(*LIKELIHOODS, ""), help="your own read of how likely an offer is: "
                   "low, medium or high ('' clears it). Set by hand, never computed; `comps` shows it apart from "
                   "the order, which it never changes")
    p.add_argument("--clear", action="store_true", help="forget everything kept for this job first")
    p.add_argument("--estimate", action="store_true", help="print an estimated base for a job whose posting lists "
                   "no pay (from a recruiter's figures, similar jobs', H-1B filings or Levels.fyi), with where it "
                   "comes from; it only reads, and saves nothing")
    p.set_defaults(func=cmd_comp)

    p = sub.add_parser("health", help="keep what you know of a company's health (public or private, funding, "
                       "layoffs, rating, risks), to weigh in `comps`; nothing is looked up for you",
                       description="Company health, per company, as you read it: --listing private --stage 'Series "
                       "B, $50M, 2025' --raised '$80M' --revenue '2x year over year' --headcount 'growing' "
                       "--layoffs 'none' --rating 4.1 --risk 'one big customer' --sources 'https://... https://...' "
                       "--kind tech --as-of 2026-10-20. jobwatch never fetches these sites. A field you leave "
                       "out stays; an empty one ('') clears it; --clear forgets them all. as-of is today unless you "
                       "say. Health older than 90 days shows as stale.")
    p.add_argument("company", metavar="COMPANY", help="the company's name, or a job's key")
    p.add_argument("--listing", choices=(*LISTINGS, ""), help="public or private")
    p.add_argument("--kind", choices=(*COMPANY_KINDS, ""), help="tech (a software, security or AI "
                   "company), consulting, or enterprise (a non-tech business whose IT builds for itself: bank, "
                   "insurer...); the career part of the `comps` suggestion reads it")
    p.add_argument("--stage", help="stage and last round, e.g. 'Series B, $50M, 2025'")
    p.add_argument("--raised", help="total raised, e.g. $80M")
    p.add_argument("--revenue", help="revenue or growth, if known")
    p.add_argument("--headcount", help="the trend: growing, flat, shrinking...")
    p.add_argument("--layoffs", help="recent layoffs, or none")
    p.add_argument("--rating", help="employee rating, e.g. 4.1 (Glassdoor)")
    p.add_argument("--risk", help="a short risk note")
    p.add_argument("--sources", help="links the above came from")
    p.add_argument("--lca-page", dest="lca_page", metavar="URL", help="the company's page on h1bgrader.com, copied "
                   "from your browser (https://h1bgrader.com/h1b-sponsors/<company>-<id>/lca/2026: the id is the "
                   "site's, so jobwatch can't guess it); the LCA chip then links it beside h1bdata.info, for the "
                   "year its figure uses. Never fetched")
    p.add_argument("--as-of", dest="as_of", metavar="DAY", help="when it was true: YYYY-MM-DD (default: today)")
    p.add_argument("--clear", action="store_true", help="forget everything kept for this company first")
    p.set_defaults(func=cmd_health)

    p = sub.add_parser("comps", help="your live opportunities side by side: stage, pay posted and learned, fit, "
                       "who you know; screening, interviewing and offer unless you name jobs or add --applied")
    p.add_argument("keys", nargs="*", metavar="KEY", help="compare these jobs, whatever their stage")
    p.add_argument("--company", action="append", metavar="NAME", help="add a company's health to the comparison, "
                   "even one with no job here (see `health`); repeatable")
    p.add_argument("--applied", action="store_true", help="include applications still at applied")
    p.add_argument("--missing", action="store_true", help="instead of the comparison, list per job each part of its "
                   "score with no real value (scored by the default 50) and what to run to find the real one")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_comps)

    p = sub.add_parser("check", help="check that queued jobs and open applications are still posted, and record "
                       "the ones that closed (or came back)")
    p.add_argument("keys", nargs="*", metavar="KEY", help="check only these jobs (key or posting id), any status")
    p.add_argument("--status", choices=STATUSES, action="append", help="only jobs with this status (repeatable)")
    p.add_argument("--all", action="store_true", help="also list the ones still open")
    p.add_argument("--daily", action="store_true", help="what each scheduled check does: also the alert and "
                   "hand-added jobs on Today, up to a day's share, none checked twice in a day")
    p.add_argument("--closed-on", action="append", metavar="BOARD", help="check again every job of this board that "
                   "is marked closed (except by its own page's word), and reopen those still up: for a board whose "
                   "list left roles out (repeatable)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("ui", help="open jobwatch in your browser (setup, digest, queue, applied)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.add_argument("--log", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--lifeline", action="store_true", help=argparse.SUPPRESS)  # stop when stdin closes (pagelaunch)
    p.add_argument("--copy", action="store_true", help="try the page on a temporary copy of your store, with no "
                   "background work (no scoring, no board checks, nothing written to your data): for looking at a "
                   "change to the page")
    p.add_argument("--prod", action="store_true", help="run as the prod page (what `jobwatch deploy --install` sets "
                   "up): its header offers the updates waiting on origin/main")
    p.add_argument("--no-band", action="store_true", help="leave off the strip that says a page isn't the live one (a "
                   "demo, a copy, or beside a prod page): for public screenshots and recordings")
    p.add_argument("--demo", action="store_true", help="try jobwatch on sample data: made-up jobs, applications, "
                   "interviews, pay and prep in a temporary folder, with a guided tour. It never touches your own "
                   "data, calls no model and sends nothing; its own port (8797) unless you give --port")
    p.add_argument("--return-to", help=argparse.SUPPRESS)  # the page the demo's Exit demo goes back to
    p.set_defaults(func=cmd_ui, needs_config=False)

    p = sub.add_parser("deploy", help="move the prod page (jobwatch.localhost:8765, run from a checkout of its own) "
                       "to the newest commit of origin/main whose tests passed in CI: a quick safety gate first, then "
                       "the page alone is restarted; nothing changes if the gate fails. --status, --dry-run, "
                       "--untested, --rollback; --install sets prod up")
    p.add_argument("target", nargs="?", help="a tag, branch or commit to deploy (default: origin/main)")
    p.add_argument("--untested", action="store_true", help="deploy the newest commit (or the one named) though its "
                   "tests haven't passed: still running, failed, never run, or their status can't be read (the safety "
                   "gate still runs)")
    p.add_argument("--dry-run", action="store_true", help="list what would deploy, and change nothing")
    p.add_argument("--status", action="store_true", help="where prod stands: its commit, the changes it lacks, and "
                   "its environment (the scoring add-on and the other packages the page uses)")
    p.add_argument("--json", action="store_true", help="with --status: only what the page's header reads (behind, "
                   "page, tests), as JSON")
    p.add_argument("--repair-env", action="store_true", help="install into prod's virtualenv what the page uses (the "
                   "scoring add-on among it, editable from its checkout when the main virtualenv runs it so) and "
                   "say what it has: safe to run again, restarts nothing")
    p.add_argument("--rollback", action="store_true", help="back to the commit deployed before this one")
    p.add_argument("--if-idle", action="store_true", help="skip (and say so in Activity) when the page was used in "
                   "the last --idle-minutes: what the daily 6:00 job runs")
    p.add_argument("--idle-minutes", type=float, default=10, metavar="N", help="with --if-idle (default 10)")
    p.add_argument("--install", action="store_true", help="set prod up without touching what runs: the checkout "
                   "(a git worktree), its virtualenv, and the launchd jobs staged for --switch (safe to run again)")
    p.add_argument("--switch", action="store_true", help="point the page's and the scheduled jobs' launchd jobs at "
                   "prod (restarts the page once)")
    p.add_argument("--prod", metavar="PATH", help="the prod checkout (default: $JOBWATCH_PROD, else jobwatch-prod "
                   "beside the main checkout)")
    p.set_defaults(func=cmd_deploy, needs_config=False)

    p = sub.add_parser("dev", help="start or restart the dev page (jobwatch-dev.localhost:8888) from a checkout you "
                       "name, on a copy of your data, with background work and outbound calls off: where a change "
                       "is tried, never on the page you use")
    p.add_argument("--tree", metavar="PATH", help="the checkout or worktree to run (default: the main checkout)")
    p.add_argument("--port", type=int, default=8888)
    p.add_argument("--refresh-data", action="store_true", help="copy the real store and watchlist again first")
    p.add_argument("--online", action="store_true", help="let dev make outbound calls and start programs that reach "
                   "accounts (for a test that needs one); background work stays off")
    p.add_argument("--install", action="store_true", help="install the dev page's launchd job and start it (the "
                   "same as plain `jobwatch dev`; safe to run again)")
    p.add_argument("--status", action="store_true", help="where the dev page runs from, and when its data was copied")
    p.add_argument("--stop", action="store_true", help="stop the dev page and remove its launchd job")
    p.add_argument("--screenshot", metavar="FILE", help="save a picture of the running dev page's top (its DEV strip "
                   "and header, none of your data), light and dark (FILE and FILE-dark); needs Playwright")
    p.add_argument("--copy-only", action="store_true", help="only copy the real store and watchlist into the dev "
                   "folder ($JOBWATCH_DEV_HOME, else ~/.local/share/jobwatch-dev), leaving the dev page's launchd job "
                   "alone: with a folder of your own, `jobwatch dev --serve --port N` then runs a second dev page on "
                   "it in the foreground, beside anyone else's")
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)  # what the launchd job runs
    p.set_defaults(func=cmd_dev, needs_config=False)

    p = sub.add_parser("timing", help="time what each tab of the page takes to load, slowest first: the page's own "
                       "API calls, N times each, against a running page (--url) or the watchlist's store in a server "
                       "started here (with --copy, over a copy of the store: Today marks its jobs seen), and what "
                       "each tab waits on before its first data")
    p.add_argument("--url", help="a running page, such as jobwatch.localhost:8765 (its token is read from the page)")
    p.add_argument("-n", "--runs", type=int, default=3, help="times each call is made (default 3; the first is cold)")
    p.add_argument("--tab", action="append", help="only this tab (repeat for more): Page, Today, Queue, Counts, "
                   "Applications, Interviews, Company, Job, Comps, Referrals, Skills, Activity, Settings")
    p.add_argument("--company", help="the company the Company tab opens (default: the first with an application)")
    p.add_argument("--job", help="the job (its key) the Job tab opens (default: the first one Today lists)")
    p.add_argument("--demo", action="store_true", help="time the page over made-up sample data on a throwaway "
                   "folder: none of your own is read")
    p.add_argument("--cpu", action="store_true", help="also give each call's CPU seconds (the load on the computer "
                   "doesn't change them) and the programs it started; for the server started here (not --url)")
    p.add_argument("--no-gzip", action="store_true", help="don't ask for compressed replies")
    p.add_argument("--copy", action="store_true", help="run over a copy of the store made in a temporary folder "
                   "(read from the real one without changing it), so Today's seen marks stay out of the real store")
    p.add_argument("--combined", action="store_true", help="also time the one-call forms Today and the Queue had "
                   "before the page asked for them in two, to compare")
    p.add_argument("--cold", action="store_true", help="instead: the first seconds of a page opening on a freshly "
                   "started server (page, API, Today's first data), then building the store's indexes and what "
                   "they save; needs --copy")
    p.add_argument("--profile", action="append", default=[], metavar="PATH", help="also list the functions one "
                   "call (such as /api/queue) spends its time in; repeat it for more (not with --url); with --cold, "
                   "the first call of a freshly started server")
    p.add_argument("--top", type=int, default=12, metavar="N", help="with --profile: how many functions it lists "
                   "(default 12)")
    p.add_argument("--after", action="append", default=[], metavar="PATH", help="with --cold --profile: a call made "
                   "first, as the page makes it, so the profiled call is the one that follows (repeat it, in order)")
    p.add_argument("--after-write", action="store_true", help="with --cold --profile: the call made again after a "
                   "write (a score, a check of the boards) dropped what the server remembered, in a server that "
                   "has run for a while")
    p.add_argument("--load", type=int, default=0, metavar="N", help="time the calls while N threads parse postings "
                   "as a check of the boards does (not with --cold or --url)")
    p.add_argument("--json", action="store_true", help="print JSON instead of the table")
    p.set_defaults(func=cmd_timing, needs_config=False)

    p = sub.add_parser("mcp", help="run the MCP server (the same as `jobwatch-mcp`) for Claude or another assistant")
    p.set_defaults(func=cmd_mcp, needs_config=False)

    p = sub.add_parser("service", help="keep `jobwatch ui` running: start it at login, restart it if it stops "
                                       "(macOS launchd, Linux systemd user unit, Windows Task Scheduler)")
    p.add_argument("action", choices=["install", "uninstall", "status"])
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_service, needs_config=False)

    p = sub.add_parser("list", help="jobs by status, e.g. `jobwatch list --status applied`")
    p.add_argument("--status", choices=STATUSES, action="append")
    p.add_argument("--where", action="append", metavar="TEXT", help="only jobs whose location holds this text (a "
                   "whole word, any case: denver, CO; repeatable: any of them)")
    p.add_argument("--count", action="store_true", help="print only how many jobs are listed")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("dupes", help="jobs tracked twice: pairs that are the same opening (a shared req or posting "
                       "id) or maybe the same (the same title), where you queued, applied to or skipped one. "
                       "Read-only, but for --merge --apply")
    p.add_argument("--strong", action="store_true", help="only the same opening, not the same title alone")
    p.add_argument("--merge", action="store_true", help="instead: the entries a check makes into one (an application, "
                   "a job from an alert or a portfolio board's copy, and the same posting on the company's board); a "
                   "dry run saying which and why")
    p.add_argument("--apply", action="store_true", help="with --merge: make each such pair one entry now")
    p.set_defaults(func=cmd_dupes, read_only=True)

    p = sub.add_parser("resolve", help="rows whose client isn't named (a staffing or list source such as Ladders, "
                       "hidden from Today as \"client not named\") matched to the named company's copy of the same "
                       "opening: same title, pay range and remote setting. A dry run by default; --apply marks each "
                       "unnamed copy skipped with a note naming its twin (the twin is never touched, nothing is "
                       "deleted); --name KEY COMPANY names a row's client, so Today lists it again")
    p.add_argument("--apply", action="store_true", help="skip the unnamed copies (without it: only print the pairs)")
    p.add_argument("--only", nargs="+", metavar="KEY", help="with --apply, only the pairs these keys name (either "
                   "the unnamed copy's key or its twin's, as the dry run prints them); an unknown key is an error "
                   "and nothing is applied. The other pairs stay as they are")
    p.add_argument("--dry-run", action="store_true", help="print the pairs and change nothing (the default)")
    p.add_argument("--name", nargs=2, metavar=("KEY", "COMPANY"), help="name a row's client instead of matching")
    p.add_argument("--explain", action="store_true", help="for each row with no twin, the same-title jobs at named "
                   "companies and how each differs (pay, remote setting)")
    p.set_defaults(func=cmd_resolve, read_only=True)

    p = sub.add_parser("board-first", help="the LinkedIn and Indeed jobs with no posting text (what the browser "
                       "extension would read), by what jobwatch knows of their company's own board, where the "
                       "alerts backfill looks for each first: watched (and whether the jobs kept from it have the "
                       "title), a board found before, looked up with none found, not looked up yet, or an agency's "
                       "listing that can't be placed; and what the backfill would do for the jobs that already have "
                   "text. Read-only: nothing is written unless --text --apply")
    p.add_argument("--text", action="store_true", help="instead of the report, look for the jobs that already have "
                   "posting text on their companies' own boards (the same backfill every check runs for them): a dry "
                   "run that reads the boards live and says which would be relinked, and which would take the "
                   "page's text; --apply records it")
    p.add_argument("--text-scope", choices=list(boardfirst.TEXT_SCOPES), default="mine",
                   help="which jobs with text: " + "; ".join(f"{k}: {v}" for k, v in boardfirst.TEXT_SCOPES.items())
                   + " (default %(default)s)")
    p.add_argument("--apply", action="store_true", help="with --text: relink the jobs found, take the company page's "
                   "text where it is at least as complete, mark the scores of jobs whose text changed stale")
    p.add_argument("--limit", type=int, default=alerts.BACKFILL_CAP, metavar="N",
                   help="with --text: the most jobs to look for (default %(default)s)")
    p.add_argument("--again", action="store_true", help="with --text: look for jobs tried in the past day too")
    p.add_argument("--probe", type=int, default=0, metavar="N", help="also look at up to N companies live, the way "
                   "the backfill would (their board's listing; a look-up under the name for one with no board "
                   "known), and say what it finds. Reads the companies' own boards, never LinkedIn or Indeed")
    p.add_argument("--bucket", choices=list(boardfirst.BUCKETS)[:-1], help="with --probe, look only at companies "
                   "in this bucket (watched, known, none, unknown)")
    p.add_argument("--scope", choices=list(boardfirst.SCOPES), default="textless",
                   help="which jobs: " + "; ".join(f"{k}: {v}" for k, v in boardfirst.SCOPES.items()) + ". "
                   "The wider scopes list the jobs whose title still opens LinkedIn or Indeed, and why")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_board_first, read_only=True)

    p = sub.add_parser("advice", help="how the page's Queue/Skip suggestions fall across Today's jobs: how many "
                       "of each, and which rule said so how often; with job keys, those jobs' own suggestion and "
                       "bottom line as their cards show them. Read-only")
    p.add_argument("keys", nargs="*", help="jobs to explain (a key, or its posting id) instead of counting Today's")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_advice, read_only=True)

    p = sub.add_parser("company", help="everything tracked at a company, whatever status: its jobs, dates, next "
                       "steps, people you know, and whether its board is watched; --staffing marks it a staffing firm "
                       "(the only thing it changes)")
    p.add_argument("name", nargs="+", help="the company's name, part of it, or its domain (acme.com); with "
                   "--staffing or --no-staffing, its name as a job's card shows it")
    p.add_argument("--staffing", action=argparse.BooleanOptionalAction, default=None,
                   help="mark the company a staffing firm: its jobs carry the staffing warning and a Staffing firm "
                   "tag, rank after other companies' in Apply next (never left out), and its board is never watched "
                   "on its own. --no-staffing says it isn't one: the mark comes off, and jobwatch stops guessing it "
                   "is. Written to the watchlist's staffing_firms and not_staffing_firms lists (the old file is kept "
                   "as .bak); nothing else is read or shown")
    p.add_argument("--all", action="store_true", help="also the open roles your filters leave out (display.company: "
                   "all lists them every time)")
    p.add_argument("--status", action="append", choices=STATUSES, metavar="STATUS",
                   help="only jobs in this status (repeatable): every one, closed postings and the roles the filters "
                   f"leave out too ({', '.join(STATUSES)})")
    p.add_argument("--keys", action="store_true", help="print only the jobs' keys, one a line, for scripts "
                   "(with --status, every job in it)")
    p.add_argument("--where", action="append", metavar="TEXT", help="only jobs whose location holds this text (a "
                   "whole word, any case: denver, CO, 'Fort Collins'; repeatable: any of them): every one, "
                   "closed postings and the roles the filters leave out too; combines with --status")
    p.add_argument("--title", action="append", metavar="TEXT", help="only jobs whose title holds this text (any "
                   "case, anywhere in it: engineer, 'staff eng'; repeatable: any of them): every one, closed "
                   "postings and the roles the filters leave out too; combines with --status and --where")
    p.add_argument("--count", action="store_true", help="print only how many jobs would be listed, for scripts")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_company, read_only=True)

    p = sub.add_parser("search", help="tracked jobs, whatever status, with the text in their note, next step, "
                       "source, title, company, key or link (any case): which application did that recruiter call "
                       "about? Which job is req 4012345? Read-only")
    p.add_argument("text", nargs="+", help="what to look for, e.g. a recruiter's name or '$101/hr'")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_search, read_only=True)

    p = sub.add_parser("grep", help="a company's tracked jobs whose saved posting text holds any of the terms as "
                       "whole words (ITAR is not found in 'military'; a term in capitals matches in capitals only): "
                       "which jobs there ask for U.S. persons? Read-only")
    p.add_argument("name", nargs="+", help="the company's name, part of it, or its domain (acme.com)")
    p.add_argument("-t", "--term", action="append", required=True, metavar="TERM",
                   help="a word or phrase to look for (repeatable)")
    p.add_argument("--closed", action="store_true", help="also the postings confirmed closed")
    p.add_argument("--open", action="store_true", help="only the postings with no closed mark at all (not even a "
                   "first look that found one gone)")
    p.add_argument("--live", action="store_true", help="read each posting from its own page now instead of the "
                   "kept text (one request a job: pair it with --open); nothing is saved")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_grep, read_only=True)

    p = sub.add_parser("answers", help="what you answered before on application forms, newest first: questions "
                       "containing every word of QUERY, or without one each question once. Read-only")
    p.add_argument("query", nargs="*", help="words of the question, e.g. notice period")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_answers, read_only=True)

    p = sub.add_parser("secret-answers", help="which application packages hold a password, passcode, social security "
                       "or card number saved by an earlier version: job and field label, never the value. Read-only "
                       "unless --remove")
    p.add_argument("key", nargs="?", help="only this job")
    p.add_argument("--remove", action="store_true", help="delete those saved fields (other answers, files and notes "
                   "stay; backups made earlier still hold them)")
    p.add_argument("--labels", action="store_true", help="every field label of one job's package, never a value: to "
                   "find one saved under a label this command doesn't know")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_secret_answers, read_only=True)  # packages are files: the database is never written

    p = sub.add_parser("applicant", help="which of your details are set for the browser extension to fill forms with, "
                       "the work authorization and sponsorship answers among them: set or not set, never a value")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_applicant, needs_config=False)

    p = sub.add_parser("legal-answers", help="the work authorization, sponsorship and visa answers kept with your "
                       "sent applications, checked against your applicant settings: wrong ones, ones to read yourself, "
                       "and applications with none recorded. Shows no other answer. Read-only")
    p.add_argument("--skip", action="append", metavar="KEY", help="never open a job whose key contains this "
                   "(repeat for several); it is listed as not checked")
    p.add_argument("--all", action="store_true", help="list the answers that agree too, to read their wording")
    p.add_argument("--since", metavar="YYYY-MM-DD", help="name the applications with none kept that were applied on "
                   "or after this day (the extension first filled these questions on 2026-10-31)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_legal_answers, read_only=True)

    p = sub.add_parser("draft-reply", help="draft a reply to a recruiter's message thread you saved as text (what "
                       "the extension's Draft reply does), with the local model and what's tracked at their company. "
                       "Nothing is sent; the thread goes to the local model only")
    p.add_argument("file", metavar="FILE", help="the thread's text, saved to a file, or - for stdin")
    p.add_argument("--sender", default="", help="the recruiter's name")
    p.add_argument("--company", default="", help="their company, when the thread doesn't name it")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_draft_reply)

    p = sub.add_parser("profile", help="the roles on a LinkedIn experience page (title, company, dates, location, "
                       "bullets), to see who an interviewer is. Reads the page text you saved or copied "
                       "(linkedin.com/in/<name>/details/experience/); jobwatch never fetches linkedin.com")
    p.add_argument("file", metavar="FILE", help="the page text, saved to a file, or - for stdin")
    p.add_argument("--format", choices=["text", "json", "html"], default="text",
                   help="html is a <ul> to paste into a prep sheet")
    p.set_defaults(func=cmd_profile, needs_config=False)

    p = sub.add_parser("certs", help="your certifications as an application form gets them (name, issuer, issued and "
                       "expiry month, active or expired) and the certificate file registered for each: one named in "
                       "cert_details, or <id>.pdf in the cert_files folder of profile.yaml. Exit 1 on a problem")
    p.add_argument("--profile", metavar="FILE", help="the profile.yaml to read (default: the one jobwatch uses)")
    p.set_defaults(func=cmd_certs, needs_config=False)

    p = sub.add_parser("prune", help="shrink the database: old jobs you never acted on that left their board are "
                       "deleted, old ones still posted lose their posting's text (and stay known, so a check "
                       "doesn't report them as new again). Dry run unless --apply")
    p.add_argument("--days", type=int, default=prune.DAYS, help=f"how old a job is, in days (default {prune.DAYS})")
    p.add_argument("--apply", action="store_true", help="do it: copy the database first, then VACUUM")
    p.set_defaults(func=cmd_prune)

    p = sub.add_parser("remove", help="take one wrongly tracked job out (a duplicate an import added under another "
                       "spelling of the company) with what was kept about it. A dry run unless --apply; a job that "
                       "holds rounds, pay notes, a package or a note of your own needs --force")
    p.add_argument("key", metavar="KEY", help="the job's key (a unique ending of it works)")
    p.add_argument("--apply", action="store_true", help="do it: copy the database first")
    p.add_argument("--force", action="store_true", help="remove it although it holds what you kept (listed first)")
    p.set_defaults(func=cmd_remove)

    p = sub.add_parser("tidy", help="clear what only a live application has from the ones that are over: a rejected "
                       "or withdrawn application keeps no next step, follow-up day or unfinished round (marking one "
                       "does this now; this cleans the ones ended before). Closed-by-company ones are left alone. "
                       "Notes, done rounds and history stay. Running it again changes nothing")
    p.add_argument("--dry-run", action="store_true", help="say what would change per application, and change nothing")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_tidy, read_only_when_dry=True)

    p = sub.add_parser("discard", help="the jobs a board's read saved that your filters would not keep (a portal with "
                       "thousands of listings saves them all): listed, and dropped with --apply, after a copy of the "
                       "database. A job you acted on, noted, queued or scored stays. Read-only without --apply")
    p.add_argument("board", metavar="BOARD", help="the board, by name or entry, as the watchlist has it; or the exact "
                   "source:board of one that is off the watchlist (all its jobs go but those you acted on or noted)")
    p.add_argument("--apply", action="store_true", help="drop them, after a copy of the database")
    p.set_defaults(func=cmd_discard, read_only=True)

    p = sub.add_parser("search-words", help="words a board's own search is asked for too, for a board with more roles "
                       "than one read returns: show, set, try (--dry-run) or find the boards that need them (--cut)")
    p.add_argument("board", nargs="?", metavar="BOARD", help="a watched board, by name or entry, as `jobwatch list` "
                   "shows it; none: the boards that have search words")
    p.add_argument("words", nargs="*", metavar="WORD", help="the words, one a search (quote a phrase): they replace "
                   "the board's own, and the watchlist is rewritten (the old one kept as .bak)")
    p.add_argument("--clear", action="store_true", help="take the board's search words off")
    p.add_argument("--dry-run", action="store_true", help="save nothing: count the roles your title filters keep that "
                   "the words (or the board's own) find and a read without them misses")
    p.add_argument("--read", action="store_true", help="with --dry-run, read those postings in full and say how many "
                   "pass every filter (a request each)")
    p.add_argument("--show", type=int, default=20, metavar="N", help="with --dry-run, how many of those roles to list "
                   "(default 20)")
    p.add_argument("--cut", action="store_true", help="which watched boards have more roles than a check reads; with "
                   "WORD... --dry-run, try those words on each of them")
    p.add_argument("--max-seconds", type=float, default=600, metavar="N", help="with --dry-run or --cut, the most "
                   "seconds spent on one board; what was found by then is kept (default 600)")
    p.add_argument("--gap", type=float, default=0, metavar="N", help="with --dry-run, seconds between requests to a "
                   "board, for one that says slow down (Eightfold and Amazon boards are always at least 1 apart)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_search_words, needs_config=False)

    p = sub.add_parser("why", help="why a role you saw elsewhere isn't tracked: reads the posting from its link, says "
                       "what your filters make of it and whether a check's read of its board holds it. Read-only")
    p.add_argument("link", help="the link to one posting on a board jobwatch reads")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_why, read_only=True)

    p = sub.add_parser("hidden", help="what the filters hide from Today, by filter; name one (e.g. excluded) to "
                       "list its jobs and why. Read-only")
    p.add_argument("kind", nargs="?", choices=KINDS, help="the filter whose jobs to list")
    p.add_argument("--limit", type=int, default=100, help="how many jobs to list (default 100)")
    p.add_argument("--since", metavar="AGO", help="only jobs first seen in the last AGO (6h, 90m, 1d), every "
                   "filter's listed: what a fetch or alert email just brought in")
    p.add_argument("--source", help="only this source's jobs (manual: from alert emails and links; greenhouse, ...)")
    p.add_argument("--without", action="append", metavar="COMPANY", help="what taking this company off \"Leave out "
                   "companies\" would bring back, and how many fit scores it would ask for (repeatable)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_hidden, read_only=True)

    p = sub.add_parser("yield", help="what each watched board gives: jobs read, passed, fit 80+, applied; the file's "
                       "size and the age of filtered-out jobs. Read-only")
    p.add_argument("--days", type=int, default=boardyield.DAYS, help="what counts as recent (default 30)")
    p.add_argument("--least", type=int, default=500, help="a board needs this many jobs to be listed as low yield")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_yield, read_only=True)

    p = sub.add_parser("pay-check", help="stored jobs whose posted pay is under $20K a year (a typo on the board, "
                       "shown as $0K): the next fetch corrects them. Read-only")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_pay_check, read_only=True)

    p = sub.add_parser("ratings", help="company names that still carry a job site's star rating (\"Initech 3.9\"), in "
                       "board names and tracked jobs: listed, and taken off with --apply, after a copy of the "
                       "database. A name ending in .0, or whose board's id spells the number, is left. Read-only "
                       "without --apply")
    p.add_argument("--apply", action="store_true", help="rename them: copy the database first")
    p.add_argument("--keep", action="append", default=[], metavar="NAME", help="leave this name as it is (repeatable)")
    p.add_argument("--also", action="append", default=[], metavar="NAME", help="take the number off a name that "
                   "would be left (repeatable)")
    p.set_defaults(func=cmd_ratings, read_only=True)

    p = sub.add_parser("trim-pages", help="saved posting texts that run on into a job site's own sidebar and footer "
                       "(a page read while it was still loading): listed, and cut with --apply, after a copy of the "
                       "database. Read-only without --apply")
    p.add_argument("--apply", action="store_true", help="cut them: copy the database first")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_trim_pages, read_only=True)

    p = sub.add_parser("staffing-why", help="why jobs are guessed to be a staffing firm's: the wording each guess "
                       "rests on, by company, the companies with the most tracked jobs first. Read-only")
    p.add_argument("company", nargs="?", help="only this company")
    p.add_argument("--open", action="store_true", help="only jobs whose postings are still open")
    p.add_argument("--limit", type=int, default=staffingwhy.LIMIT, metavar="N", help="companies listed "
                   f"(default {staffingwhy.LIMIT})")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_staffing_why, read_only=True)

    p = sub.add_parser("logos", help="look up the company logos the page shows (from each company's own site), "
                       "for the companies named or every one with an open job")
    p.add_argument("name", nargs="*", help="a company's name as jobwatch shows it")
    p.add_argument("--again", action="store_true", help="look again, even for logos already kept")
    p.add_argument("--why", action="store_true", help="look again, saying each site and icon tried and why it "
                   "was passed over")
    p.add_argument("--image", metavar="FILE|URL", help="keep this image as the named company's logo (for a site "
                   "that turns programs away); it's kept when later look-ups find nothing")
    p.set_defaults(func=cmd_logos)

    p = sub.add_parser("lca", help="base pay filed for H-1B hires (U.S. DOL LCA disclosures): `lca update` downloads "
                       "them (pip install 'jobwatch[lca]'), `lca COMPANY [TITLE]` looks filings up, `lca jobs` "
                       "lists the tracked jobs that have them")
    p.add_argument("what", nargs="*", help="update, jobs, or a company and optionally a job title")
    p.add_argument("--links", action="store_true", help="with update: only fill in the file each filing is in (one "
                   "read of the DOL's page, nothing downloaded), for a cache made before they were kept")
    p.set_defaults(func=cmd_lca, read_only=True)
    return ap


def main(argv: list[str] | None = None):
    use_system_trust()
    try:
        try:
            return _run(argv)
        finally:
            if sys.stdout is not None:  # None under pythonw
                sys.stdout.flush()  # a short list is still buffered: a reader that left shows here, not at exit
    except BrokenPipeError:
        if not _reader_left():
            raise
        # what is still buffered goes nowhere, or the interpreter's own flush at exit would complain about it
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        raise SystemExit(1) from None


def _reader_left() -> bool:
    """Whether a BrokenPipeError was the output's (`jobwatch search x | head`): writing to it breaks again. Another
    pipe's is a fault to show, and the newline written here then does no harm."""
    try:
        sys.stdout.write("\n")
        sys.stdout.flush()
    except BrokenPipeError:
        return True
    return False


def _run(argv: list[str] | None):
    args = build_parser().parse_args(argv)
    if args.command is None:  # bare `jobwatch` opens the page, as `ui` does
        args.func, args.needs_config = cmd_open, False
    try:
        if getattr(args, "needs_config", True) is False:
            return args.func(args)
        cfg = config.load(args.config)
        # opened without changing the file at all (but `resolve --apply` and `--name` write); so are the story check's
        # and the recompute's dry runs (`scores --story-check` or `--recompute` without --apply)
        read_only = (getattr(args, "read_only", False) or getattr(args, "story_check", False)
                     or getattr(args, "recompute", False) or getattr(args, "drift", False)
                     or getattr(args, "degrees", False) or bool(getattr(args, "save", None))
                     or (args.command == "scores" and bool(getattr(args, "since", None)))
                     or (getattr(args, "stale", False) and getattr(args, "by", "") in STALE_BY)
                     or (getattr(args, "read_only_when_dry", False) and args.dry_run)) \
            and not getattr(args, "apply", False) and not getattr(args, "name", None)
        if read_only and not Path(cfg.state).expanduser().is_file():
            raise ValueError(f"no jobs tracked yet: {cfg.state} doesn't exist")
        store = Store(cfg.state, read_only=read_only, education=cfg.education, story_fit=cfg.story_fit,
                      gap_rules=cfg.gap_rules)
        try:
            args.func(args, cfg, store)
        finally:
            store.close()
    except (ConfigError, ScoringUnavailable, chat.ChatUnavailable, KeyError, ValueError, sources.SourceError,
            alerts.AlertError) as e:
        raise SystemExit(f"jobwatch: {e.args[0] if isinstance(e, KeyError) else e}") from None


if __name__ == "__main__":
    main()
