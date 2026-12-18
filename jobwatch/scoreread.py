"""A stored fit score as it is read: what the scorer's mistakes put into it taken out, with no model call."""

from __future__ import annotations

from . import degrees, quotedrop, softtraits


def as_read(fit: dict | None, education: tuple) -> dict | None:
    """The fit with the unfound-quote downgrades undone (quotedrop.py), the degree requirements `education` meets
    counted as met (degrees.py) and the soft traits left out (softtraits.py). Degrees go before soft traits: the
    number is worked out again only from the rows the scorer counted, soft ones included."""
    return softtraits.reconcile(degrees.reconcile(quotedrop.reconcile(fit), education))
