"""The CSV a spreadsheet opens: what the table view downloads, and the guard against someone else's text running there
as a formula."""

import csv
import io
import json

from jobwatch import tablecsv

from .conftest import TOKEN, request


def test_the_page_s_table_comes_back_as_a_file_with_no_live_formula(server):
    send = {"name": "today", "columns": ["Title", "Fit", "Note"],
            "rows": [['=HYPERLINK("x")', 81, None], ["Engineer, Data", -3.5, "@here\nand a second line"]]}
    status, body = request(server, "POST", "/api/table/csv", send, headers={"X-Jobwatch-Token": TOKEN})
    made = json.loads(body)
    assert status == 200 and made["name"].startswith("jobwatch-today-") and made["name"].endswith(".csv")
    assert list(csv.reader(io.StringIO(made["csv"]))) == [
        ["Title", "Fit", "Note"],
        ["'=HYPERLINK(\"x\")", "81", ""],
        ["Engineer, Data", "-3.5", "'@here\nand a second line"]]
    for bad in ({**send, "name": "../x"}, {**send, "columns": []}, {**send, "rows": [["short"]]},
                {**send, "rows": [[{}, 1, 2]]}):
        assert request(server, "POST", "/api/table/csv", bad, headers={"X-Jobwatch-Token": TOKEN})[0] == 400
    assert request(server, "POST", "/api/table/csv", send)[0] == 403
    assert tablecsv.to_csv(["a"], [["-1"], [-1]]) == "a\n'-1\n-1\n"  # text is guarded, a number is a number
