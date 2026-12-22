"""Which links the page treats as an aggregator's (core.js jobSite) and so says plainly where they open: a job that came
in by an alert email keeps the alert site's link, and its card must not claim to open the company's own board. Run in
node on made-up links."""

import json
import shutil
import subprocess

import pytest

from .test_page_js import page_const, page_function


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_alert_site_s_link_is_told_apart_from_the_company_s_own_page(tmp_path):
    js = tmp_path / "sites.js"
    js.write_text(page_const("JOB_SITES") + "\n" + page_function("jobSite") + "\n"
                  + page_function("aggregatorTip") + """
const links = ["https://jobright.ai/jobs/info/abc123", "https://www.linkedin.com/jobs/view/1/", "https://de.indeed.com/viewjob?jk=1",
  "https://builtin.com/job/initech/1", "https://careers.initech.example/jobs/42", "https://boards.example.com/initech/jobs/1",
  "https://notjobright.ai.initech.example/jobs/1", "not a link", ""];
const alert = { via: "jobright-alert" }, board = { via: "greenhouse" };
console.log(JSON.stringify({
  sites: links.map(jobSite),
  tips: links.map(u => aggregatorTip(alert, u) !== ""),
  fromAlert: aggregatorTip(alert, links[0]).includes("from an alert email"),
  notFromAlert: aggregatorTip(board, links[0]).includes("alert email"),
}));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["sites"] == ["Jobright", "LinkedIn", "Indeed", "Built In", "", "", "", "", ""]
    assert got["tips"] == [s != "" for s in got["sites"]]  # a tip only where the link is an aggregator's
    assert got["fromAlert"] and not got["notFromAlert"]
