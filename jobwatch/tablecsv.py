"""CSV files for a spreadsheet: a header row and one row each, as the Insights export, `jobwatch rejections --csv`
and the page's table view write them.

A cell that starts like a formula is written with a ' in front: a posting's title or a note is someone else's text, and
a spreadsheet would run `=...`, `+...`, `-...` or `@...` as a formula when the file is opened."""

from __future__ import annotations

import csv
import io

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def cell(value):
    """A value as it is written: nothing for None, text that would run as a formula quoted; numbers as they are."""
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    return value


def to_csv(columns, rows) -> str:
    """The text of a CSV file: `columns` is the header row, each of `rows` a list of values in the same order."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([cell(c) for c in columns])
    w.writerows([[cell(v) for v in row] for row in rows])
    return out.getvalue()
