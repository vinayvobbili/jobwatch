"""Follow-up days in Apple Reminders (macOS only; off unless the watchlist says `follow_ups: reminders`).

An application with a follow-up day gets one reminder, "Follow up: Company — Role", due that day at 9:00 with an
alert, when there is something to do: its stage is live (screening, interviewing, offer; snoozed or not) or, at
applied, its next step is an action, not a wait ("Wait for the recruiter", "no action" and the like). A snoozed
applied one gets none (`follow_ups: reminders-all` makes one for every open application). The notes hold the next
step, the posting's link and a marker line, `jobwatch:<key>`, which is how the reminder is found again. Change or
clear the day, or an application stops qualifying (closed, snoozed, next step cleared), and the reminder moves or is
deleted. Reminders without the marker are never touched. One a person
completes by hand for the same day stays completed: it isn't made again.

Reminders is driven through osascript and JXA, so nothing is installed: through EventKit when whatever runs
jobwatch has full access to Reminders (a second), else through the app's scripting (minutes with a few hundred
reminders), for which the first run asks macOS for permission to control Reminders. A failure never stops what the
person was doing: it prints one line, once.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime

from . import copymark
from .comps import LIVE
from .quiet import snoozed_until, uncontacted
from .store import ENDED, IN_PROGRESS, Store
from .watch import quiet_applications

DUE_HOUR = 9
LOCK_WAIT = 60.0  # how long one jobwatch waits for another to finish writing Reminders
SLOW = ("Reminders was read through the app's scripting, which can take minutes: full access under System Settings > "
        "Privacy & Security > Reminders makes it a second")
MARKER = "jobwatch:"  # a notes line, then the application's key; one-offs carry none and are never synced
PERMISSION_HELP = ("jobwatch couldn't reach Reminders: turn on System Settings > Privacy & Security > Automation > "
                   "(your terminal or jobwatch's app) > Reminders, and check Privacy & Security > Reminders")

_warned = False


class RemindersError(Exception):
    """A failure to report as one plain line."""


# Each script reads ARGS (a JSON object spliced in as a literal) and prints one JSON value.
_PRELUDE = "const app = Application('Reminders'); app.includeStandardAdditions = true;\nconst ARGS = %s;\n"

# Every reminder whose notes carry the marker, in any list, open or completed: found[key] = [h], each h holding one
# reminder: done, due, title(), notes(), update(item), remove(). book.create(item) makes a new one.
#
# EventKit does it when macOS has given full Reminders access to whatever runs jobwatch: one fetch hands over every
# reminder whole, in under a second. The app's scripting dictionary is the way in without it. There each question about
# a filtered list filters it again, which over a few hundred iCloud reminders takes minutes, longer than a mark waits.
_FIND = """
const keyIn = body => { const m = /^jobwatch:(\\S+)$/m.exec(body || ''); return m ? m[1] : null; };
const found = {};
function hold(key, h) { (found[key] = found[key] || []).push(h); }

function throughEventKit() {
  const store = $.EKEventStore.alloc.init;
  let answer = null;
  const every = store.predicateForRemindersInCalendars($());
  store.fetchRemindersMatchingPredicateCompletion(every, all => { answer = all; });
  const until = Date.now() + 60000;
  while (answer === null && Date.now() < until) {
    $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.02));
  }
  const all = answer === null ? null : ObjC.unwrap(answer);
  if (!all) throw new Error("Reminders didn't answer");  // read as "there are none", every one would be made again
  const calendar = $.NSCalendar.currentCalendar;
  const epoch = parts => parts.isNil() || calendar.dateFromComponents(parts).isNil() ? null
    : Math.floor(calendar.dateFromComponents(parts).timeIntervalSince1970);
  function fill(r, it) {
    const when = new Date(it.due * 1000), parts = $.NSDateComponents.alloc.init;
    parts.calendar = calendar;
    parts.year = when.getFullYear(); parts.month = when.getMonth() + 1; parts.day = when.getDate();
    parts.hour = when.getHours(); parts.minute = when.getMinutes();
    r.title = it.title;
    r.notes = it.notes;
    r.dueDateComponents = parts;
    r.alarms = $.NSArray.arrayWithObject($.EKAlarm.alarmWithRelativeOffset(0));
    save(err => store.saveReminderCommitError(r, true, err));
  }
  function save(write) {
    const err = Ref();
    if (!write(err)) throw new Error('could not save: ' + ObjC.unwrap(err[0].localizedDescription));
  }
  for (const r of all) {
    const key = keyIn(ObjC.unwrap(r.notes));
    if (!key) continue;
    hold(key, {done: Boolean(r.completed), due: epoch(r.dueDateComponents),
      title: () => ObjC.unwrap(r.title) || '', notes: () => ObjC.unwrap(r.notes) || '',
      update: it => fill(r, it), remove: () => save(err => store.removeReminderCommitError(r, true, err))});
  }
  return {via: 'eventkit', create: it => {
    const r = $.EKReminder.reminderWithEventStore(store);
    r.calendar = store.defaultCalendarForNewReminders;
    fill(r, it);
  }};
}

// Ids, notes, states and days are separate questions, and their answers pair up by position: a reminder added or
// deleted between two of them shifts one list against another, and another application's reminder gets rewritten.
// So a read counts only when the ids are the same before and after it; otherwise it is made again.
function snapshot(q) {
  let why = 'the list kept changing';
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const ids = q.id();
      if (!ids.length) return {ids};
      const bodies = q.body(), done = q.completed(), dues = q.dueDate();
      if (JSON.stringify(q.id()) === JSON.stringify(ids)) return {ids, bodies, done, dues};
    } catch (e) {
      why = e.message;  // a match deleted while its list was being answered
    }
  }
  throw new Error("couldn't read Reminders in one piece (" + why + '); `jobwatch reminders sync` catches up');
}

function throughScripting() {
  for (const l of app.lists()) {
    const read = snapshot(l.reminders.whose({body: {_contains: 'jobwatch:'}}));
    for (let i = 0; i < read.ids.length; i++) {
      const key = keyIn(read.bodies[i]);
      if (!key) continue;
      const r = l.reminders.byId(read.ids[i]), due = read.dues[i];
      hold(key, {done: read.done[i], due: due ? Math.floor(due.getTime() / 1000) : null,
        title: () => r.name(), notes: () => r.body() || '',
        update: it => {
          const when = new Date(it.due * 1000);
          r.name = it.title; r.body = it.notes; r.dueDate = when; r.remindMeDate = when;
        },
        remove: () => app.delete(r)});
    }
  }
  return {via: 'scripting', create: it => {
    const when = new Date(it.due * 1000);
    app.defaultList().reminders.push(app.Reminder({name: it.title, body: it.notes, dueDate: when, remindMeDate: when}));
  }};
}

ObjC.import('EventKit');
const book = Number($.EKEventStore.authorizationStatusForEntityType(1)) === 3 ? throughEventKit() : throughScripting();
"""

SYNC_BODY = _FIND + """
const out = {created: 0, moved: 0, deleted: 0, kept: 0, skipped: 0, plan: [], via: book.via};
// every write goes through here, so a dry run can say what it would do and do none of it
function act(count, what, title, due, write) {
  out[count]++;
  out.plan.push({what: what, title: title, due: due});
  if (!ARGS.dry) write();
}
// a reminder is changed or deleted only when its own notes, read now, still carry this application's line
function mine(h, key) {
  try {
    if (keyIn(h.notes()) === key) return true;
  } catch (e) {}  // deleted since it was read
  out.skipped++;
  return false;
}
const want = {};
for (const it of ARGS.items) want[it.key] = true;
for (const it of ARGS.items) {
  const have = found[it.key] || [];
  const unfinished = have.filter(h => !h.done);
  const open = unfinished.filter(h => mine(h, it.key));
  if (unfinished.length && !open.length) continue;  // what was read doesn't hold: make nothing on top of it
  if (open.length) {
    const h = open[0];
    const same = h.due === it.due && h.title() === it.title && h.notes() === it.notes;
    if (same) { out.kept++; } else { act('moved', 'update', it.title, it.due, () => h.update(it)); }
    for (const extra of open.slice(1)) {
      act('deleted', 'delete the extra', extra.title(), extra.due, () => extra.remove());
    }
  } else if (have.some(h => h.due === it.due)) {
    out.kept++;  // finished by hand for this day: leave it
  } else {
    act('created', 'create', it.title, it.due, () => book.create(it));
  }
}
for (const key of Object.keys(found)) {
  if (want[key] || !(ARGS.prune || ARGS.drop.includes(key))) continue;
  for (const h of found[key]) {
    if (mine(h, key)) act('deleted', h.done ? 'delete the finished' : 'delete', h.title(), h.due, () => h.remove());
  }
}
JSON.stringify(out);
"""

ONCE_BODY = """
const due = new Date(ARGS.due * 1000);
const props = {name: ARGS.title, dueDate: due, remindMeDate: due};
if (ARGS.notes) props.body = ARGS.notes;
app.defaultList().reminders.push(app.Reminder(props));
JSON.stringify({title: ARGS.title, due: ARGS.due});
"""


def build_script(body: str, args: dict) -> str:
    """The JXA source: the prelude with `args` as JSON, then `body`."""
    return _PRELUDE % json.dumps(args) + body


def run_script(script: str, timeout: int = 120) -> dict:
    """Run JXA through osascript and return the JSON it printed."""
    if why := copymark.reason():  # the callers below print and stop before this; this is the last line of defence
        raise RemindersError(f"Reminders not touched: {why}")
    try:
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], check=False, capture_output=True,
                              text=True, timeout=timeout)
    except FileNotFoundError:
        raise RemindersError("osascript isn't available") from None
    except subprocess.TimeoutExpired:
        raise RemindersError("Reminders didn't answer in time") from None
    if proc.returncode != 0:
        err = proc.stderr.strip()
        if "-1743" in err or "not allowed" in err.lower() or "not authorized" in err.lower():
            raise RemindersError(PERMISSION_HELP)
        line = err.splitlines()[-1] if err else "osascript failed"
        raise RemindersError(line.split("Error: ", 1)[-1].replace("execution error: ", ""))
    try:
        return json.loads(proc.stdout)
    except ValueError:
        raise RemindersError(f"unexpected output from osascript: {proc.stdout.strip()[:80]!r}") from None


def enabled(cfg) -> bool:
    """Reminders sync is on: the watchlist asks for it and this is a Mac."""
    return cfg.follow_ups in ("reminders", "reminders-all") and sys.platform == "darwin"


def due_epoch(day: str) -> int:
    """9:00 local time on a YYYY-MM-DD day, in epoch seconds."""
    return int(datetime.combine(date.fromisoformat(day), datetime.min.time()).replace(hour=DUE_HOUR).timestamp())


# A next step that is a wait, not something to do: it starts with one of these words ("None; let it go" included),
# or says one of the phrases anywhere. "none" mid-sentence doesn't count ("follow up through Pooja if none").
WAITING = re.compile(r"^\W*(wait|waiting|waits|await|awaiting|awaits|passive|no action|none)\b|"
                     r"\b(hear back|hearing back|no action|passive)\b", re.IGNORECASE)


def waiting(next_step: str | None) -> bool:
    """The next step is a wait (or empty), so there's nothing for the person to do."""
    text = (next_step or "").strip()
    return not text or bool(WAITING.search(text))


def item(job, rec: dict, everything: bool = False, q: dict | None = None) -> dict | None:
    """What the reminder for this application should be, or None when it should have none: it isn't open, has no
    follow-up day, or has nothing to do. A live stage (screening, interviewing, offer) always has something, snoozed
    or not; an applied one needs a next step that is an action, not a wait, and isn't cold (`q`: its quiet.assess).
    everything: every open one with a day."""
    if rec["status"] not in IN_PROGRESS or not rec.get("follow_up"):
        return None
    if not everything and rec["status"] not in LIVE and (
            snoozed_until(rec) or waiting(rec.get("next_step")) or (q and q["cold"]) or uncontacted(rec)):
        return None
    notes = [rec["next_step"]] if rec.get("next_step") else []
    if job.url:
        notes.append(job.url)
    notes.append(MARKER + job.key)
    return {"key": job.key, "title": f"Follow up: {job.display_company} — {job.title}",
            "due": due_epoch(rec["follow_up"]), "notes": "\n".join(notes)}


@contextmanager
def _one_at_a_time(store: Store):
    """Held from reading the applications until Reminders is written. The page, the command line and the MCP server
    are separate processes: two that read Reminders before either has written would each make the same reminder, and
    one working from older days would put them back."""
    try:
        import fcntl
    except ImportError:  # Windows: there is no Reminders there either
        yield
        return
    with open(f"{store.path}.reminders-lock", "a") as handle:  # closing it lets the lock go
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise RemindersError("another jobwatch is still writing Reminders; "
                                         "`jobwatch reminders sync` catches up") from None
                time.sleep(0.2)
        yield


def _apply(items: list[dict], drop: list[str], prune: bool, dry: bool = False) -> dict:
    # each change takes Reminders a few seconds, so a full sync after many changes needs far longer than one mark
    return run_script(build_script(SYNC_BODY, {"items": items, "drop": drop, "prune": prune, "dry": dry}),
                      timeout=900 if prune else 120)


def left_alone(count: int) -> str:
    return (f"{count} reminder{'s' * (count != 1)} left alone: Reminders changed while it was being read; "
            "`jobwatch reminders sync` catches up")


def _warn(exc: Exception) -> None:
    """The one plain line, the first time only: a refused permission would otherwise repeat on every change."""
    global _warned
    if not _warned:
        _warned = True
        print(f"jobwatch: follow-up reminders skipped: {exc}", file=sys.stderr)


def refresh(cfg, store: Store, keys: list[str], gone: tuple[str, ...] = ()) -> None:
    """Make Reminders match these applications' follow-up days, after they changed. Does nothing when it's off, and
    never raises: it is called inside marking, snoozing and the page, which must not fail over a reminder.
    gone: keys that no longer name a job of their own (merged into another), whose reminders are deleted."""
    if not enabled(cfg) or not keys:
        return
    if copymark.reason():
        print(copymark.said(f"Reminders: would update the follow-up of {len(set(keys))} application(s)"))
        return
    try:
        with _one_at_a_time(store):
            items, drop = [], list(gone)
            rows = [store.find(key) for key in dict.fromkeys(keys)]
            found = quiet_applications(cfg, store, rows)
            for job, rec in rows:
                if want := item(job, rec, cfg.follow_ups == "reminders-all", found.get(job.key)):
                    items.append(want)
                else:
                    drop.append(job.key)
            done = _apply(items, drop, prune=False)
        if done.get("skipped"):
            _warn(RemindersError(left_alone(done["skipped"])))
    except (RemindersError, KeyError, ValueError, OSError) as e:
        _warn(e)


def sync(cfg, store: Store, dry_run: bool = False) -> dict:
    """Make Reminders match every follow-up now: create the missing, move the changed, delete the ones whose
    application is closed, has no day, no longer qualifies or is gone. Idempotent. Returns counts: created, moved,
    deleted, kept, skipped, and `plan`, each write as {what, title, due}. dry_run: only reads, and plans.
    Raises RemindersError (the command prints it); off or not a Mac: nothing happens."""
    if not enabled(cfg):
        return {"created": 0, "moved": 0, "deleted": 0, "kept": 0}
    if copymark.reason():
        print(copymark.said("Reminders: would make them match every follow-up day"))
        return {"created": 0, "moved": 0, "deleted": 0, "kept": 0}
    everything = cfg.follow_ups == "reminders-all"
    with _one_at_a_time(store):
        found = quiet_applications(cfg, store)
        items = [want for job, rec in store.jobs((*IN_PROGRESS, *ENDED), include_closed=True)
                 if (want := item(job, rec, everything, found.get(job.key)))]
        return _apply(items, [], prune=True, dry=dry_run)


def sync_quietly(cfg, store: Store) -> None:
    """sync for places that go on whatever happens (the page starting)."""
    try:
        if sync(cfg, store).get("via") == "scripting":
            print(f"jobwatch: {SLOW}", file=sys.stderr)
    except (RemindersError, OSError) as e:
        _warn(e)


def add_once(title: str, due: datetime, notes: str = "") -> dict:
    """A one-off reminder from the page's bell: title, a day and time, an optional note. Not tied to a follow-up day,
    so a sync leaves it alone. Raises RemindersError."""
    if not title.strip():
        raise RemindersError("a reminder needs a title")
    if sys.platform != "darwin":
        raise RemindersError("reminders need macOS")
    if copymark.reason():
        print(copymark.said(f"Reminder: {title.strip()}, due {due:%Y-%m-%d %H:%M}"))
        return {}
    return run_script(build_script(ONCE_BODY, {"title": title.strip(), "due": int(due.timestamp()),
                                               "notes": notes.strip()}))
