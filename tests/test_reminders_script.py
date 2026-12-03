"""The script that makes Reminders match, run under node against a made-up Reminders: through EventKit, through the
app's scripting, and with reminders changing while they are being read."""

import json
import shutil
import subprocess

import pytest

from jobwatch import reminders

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# argv: the script, then the world: {status, reminders: [{id, title, notes, due, done}], and what goes wrong}.
# vanish: {question n: id}, deleted just before the n-th question put to a filtered list is answered; jumbled: [n],
# the questions answered in another order than the rest; silent: EventKit hands back nothing; refuse: it won't save.
FAKE = r"""
const fs = require('fs'), vm = require('vm');
const world = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
let writes = 0, asked = 0, made = 0;

function find(id) {
  const r = world.reminders.find(x => x.id === id);
  if (!r) throw new Error("Can't get object.");
  return r;
}
function remove(id) { find(id); world.reminders = world.reminders.filter(r => r.id !== id); }
function add(fields) { world.reminders.push(Object.assign({id: 'new-' + ++made, done: false}, fields)); }

// the app's scripting: each question filters the list again
function ask(column) {
  asked++;
  const gone = (world.vanish || {})[asked];
  if (gone) remove(gone);
  const answer = world.reminders.filter(r => (r.notes || '').includes('jobwatch:')).map(column);
  return (world.jumbled || []).includes(asked) ? answer.reverse() : answer;
}
const fields = {name: 'title', body: 'notes', dueDate: 'due', remindMeDate: 'alarm'};
const specifier = id => new Proxy({}, {
  get: (_, what) => what === 'theId' ? id : () => find(id)[fields[what]],
  set: (_, what, value) => {
    writes++;
    find(id)[fields[what]] = value.getTime ? value.getTime() / 1000 : value;
    return true;
  },
});
const list = {reminders: {
  byId: specifier,
  whose: () => ({
    id: () => ask(r => r.id), body: () => ask(r => r.notes), completed: () => ask(r => r.done),
    dueDate: () => ask(r => r.due === null ? null : new Date(r.due * 1000)),
  }),
}};
const app = {
  lists: () => [list],
  delete: s => { writes++; remove(s.theId); },
  Reminder: props => props,
  defaultList: () => ({reminders: {push: p => {
    writes++;
    add({title: p.name, notes: p.body, due: p.dueDate.getTime() / 1000, alarm: p.remindMeDate.getTime() / 1000});
  }}}),
};

// EventKit
const nil = {isNil: () => true};
function parts(due) {
  if (due === null) return nil;
  const d = new Date(due * 1000);
  return {isNil: () => false, year: d.getFullYear(), month: d.getMonth() + 1, day: d.getDate(), hour: d.getHours(),
          minute: d.getMinutes()};
}
const date = p => ({isNil: () => false,
                    timeIntervalSince1970: new Date(p.year, p.month - 1, p.day, p.hour, p.minute).getTime() / 1000});
const object = r => ({id: r.id, title: r.title, notes: r.notes, completed: r.done, dueDateComponents: parts(r.due)});
function allowed(err) {
  if (world.refuse) { err[0] = {localizedDescription: 'the list is read only'}; return false; }
  writes++;
  return true;
}
const store = {
  defaultCalendarForNewReminders: 'Reminders',
  predicateForRemindersInCalendars: () => 'every reminder',
  fetchRemindersMatchingPredicateCompletion: (_, done) => done(world.silent ? nil : world.reminders.map(object)),
  saveReminderCommitError: (r, commit, err) => {
    if (!allowed(err)) return false;
    const p = r.dueDateComponents;
    const saved = {title: r.title, notes: r.notes, due: date(p).timeIntervalSince1970};
    if (r.alarms) saved.alarm = saved.due + r.alarms[0].offset;
    if (r.id) Object.assign(find(r.id), saved); else add(saved);
    return true;
  },
  removeReminderCommitError: (r, commit, err) => { if (!allowed(err)) return false; remove(r.id); return true; },
};
const $ = Object.assign(() => nil, {
  EKEventStore: {authorizationStatusForEntityType: () => world.status, alloc: {init: store}},
  EKReminder: {reminderWithEventStore: () => ({})},
  EKAlarm: {alarmWithRelativeOffset: offset => ({offset})},
  NSArray: {arrayWithObject: x => [x]},
  NSCalendar: {currentCalendar: {dateFromComponents: date}},
  NSDateComponents: {alloc: {get init() { return {isNil: () => false}; }}},
});
const ObjC = {import: () => {}, unwrap: x => x === nil ? undefined : x};

const context = {$, ObjC, Ref: () => [], Application: () => app};
let result;
try {
  result = {out: JSON.parse(vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), context))};
} catch (e) {
  result = {error: e.message};
}
console.log(JSON.stringify(Object.assign(result, {reminders: world.reminders, writes, asked})));
"""

EVENTKIT, SCRIPTING = 3, 0  # what EventKit says of the access it has: full, or not yet asked
BOTH = pytest.mark.parametrize("status", [EVENTKIT, SCRIPTING], ids=["eventkit", "scripting"])
DAY, LATER = reminders.due_epoch("2026-11-20"), reminders.due_epoch("2026-11-24")


def item(key, company, due=DAY):
    return {"key": key, "title": f"Follow up: {company} — Platform Engineer", "due": due,
            "notes": f"check for a reply\njobwatch:{key}"}


def reminder(rid, key, company, due=DAY, done=False):
    it = item(key, company, due)
    return {"id": rid, "title": it["title"], "notes": it["notes"], "due": due, "done": done}


@pytest.fixture
def run(tmp_path):
    (tmp_path / "fake.js").write_text(FAKE)

    def go(status, held, items, drop=(), prune=True, dry=False, **wrong):
        args = {"items": items, "drop": list(drop), "prune": prune, "dry": dry}
        (tmp_path / "script.js").write_text(reminders.build_script(reminders.SYNC_BODY, args))
        (tmp_path / "world.json").write_text(json.dumps({"status": status, "reminders": held, **wrong}))
        proc = subprocess.run(["node", "fake.js", "script.js", "world.json"], cwd=tmp_path, check=True,
                              capture_output=True, text=True, timeout=60)
        return json.loads(proc.stdout)

    return go


def titled(result):
    return sorted((r["title"].split(" — ")[0].removeprefix("Follow up: "), r["due"]) for r in result["reminders"])


def a_bit_of_everything():
    """Held and wanted: one right, one on an old day with a surplus copy, one finished by hand for its day, one
    missing, one whose application no longer wants it, and one that is nobody's but the person's."""
    mine = {"id": "mine", "title": "Buy stamps", "notes": "", "due": DAY, "done": False}
    held = [reminder("a", "k:initech", "Initech"), reminder("b", "k:globex", "Globex"),
            reminder("b2", "k:globex", "Globex"), reminder("c", "k:umbrella", "Umbrella", done=True),
            reminder("d", "k:hooli", "Hooli"), mine]
    items = [item("k:initech", "Initech"), item("k:globex", "Globex", LATER), item("k:umbrella", "Umbrella"),
             item("k:soylent", "Soylent")]
    return held, items


@BOTH
def test_a_sync_makes_reminders_match(run, status):
    held, items = a_bit_of_everything()
    got = run(status, held, items)
    assert got["out"]["via"] == ("eventkit" if status == EVENTKIT else "scripting")
    assert {k: got["out"][k] for k in ("created", "moved", "deleted", "kept", "skipped")} == {
        "created": 1, "moved": 1, "deleted": 2, "kept": 2, "skipped": 0}
    assert titled(got) == [("Buy stamps", DAY), ("Globex", LATER), ("Initech", DAY), ("Soylent", DAY),
                           ("Umbrella", DAY)]
    new = next(r for r in got["reminders"] if "Soylent" in r["title"])
    assert new["alarm"] == DAY and new["notes"] == "check for a reply\njobwatch:k:soylent"
    again = run(status, got["reminders"], items)
    assert again["writes"] == 0 and again["out"]["kept"] == 4


@BOTH
def test_a_refresh_leaves_other_applications_alone_and_drops_what_is_dropped(run, status):
    held, _ = a_bit_of_everything()
    got = run(status, held, [], drop=["k:hooli"], prune=False)
    assert got["writes"] == 1 and "d" not in [r["id"] for r in got["reminders"]]


@BOTH
def test_a_dry_run_writes_nothing_and_says_what_it_would(run, status):
    held, items = a_bit_of_everything()
    got = run(status, held, items, dry=True)
    assert got["writes"] == 0 and got["reminders"] == held
    assert sorted(s["what"] for s in got["out"]["plan"]) == ["create", "delete", "delete the extra", "update"]


@pytest.mark.parametrize("question", [2, 3, 4, 5])
def test_one_deleted_while_the_list_is_read_shifts_nothing_onto_another(run, question):
    # ids, notes, states and days are asked for one after another: after the first goes, the later answers are one
    # short, and by position Globex's reminder would be given Initech's notes
    held = [reminder("z", "k:hooli", "Hooli"), reminder("a", "k:initech", "Initech"),
            reminder("b", "k:globex", "Globex")]
    items = [item("k:initech", "Initech", LATER), item("k:globex", "Globex", LATER)]
    got = run(SCRIPTING, held, items, prune=False, vanish={str(question): "z"})
    assert "error" not in got and titled(got) == [("Globex", LATER), ("Initech", LATER)]
    assert {r["id"]: r["notes"].splitlines()[-1] for r in got["reminders"]} == {
        "a": "jobwatch:k:initech", "b": "jobwatch:k:globex"}


def test_a_list_that_never_holds_still_is_not_written_to(run):
    held = [reminder(f"x{n}", f"k:{n}", "Hooli") for n in range(4)] + [reminder("a", "k:initech", "Initech")]
    got = run(SCRIPTING, held, [item("k:initech", "Initech", LATER)], vanish={"2": "x0", "7": "x1", "12": "x2"})
    assert "couldn't read Reminders in one piece" in got["error"] and got["writes"] == 0


def test_a_reminder_is_only_changed_when_its_own_notes_name_the_application(run):
    # the notes come back in another order than the ids: nothing is rewritten, deleted or made on the strength of it
    held = [reminder("a", "k:initech", "Initech"), reminder("b", "k:globex", "Globex")]
    items = [item("k:initech", "Initech", LATER), item("k:globex", "Globex", LATER)]
    got = run(SCRIPTING, held, items, jumbled=[2])
    assert got["writes"] == 0 and got["reminders"] == held and got["out"]["skipped"] == 2


def test_eventkit_handing_back_nothing_is_not_read_as_having_none(run):
    got = run(EVENTKIT, [reminder("a", "k:initech", "Initech")], [item("k:initech", "Initech")], silent=True)
    assert "didn't answer" in got["error"] and got["writes"] == 0


def test_eventkit_refusing_a_change_is_reported(run):
    got = run(EVENTKIT, [], [item("k:initech", "Initech")], refuse=True)
    assert "could not save: the list is read only" in got["error"]
