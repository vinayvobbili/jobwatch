"""`jobwatch vc-gap`: the command for vcgap.py and, with --explain, vclisted.py."""

from __future__ import annotations

from pathlib import Path

from . import vcgap, vclisted


def cmd_vc_gap(args, cfg, store):
    if args.explain:
        boards = args.list or [b.board for b in cfg.boards if b.source == "vc"]
        if not boards:
            raise ValueError("no VC portfolio board on the watchlist: name one with --list")
        for board in (b.removeprefix("vc:") for b in boards):
            print(vclisted.text(board, args.explain, *vclisted.listed(board, args.explain)))
        return
    result = vcgap.run(cfg, store, limit=args.limit)
    out = vcgap.to_json(result) if args.format == "json" else vcgap.markdown(result, str(cfg.path))
    if args.out:
        Path(args.out).expanduser().write_text(out + "\n", encoding="utf-8")
        print(f"{len(result.found)} companies with a matching job, written to {args.out}")
    else:
        print(out)


def add_parser(sub):
    p = sub.add_parser("vc-gap", help="companies seen only on VC portfolio boards, whose own boards have open jobs "
                       "that pass your filters",
                       description="A VC fund's board shows only the newest roles of its companies. This takes the "
                       "companies seen only there whose boards aren't watched, asks a model which are AI or security "
                       "companies (company names and public job text only), finds each one's own board (taken only "
                       "when it is verifiably theirs), reads it, and reports those with an open job that passes your "
                       "filters, however old. Nothing is added to the watchlist or written to the database. With "
                       "suggestions.auto_watch on, scheduled checks also run this weekly and watch the boards found "
                       "(suggestions.vc_gap: false turns that off).")
    p.add_argument("--out", metavar="FILE", help="write the report to FILE")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.add_argument("--limit", type=int, default=None, metavar="N", help="look at N of the AI and security companies "
                   "(a trial run)")
    p.add_argument("--explain", metavar="COMPANY", help="instead, list every role the VC board itself shows for "
                   "COMPANY, to tell a role the fund's board lacks from one a check left out")
    p.add_argument("--list", action="append", metavar="BOARD", help="with --explain: the VC board (default: each "
                   "one on the watchlist)")
    p.set_defaults(func=cmd_vc_gap, read_only=True)
