"use strict";
// The race card's "Others" bar (insights-race.js): the running total of every group outside the bars on show, so the
// chart accounts for the whole. insightsrace.py gives each week's total of every group (rest.total) and, for the groups
// never in the biggest top, their weekly counts (rest.events); the named bars are the series. Others in a week is the
// total less the named bars on show, so named bars and Others always add up to the total.
const INS_RACE_NOUN = { found: ["board", "boards"], domain: ["kind of work", "kinds of work"], company: ["company", "companies"] };
const insRaceNoun = (by, n) => INS_RACE_NOUN[by][n === 1 ? 0 : 1];
const INS_RACE_TOPS = [5, 8, 12, 20];

// The groups never in the top: [{name, n: running total per week}], from rest.events [[name, week, how many]].
function insRaceRestGroups(rest, weeks) {
  const found = new Map();
  for (const [name, week, count] of rest.events) {
    if (!found.has(name)) found.set(name, { name, n: new Array(weeks).fill(0) });
    found.get(name).n[week] += count;
  }
  for (const g of found.values()) for (let i = 1; i < weeks; i++) g.n[i] += g.n[i - 1];
  return [...found.values()];
}

// What Others stands for in week i, with `ranked` the named bars ({s: {name, n}}) on show then: its count, and the
// groups in it ({name, n, recent}: the week one last came in), the newest first.
function insRaceOthersAt(i, ranked, bars, restGroups, total) {
  const named = new Set(ranked);
  let v = total[i];
  for (const b of ranked) v -= b.s.n[i];
  const lastIn = g => { let j = i; while (j > 0 && g.n[j] === g.n[j - 1]) j--; return j; };
  const members = [...bars.filter(b => !named.has(b)).map(b => b.s), ...restGroups]
    .filter(g => g.n[i] > 0).map(g => ({ name: g.name, n: g.n[i], recent: lastIn(g) }))
    .sort((a, b) => b.recent - a.recent || b.n - a.n || a.name.localeCompare(b.name));
  return { v, members };
}
