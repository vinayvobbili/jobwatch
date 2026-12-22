"""`jobwatch limit`: a company's limit on applications (applylimit.py), set, cleared and listed by the person."""

from __future__ import annotations

import json

from . import applylimit, comps


def line(s: dict) -> str:
    """ "Initech: 2 applications per 60 days; 2 of 2 used, opens Jan 3 (sent 2026-11-04, 2026-12-01)" """
    sent = f" (sent {', '.join(s['used'])})" if s["used"] else ""
    return f"{s['company']}: {s['rule']}; {s['chip']}{sent}"


def cmd_limit(args, cfg, store):
    if args.action == "list":
        kept = applylimit.Book.read(store).listing()
        if args.format == "json":
            print(json.dumps(kept, indent=2))
        else:
            print("\n".join(line(s) for s in kept) or "No company has a limit on applications.")
        return
    name = comps.company_of(store, args.company)
    if args.action == "clear":
        gone = applylimit.clear(store.db, name)
        print(f"{name}: limit cleared" if gone else f"{name} had no limit")
        return
    applylimit.set_limit(store.db, name, args.max, args.days)
    book = applylimit.Book.read(store)
    print(line(book.company(applylimit.company_key(name)).to_dict()))


def add_parser(sub):
    p = sub.add_parser("limit", help="a company's limit on applications (\"2 applications per 60 days\"): set, clear "
                       "or list. Jobs there show how many are used and when the next opens, and Apply next leaves "
                       "them out until then",
                       description="Some employers refuse an application past a number per window, across all their "
                       "roles. Every application there counts from the day it was sent, rejected and withdrawn ones "
                       "too. With all used, the company's jobs say when the next one opens and wait under Not now.")
    acts = p.add_subparsers(dest="action", required=True, metavar="ACTION")
    s = acts.add_parser("set", help="keep a company's limit")
    s.add_argument("company", help="the company's name (or one of its jobs' keys)")
    s.add_argument("max", type=int, help="applications allowed in the window")
    s.add_argument("days", type=int, help="the window, in days")
    c = acts.add_parser("clear", help="forget a company's limit")
    c.add_argument("company")
    ls = acts.add_parser("list", help="every company's limit and how it stands")
    ls.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_limit)
