"""A posting is scanned for an agency's wording once, not on every pass over the table."""

from jobwatch import agencyfirm
from jobwatch.models import Job

AGENCY = "Our client, a bank in Springfield, needs a Python developer. W2 or C2C, 6 month contract. " * 3
PLAIN = "Build and run machine learning services for our own products. " * 20


def job(text: str) -> Job:
    return Job(source="greenhouse", company="initech", id="1", title="Engineer", url="https://boards.example/1",
               locations=["Springfield"], description=text)


def test_each_posting_is_scanned_once_and_answers_as_before(monkeypatch):
    scans = []
    real = agencyfirm._scan_agency_wording
    monkeypatch.setattr(agencyfirm, "_scan_agency_wording", lambda text: scans.append(1) or real(text))
    agencyfirm._WORDING_KEPT.clear()
    asked = [agencyfirm.staffing_evidence(job(t)) for t in (AGENCY, PLAIN, AGENCY, PLAIN, AGENCY)]
    assert len(scans) == 2                                   # one scan per different posting
    assert asked[0] is not None and asked[0] == asked[2] == asked[4] and asked[1] is None is asked[3]
    rule, wording, around = asked[0]
    assert rule == "text" and wording in around
    for text in (AGENCY, PLAIN):                             # the kept answer is the scan's own
        m, kept = real(f"Engineer\n{text}"), agencyfirm._agency_wording(f"Engineer\n{text}")
        assert (m is None) == (kept is None)
        assert m is None or (m.group(0), m.start(), m.end()) == (kept.group(0), kept.start(), kept.end())
