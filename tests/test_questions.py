"""Questions that agents ask of mail, each answered with a command or two."""

import re
from base64 import b64encode
from datetime import datetime, timedelta

import pytest

from world import ZONE, World, letter

ALICE = "Alice Baker <alice@example.org>"
BOB = "Bob O'Hara <bob@example.net>"
HOME = "Alex Example <me@example.com>"
WORK = "Alex Example <me@work.example.edu>"

INVITE = """BEGIN:VCALENDAR
VERSION:2.0
METHOD:{method}
BEGIN:VEVENT
UID:planning@example.org
SEQUENCE:{sequence}
SUMMARY:Planning
DTSTART:{start}
DTEND:{end}
LOCATION:Room 3
ORGANIZER;CN=Alice Baker:mailto:alice@example.org
{guests}
END:VEVENT
END:VCALENDAR
"""


def invite(name: str, when: str, start: str, end: str, sequence: int = 0, **settings) -> bytes:
    guests = "\n".join(
        f"ATTENDEE;CN={who};PARTSTAT=NEEDS-ACTION:mailto:{address}"
        for who, address in [
            ("Alex Example", "me@work.example.edu"),
            ("Bob O'Hara", "bob@example.net"),
            ("Carol", "carol@example.com"),
        ]
    )
    text = INVITE.format(method="REQUEST", sequence=sequence, start=start, end=end, guests=guests)
    data = letter(ALICE, f"{WORK}, {BOB}", "Planning", text, when=when, name=name, **settings)
    return data.replace(b"text/plain", b"text/calendar; method=REQUEST")


def answer(name: str, sender: str, address: str, answered: str, when: str) -> bytes:
    guests = f"ATTENDEE;PARTSTAT={answered}:mailto:{address}"
    text = INVITE.format(
        method="REPLY", sequence=0, start="20261210T030000Z", end="20261210T040000Z", guests=guests
    )
    subject = f"{answered.title()}: Planning"
    data = letter(sender, ALICE, subject, text, when=when, name=name, answers=("invite",))
    return data.replace(b"text/plain", b"text/calendar; method=REPLY")


@pytest.fixture
def mail(world: World) -> World:
    put = world.put
    put(
        letter(
            ALICE,
            HOME,
            "Garden party",
            "Can you bring a cake?",
            when="2026-11-02 09:00",
            name="cake",
        )
    )
    put(
        letter(
            HOME,
            ALICE,
            "Re: Garden party",
            "Yes, a big one.\n\nOn Mon, 2 Nov 2026, Alice Baker wrote:\n> Can you bring a cake?",
            when="2026-11-02 10:00",
            name="yes",
            answers=("cake",),
        ),
        "home/Sent",
    )
    put(
        letter(
            WORK,
            ALICE,
            "Budget",
            "Here is the plan.",
            when="2026-11-20 10:00",
            name="budget",
            files=(("Plan B.pdf", "application/pdf", b"%PDF"),),
        ),
        "work/Sent Items",
    )
    put(
        letter(
            ALICE,
            HOME,
            "Re: Budget",
            "Thanks, got it.",
            when="2026-11-21 08:00",
            name="thanks",
            answers=("budget",),
        ),
        flags="",
    )
    put(
        letter(
            ALICE,
            HOME,
            "Lantern order",
            "Shall I order twelve?",
            when="2026-11-25 08:00",
            name="lanterns",
        ),
        flags="",
    )
    put(
        letter(
            BOB,
            WORK,
            "Figures",
            "The sheet: https://aus01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fshare.example.org%2Fdocs%2Ffigures-2026&data=05",
            when="2026-11-03 12:00",
            name="figures",
            files=(("Figures 2026.xlsx", "application/vnd.ms-excel", b"xls"),),
        ),
        "work/INBOX",
    )
    put(
        letter(
            BOB,
            HOME,
            "Old figures",
            "Last year's",
            when="2025-11-03 12:00",
            name="old",
            files=(("figures.xlsx", "application/vnd.ms-excel", b"xls"),),
        )
    )
    put(invite("invite", "2026-12-01 09:00", "20261210T030000Z", "20261210T040000Z"), "work/INBOX")
    put(answer("bobs", BOB, "bob@example.net", "ACCEPTED", "2026-12-01 10:00"), "work/INBOX")
    world.make()
    return world


def test_what_did_alice_last_say_and_is_a_reply_owed(mail: World) -> None:
    first = mail.says(
        "find", "from:alice", "-n", "1", "-from:me", "-subject:planning"
    ).splitlines()[0]
    assert "2026-11-25 08:00  Alice Baker  Lantern order" in first
    assert "answered" not in first
    assert "answered" in mail.says("find", "id:cake@mail.example")


def test_has_she_answered_what_i_sent_from_any_address(mail: World) -> None:
    rows = mail.says("find", "--threads", "from:me", "to:alice").splitlines()
    assert re.search(r"2026-11-21 08:00  Alice Baker  Re: Budget  \[2 messages; ", rows[0])
    assert re.search(
        r"2026-11-02 10:00  you to Alice Baker  Re: Garden party  \[2 messages; ", rows[1]
    )
    assert rows[2].startswith("2 conversations, newest first; as of ")


def test_did_we_ever_send_her_this_document(mail: World) -> None:
    assert mail.names("from:me", "to:alice", 'filename:"plan b.pdf"') == ["budget"]
    assert "[work/Sent Items; 1 file]" in mail.says("find", "from:me to:alice filename:plan")


def test_what_am_i_invited_to(mail: World) -> None:
    assert mail.names("is:invitation") == ["invite"]


def test_who_has_said_yes_and_who_has_not_answered(mail: World) -> None:
    text = mail.says("read", "id:invite@mail.example")
    assert "Accepted: Bob O'Hara\n" in text
    assert "No answer: Alex Example, Carol\n" in text


def test_an_answer_to_an_invitation_does_not_answer_its_later_update(mail: World) -> None:
    # Exchange gives an update the same Thread-Index as the invitation
    place = bytes([1, *range(21)])
    invited, reply = (b64encode(place + more).decode() for more in (b"", bytes(5)))
    times = ("20261211T030000Z", "20261211T040000Z")
    mail.put(invite("first", "2026-12-02 09:00", *times, Thread_Index=invited), "work/INBOX")

    def accept(name: str, when: str) -> None:
        yes = letter(WORK, ALICE, "Accepted: Planning", when=when, name=name, Thread_Index=reply)
        mail.put(yes, "work/Sent Items")

    accept("yes-1", "2026-12-02 10:00")
    update = invite("update", "2026-12-03 09:00", *times, sequence=1, Thread_Index=invited)
    mail.put(update, "work/INBOX")
    asked = ("subject:planning", "from:alice", "after:2026-12-02")
    assert mail.names(*asked, "is:answered") == ["first"]
    assert mail.names(*asked, "-is:answered") == ["update"]
    assert "answered" not in mail.says("find", "id:update@mail.example")
    # His clock can be a little behind hers
    accept("yes-2", "2026-12-03 08:58")
    assert mail.names(*asked, "is:answered") == ["update", "first"]
    assert "answered" in mail.says("find", "id:update@mail.example")


def test_has_anybody_replied_since_i_drafted_this(mail: World) -> None:
    draft = letter(
        HOME,
        ALICE,
        "Re: Lantern order",
        "Twelve would be",
        when="2026-11-26 08:00",
        name="draft",
        answers=("lanterns",),
    )
    mail.put(draft, "home/Drafts", "D")
    more = letter(
        ALICE,
        HOME,
        "Re: Lantern order",
        "I took ten.",
        when="2026-11-27 08:00",
        name="ten",
        answers=("lanterns",),
    )
    mail.put(more)
    text = mail.says("read", "draft@mail.example")
    assert re.search(
        r"\n1 later message, from Alice Baker on 2026-11-27: postie read \w+ --thread\n$", text
    )
    assert "answered" not in mail.says("find", "id:lanterns@mail.example")


def test_what_has_bob_sent_since_a_date(mail: World) -> None:
    assert mail.names("from:bob", "after:2026-11-01", "-subject:accepted") == ["figures"]
    assert mail.names("from:bob", "before:2026-11-01") == ["old"]


def test_where_is_the_shared_link(mail: World) -> None:
    text = mail.says("find", "from:bob", "share.example.org")
    assert "    The sheet: https://share.example.org/docs/figures-2026\n" in text
    assert mail.names("figures-2026") == ["figures"]
    page = '<a href="https://share.example.org/Staff%20Files/Annual%20Report.docx">This one</a>'
    mail.put(letter(BOB, HOME, "For Monday", html=page, name="report"))
    assert mail.names('"annual report"') == mail.names("files", "from:bob") == ["report"]


def test_which_spreadsheets_came(mail: World) -> None:
    assert mail.names("filename:xlsx") == ["figures", "old"]
    assert mail.names("filename:xlsx", "account:work") == ["figures"]


def test_has_the_meeting_moved(mail: World) -> None:
    before = mail.says("read", "invite@mail.example")
    assert "Meeting: Planning, Thu 2026-12-10 14:00 to 15:00, at Room 3\n" in before
    moved = invite(
        "moved", "2026-12-02 09:00", "20261211T040000Z", "20261211T050000Z", 1, answers=("invite",)
    )
    mail.put(moved, "work/INBOX")
    row = mail.says("find", "--threads", "subject:planning", "from:alice").split()
    assert "Meeting: Planning, Fri 2026-12-11 15:00 to 16:00, at Room 3\n" in mail.says(
        "read", row[0]
    )


def test_where_is_the_meeting(mail: World) -> None:
    rows = mail.says("find", '"room 3"').splitlines()
    assert "Planning" in rows[0] and "invitation" in rows[0]
    assert rows[1] == "    Meeting: Planning, Thu 2026-12-10 14:00 to 15:00, at Room 3"
    assert rows[2].startswith("1 message; as of ")


def test_has_the_code_arrived(mail: World) -> None:
    now = datetime.now(ZONE) - timedelta(minutes=5)
    code = letter(
        "Shop <no-reply@shop.example>",
        "shop-alias@example.com",
        "Your code",
        "It's 123456.",
        when=now,
        name="code",
    )
    mail.put(code, "home/INBOX", "")
    text = mail.says("find", "to:shop-alias@example.com", "newer_than:1h", "code")
    assert "Your code  [home/INBOX; unread]" in text
    assert "No messages; as of " in mail.says("find", "to:shop-alias@example.com", "older_than:1h")
