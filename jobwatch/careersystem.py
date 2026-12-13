"""Which careers system a company's pages run on, for one whose board jobwatch can't watch yet: told by the hosts
and script addresses the pages carry. A name, never a claim that the board can be read.

A link to a board jobwatch does read is told by sources.detect; the marks here are for the rest, and for career-site
front ends, which come first: one can front another system."""

from __future__ import annotations

from . import sources

# (what its pages carry, what it is called)
_FRONTS = (
    (("phenompeople.com", "phenom.com/", "cdn.phenom"), "Phenom"),
    (("talentbrew", "radancy"), "TalentBrew (Radancy)"),
    (("jibecdn.com", "jibeapply"), "Jibe"),
    (("rmkcdn.successfactors", "successfactors.com", "successfactors.eu", "jobs2web"), "SAP SuccessFactors"),
    (("brassring.com",), "BrassRing"),
    (("dejobs.org", "directemployers"), "DirectEmployers"),
    (("clearcompany.com",), "ClearCompany"),
    (("breezy.hr",), "Breezy"),
    (("jazz.co", "applytojob.com"), "JazzHR"),
)
_MARKS = (*_FRONTS, *(((host,), name) for host, name in sources.UNREAD_ATS.items()))


def of(*texts: str) -> str:
    """The system named by the addresses in these pages or links ("" when none is)."""
    text = "\n".join(t for t in texts if t)
    low = text.lower()
    if named := next((name for marks, name in _MARKS if any(m in low for m in marks)), ""):
        return named
    for link in sources._HREF.findall(text.replace("\\/", "/")):
        if found := sources.detect(link):
            return found[0].capitalize()
    return ""
