"use strict";
// Today's Where chip for your own area, named after the first place in filters.locations: the jobs in one of your
// places however they're worked (on-site, hybrid, or remote that names the place). A view only: the saved filters
// still decide what's on Today.

// The watchlist's places other than "remote", as written; [] with none (then there's no chip).
function localPlaces() {
  return (settings.filters?.locations || []).map(p => String(p).trim()).filter(p => p && p.toLowerCase() !== "remote");
}
// Whether one of the job's places names one of yours, as a whole word ("CO" isn't in "Tacoma"). A bare or nationwide
// "Remote", another city's job (one let in by filters.nearby_offices too) and a job with no place given aren't local.
function inLocalArea(j, places = localPlaces()) {
  const named = places.map(p => new RegExp(`(?<![\\p{L}\\p{N}])${p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}\\p{N}])`, "iu"));
  return (j.locations || []).some(loc => named.some(re => re.test(loc)));
}
// The Where chips: [value, label], with yours last when the watchlist names a place.
function whereChoices() {
  const [town] = localPlaces();
  return [["any", "Any"], ["remote", "Remote"], ["onsite", "On-site or hybrid"], ...(town ? [["local", town]] : [])];
}
// The choice this browser kept; one for your area falls back to Any once the watchlist names no place.
const keptWhere = where => where === "local" && !localPlaces().length ? "any" : where;
