"""`jobwatch prompts`: every prompt jobwatch sends a model (promptbook.py), and your edits to them with their
versions (promptfiles.py): list, show, edit or set from a file, history, diff, restore and reset.

It reads the watchlist's path only, never loads it, so a watchlist with a mistake in it can't stop you fixing a
prompt."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from . import config, promptbook, promptfiles

SOURCES = {"default": "built-in", "edited": "edited", "watchlist": "edited in the watchlist"}


def _watchlist(args) -> Path:
    return config.find_config(args.config)


def _print_json(data):
    print(json.dumps(data, indent=2))


def cmd_prompts(args):
    """Dispatch `jobwatch prompts [ACTION]`: list when no action is given."""
    watchlist = _watchlist(args)
    action = args.action or "list"
    if action == "list":
        return _list(watchlist, args.format)
    name = args.name
    if action == "show":
        e = promptbook.entry(name)
        text = e.default if args.default else promptfiles.version_text(watchlist, name, args.version or "current")
        print(text)
        if not args.text_only:
            _fixed(e)
        return
    if action == "history":
        return _history(watchlist, name, args.format)
    if action == "diff":
        lines = promptfiles.diff(watchlist, name, args.a, args.b)
        print("\n".join(lines) if lines else "No difference.")
        return
    if action == "edit":
        return _say(name, promptfiles.save(watchlist, name, _edited(watchlist, name)))
    if action == "set":
        text = sys.stdin.read() if str(args.file) == "-" else Path(args.file).expanduser().read_text(encoding="utf-8")
        return _say(name, promptfiles.save(watchlist, name, text))
    if action == "restore":
        return _say(name, promptfiles.restore(watchlist, name, args.version))
    if action == "reset":
        return _say(name, promptfiles.reset(watchlist, name))
    if action == "forget":
        if not args.old and not args.version:
            raise SystemExit("Say which version to remove (forget NAME VERSION), or --old for all but the one in use.")
        got = promptfiles.forget(watchlist, name, args.version, old=args.old)
        gone = ", ".join(f"v{v}" for v in got["removed"])
        print(f"{name}: removed {gone} from the history for good." if gone else f"{name}: no old versions to remove.")
        return
    raise ValueError(f"unknown action {action!r}")


def _list(watchlist: Path, fmt: str):
    rows = promptfiles.listing(watchlist)
    if fmt == "json":
        return _print_json({"folder": str(promptfiles.folder(watchlist)), "prompts": rows})
    width = max(len(r["name"]) for r in rows)
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            print(f"\n{group}" if r is not rows[0] else group)
        mark = SOURCES[r["source"]] if r["edited"] or r["source"] != "default" else ""
        versions = f"{r['versions']} version{'s' * (r['versions'] != 1)}" if r["versions"] else ""
        tags = " · ".join(t for t in (mark, versions) if t)
        print(f"  {r['name']:<{width}}  {r['title']}" + (f"  [{tags}]" if tags else ""))
        if r["problem"]:
            print(f"  {'':<{width}}  ! {r['problem']}")
    print(f"\nEdits and their versions are kept in {promptfiles.folder(watchlist)}. "
          "`jobwatch prompts show NAME` prints one; `edit NAME` changes it.")


def _fixed(e: promptbook.Entry):
    """What an edit can't change, after the text (to stderr, so `show NAME > file` gets the text alone)."""
    parts = [f"{{{k}}} (fixed: {promptbook.FIXED_WHY[k]}):\n{v}" for k, v in e.fixed]
    if e.added:
        parts.append("Always sent after it (fixed):\n" + "\n".join(e.added))
    if e.request:
        parts.append(f"The request sent with it (fixed):\n{e.request}")
    if e.placeholders:
        parts.append("Keep " + ", ".join("{" + p + "}" for p in e.placeholders) + ": the data goes there.")
    if parts:
        print("\n--\n" + "\n\n".join(parts), file=sys.stderr)


def _history(watchlist: Path, name: str, fmt: str):
    promptbook.entry(name)
    versions = promptfiles.history(watchlist, name)
    if fmt == "json":
        return _print_json({"name": name, "versions": versions})
    if not versions:
        print(f"{name} has no versions yet: it is the built-in prompt" +
              (" or the watchlist's edit." if promptfiles.state(watchlist, name)["source"] == "watchlist" else "."))
        return
    for v in versions:
        what = "built-in prompt" if v["text"] is None else f"{len(v['text'].splitlines())} lines"
        came = f" (from v{v['from']})" if v.get("from") else ""
        print(f"v{v['v']:<3} {v['at']}  {v['action']}{came}: {what}")
    print(f"\nCompare: jobwatch prompts diff {name} 1 current; put one back: jobwatch prompts restore {name} 1")


def _edited(watchlist: Path, name: str) -> str:
    """The prompt opened in $VISUAL or $EDITOR (vi without either), and its text when the editor closes."""
    current = promptfiles.state(watchlist, name)["text"]
    root = promptfiles.folder(watchlist)
    root.mkdir(parents=True, exist_ok=True)
    draft = root / f".{name}.editing.txt"
    draft.write_text(current + "\n", encoding="utf-8")
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    try:
        subprocess.run([*shlex.split(editor), str(draft)], check=True)
        return draft.read_text(encoding="utf-8")
    finally:
        draft.unlink(missing_ok=True)


def _say(name: str, got: dict):
    if not got["changed"]:
        print(f"{name}: unchanged.")
    else:
        print(f"{name}: saved as version {got['version']}.")


def add_parser(sub):
    """`prompts` and its actions, on cli's subparsers."""
    p = sub.add_parser("prompts", help="every prompt jobwatch sends a model: list them, show, edit or set one from a "
                       "file, see its versions, compare two, restore one or reset it to the built-in text")
    acts = p.add_subparsers(dest="action", metavar="ACTION")
    a = acts.add_parser("list", help="every prompt, grouped, and which are edited (the default)")
    a.add_argument("--format", choices=["text", "json"], default="text")
    a = acts.add_parser("show", help="a prompt's text as it is sent (its fixed parts follow, on stderr)")
    a.add_argument("name", metavar="NAME")
    a.add_argument("--version", metavar="N", help="an older version (a number from history), or default")
    a.add_argument("--default", action="store_true", help="the built-in text")
    a.add_argument("--text-only", action="store_true", help="the text alone, without its fixed parts")
    a = acts.add_parser("edit", help="open the prompt in $VISUAL or $EDITOR and save what you write as a new version")
    a.add_argument("name", metavar="NAME")
    a = acts.add_parser("set", help="save a file's text (- for stdin) as the prompt, as a new version")
    a.add_argument("name", metavar="NAME")
    a.add_argument("file", metavar="FILE")
    a = acts.add_parser("history", help="the prompt's versions, oldest first")
    a.add_argument("name", metavar="NAME")
    a.add_argument("--format", choices=["text", "json"], default="text")
    a = acts.add_parser("diff", help="what changed between two versions (default: the built-in text and the "
                        "current one)")
    a.add_argument("name", metavar="NAME")
    a.add_argument("a", nargs="?", default="default", metavar="A", help="a version number, default or current")
    a.add_argument("b", nargs="?", default="current", metavar="B", help="a version number, default or current")
    a = acts.add_parser("restore", help="put an older version back (as a new version)")
    a.add_argument("name", metavar="NAME")
    a.add_argument("version", metavar="N", help="the version number, from history")
    a = acts.add_parser("reset", help="go back to the built-in prompt (kept as a version too)")
    a.add_argument("name", metavar="NAME")
    a = acts.add_parser("forget", help="remove a version from the history for good (its text leaves the file), or "
                        "every old one with --old; the version in use stays")
    a.add_argument("name", metavar="NAME")
    a.add_argument("version", nargs="?", metavar="N", help="the version number, from history")
    a.add_argument("--old", action="store_true", help="every version but the one in use")
    p.set_defaults(func=cmd_prompts, needs_config=False, format="text")
