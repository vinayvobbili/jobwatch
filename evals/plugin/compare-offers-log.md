# compare-offers eval: tuning log

One line per try: the change, runs passed out of runs, cost at list price, kept or dropped. The grader and the case
are never edited to raise a score. The five held-back cases (held-offers-1 to 5) were written before the first try
and are run only once, at the end.

Earlier tries (12/5, same case, 10 to 20 runs each): base 2/10; get_comps facts stated plainly 8/10 then 6/10;
negotiation, final-round and pay-gap unknowns 12/20; a skill instruction 2/10 (dropped).

12/6, 10 runs each, 3 at once, about 80 s a batch:
- base (main as is): 4/10, $3.98.
- try 1: a `cannot_conclude` list in get_comps (size from stage, decision dates, who has an offer, moved
  negotiation, hand-made pay gaps, the ranking's fit gaps): 2/10, $4.41. Dropped. The judge's reasons moved from
  invented facts to misreadings of ranges ("at the top", "certain"), which no result line can prevent.
- held-back five, run once on the unchanged code: 4/5 passed, $1.62. The main case is the harder one: it has many
  live processes to misread, the held worlds mostly have two or three.
Spend stopped there (task limit about $12).
