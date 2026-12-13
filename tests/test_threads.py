"""A contact's link: the LinkedIn conversation from messages.csv when there is one, else their profile."""

from jobwatch import contacts
from jobwatch.threads import thread_url

from .test_contacts import CONNECTIONS, IN, MESSAGE_COLUMNS, make_archive

MESSAGES = "\n".join([
    MESSAGE_COLUMNS,
    # Bo: an older one-to-one, then a newer group with Cy. The one-to-one is the one to open.
    f"2-Ym8tb25l==,,Me,{IN}me,Bo Chen,{IN}bo,2025-03-01 10:00:00 UTC,,hi,INBOX",
    f'2-Z3JvdXA=,,Me,{IN}me,"Bo Chen,Cy Diaz","{IN}bo,{IN}cy",2025-06-01 10:00:00 UTC,,hi all,INBOX',
    f"2-Z3JvdXA=,,Bo Chen,{IN}bo,Me,{IN}me,2025-06-02 10:00:00 UTC,,hello,INBOX",
    f"bad/id?x,,Me,{IN}me,Ana Li,{IN}ana,2025-04-01 10:00:00 UTC,,hi,INBOX",
]) + "\n"
THREAD = "https://www.linkedin.com/messaging/thread/"


def test_names_link_to_the_conversation_else_the_profile(tmp_path):
    archive = make_archive(tmp_path, {"Connections.csv": CONNECTIONS, "messages.csv": MESSAGES})
    out, _, _ = contacts.import_archive(archive.read_bytes(), tmp_path / "wl")
    known = contacts.Contacts.load(out)
    people = {p["name"]: p for p in known.everyone}
    assert people["Bo Chen"]["thread"] == THREAD + "2-Ym8tb25l==/"
    assert people["Cy Diaz"]["thread"] == THREAD + "2-Z3JvdXA=/"  # only ever in a group
    assert people["Ana Li"]["thread"] == "" and people["Ana Li"]["url"].endswith("/in/example-ana")
    assert known.thread_of("Bo Chen", ["Initech"]) == people["Bo Chen"]["thread"]
    assert known.thread_of("Bo Chen", ["Initech"], IN + "someone-else") is None
    assert "hello" not in (out.parent / contacts.TIES_FILE).read_text()
    assert thread_url("") == ""
