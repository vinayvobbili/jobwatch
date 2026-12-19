"use strict";
// A job found closed while Today shows it (a posting read, Apply's look, a read that finished) leaves at once, with a
// toast that says why and an Undo. It is kept on its company's page, marked closed. Only a new or shown job goes: a
// queued one stays where it is, marked. True when the job left.
function leaveIfShut(job) {
  if (tab !== "today" || !closedState(job) || !["new", "shown"].includes(job.status)) return false;
  if (!todayJobs.some(j => j.key === job.key) && !STAYING.has(job.key)) return false;
  todayJobs = todayJobs.filter(j => j.key !== job.key);
  STAYING.delete(job.key);
  leave(document.getElementById("job-" + job.key), -1).then(() => {
    if (todayJobs.length && !main.querySelector(JOB_ROWS)) drawToday();
    else sayToday();
  });
  toast(`🚫 ${job.title} at ${job.company} is not accepting applications, so it left Today. It is kept on the ` +
    "company's page.", async () => {
    await api("/api/prepare/open", { key: job.key, did: "reopen" });
    render();
  }, "", "Undo", 10000);
  return true;
}
