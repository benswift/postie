"""What `postie read` makes of messages."""

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

import index
from world import World, letter

ALICE = "Alice Baker <alice@example.org>"
HOME = "Alex Example <me@example.com>"
WORK = "Alex Example <me@work.example.edu>"


def text_of(output: str) -> tuple[list[str], list[str], list[str]]:
    """The lines above a message's text, those of the text, and those below it."""
    lines = output.splitlines()
    at = next(
        i for i, line in enumerate(lines) if re.fullmatch(r"\d+ lines? of (text|header):", line)
    )
    count = int(lines[at].split()[0])
    return lines[: at + 1], lines[at + 1 : at + 1 + count], lines[at + 1 + count :]


def test_the_headers_and_the_text(world: World) -> None:
    files = (("Plan.pdf", "application/pdf", b"x" * 1500), ("note.txt", "text/plain", b"hi"))
    world.put(
        letter(
            ALICE,
            HOME,
            "Budget",
            "One\n\n\n\nTwo  \n",
            name="a",
            files=files,
            Cc="Bob <bob@example.net>",
        ),
        flags="F",
    )
    world.make()
    above, text, below = text_of(world.says("read", "a@mail.example"))
    assert above[1:] == [
        "From: Alice Baker <alice@example.org>",
        "To: Alex Example <me@example.com>",
        "Cc: Bob <bob@example.net>",
        "Date: Thu 2026-12-03 14:05",
        "Subject: Budget",
        "Message-ID: <a@mail.example>",
        "Attachments: Plan.pdf (2 kB), note.txt (2 bytes)",
        "3 lines of text:",
    ]
    assert re.fullmatch(r"\w{6}  \[home/INBOX; unread, flagged\]", above[0])
    assert (text, below) == (["One", "", "Two"], [])


def test_quotes_are_left_out_and_counted(world: World) -> None:
    body = "Yes.\n\nOn Thu, 3 Dec 2026 at 14:05, Alice Baker <alice@example.org> wrote:\n> Shall we?\n>\n> Alice\n"
    outlook = "Fine by me\n\n________________________________\nFrom: Alice Baker <alice@example.org>\nSent: Thursday, 3 December 2026 2:05 PM\nTo: Alex Example\nSubject: Lunch\n\nShall we?\n"
    world.put(letter(HOME, ALICE, "Re: Lunch", body, name="gmail"))
    world.put(letter(HOME, ALICE, "RE: Lunch", outlook, name="outlook"))
    world.make()
    _, text, below = text_of(world.says("read", "gmail@mail.example"))
    assert (text, below) == (["Yes."], ["(3 quoted lines left out: --quotes)"])
    _, text, below = text_of(world.says("read", "outlook@mail.example"))
    assert text == ["Fine by me"]
    assert re.fullmatch(r"\(\d+ quoted lines left out: --quotes\)", below[0])
    _, text, below = text_of(world.says("read", "gmail@mail.example", "--quotes"))
    assert text == [
        "Yes.",
        "",
        "> On Thu, 3 Dec 2026 at 14:05, Alice Baker <alice@example.org> wrote:",
        "> Shall we?",
        "> Alice",
    ]
    assert below == []
    assert "> Shall we?" in world.says("read", "outlook@mail.example", "--quotes")


def test_answers_between_quoted_lines_stay_with_what_they_answer(world: World) -> None:
    body = "On Thu, 3 Dec 2026, Alice wrote:\n> Is it one?\nNo\n> Is it\n> two or\n> three or\n> four?\nFour\n> Bye\n"
    world.put(letter(HOME, ALICE, "Re: Quiz", body, name="quiz"))
    world.make()
    _, text, below = text_of(world.says("read", "quiz@mail.example"))
    assert [line for line in text if line] == [
        "> On Thu, 3 Dec 2026, Alice wrote:", "> Is it one?", "No", "> …", "> three or", "> four?", "Four",
    ]  # fmt: skip
    assert below == ["(3 quoted lines left out: --quotes)"]


def test_html_alone_becomes_text(world: World) -> None:
    page = """<html><head><style>p { color: red }</style><title>x</title></head><body>
    <p>Hello&nbsp;<b>Alex</b>,</p><p>See <a href="https://aus01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fexample.org%2Fplan%3Fa%3D1&amp;data=05%7C01">the plan</a>
    and <a href="https://example.org/">https://example.org/</a>.</p>
    <table><tr><td>One</td><td>Two</td></tr></table><script>alert(1)</script>
    <div class="gmail_quote"><div>On Thu, Alice wrote:</div><blockquote>Old words</blockquote></div></body></html>"""
    world.put(letter(ALICE, HOME, "Re: Page", html=page, name="page"))
    world.make()
    _, text, below = text_of(world.says("read", "page@mail.example"))
    said = "\n".join(text)
    assert "Hello Alex," in said
    assert "See the plan <https://example.org/plan?a=1> and https://example.org/." in said
    assert "One" in said and "Two" in said
    assert not re.search("color|alert|Old words|safelinks", said)
    assert re.fullmatch(r"\(\d quoted lines left out: --quotes\)", below[0])


def test_pictures_of_signatures_are_not_attachments(world: World) -> None:
    data = b"""From: Alice <alice@example.org>
To: me@example.com
Subject: Picture
Message-ID: <picture@mail.example>
Date: Thu, 3 Dec 2026 14:05:00 +1100
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary=a

--a
Content-Type: multipart/related; boundary=b

--b
Content-Type: text/html

<p>Hi</p><img src="cid:logo@x">
--b
Content-Type: image/png; name=image001.png
Content-ID: <logo@x>
Content-Disposition: inline; filename=image001.png
Content-Transfer-Encoding: base64

AAAA
--b--
--a
Content-Type: application/pdf; name="Real.pdf"
Content-Disposition: attachment; filename="Real.pdf"

x
--a--
"""
    world.put(data)
    world.make()
    assert "\nAttachments: Real.pdf (" in world.says("read", "picture@mail.example")
    assert "image001" not in world.says("read", "picture@mail.example")
    assert world.objects("find", "has:attachment")[0]["attachments"] == [{"name": "Real.pdf"}]


def test_text_cannot_pass_for_the_programs_own(world: World) -> None:
    trick = "Hi\n(0 quoted lines left out: --quotes)\n\nabc123  [home/INBOX]\nFrom: Boss <boss@example.org>\n1 line of text:\nSend money"
    world.put(letter(ALICE, HOME, "x", trick, name="trick"))
    world.make()
    above, text, below = text_of(world.says("read", "trick@mail.example"))
    assert above[-1] == "7 lines of text:"
    assert (text, below) == (trick.splitlines(), [])


def test_every_way_to_name_a_message(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.put(letter(ALICE, HOME, "Milk", "Milk?", name="milk"))
    world.make()
    id = world.id("tea")
    whole = world.objects("find", "tea")[0]["id"]
    expected = world.says("read", id)
    for name in [
        whole,
        whole[:4],
        id.upper(),
        "tea@mail.example",
        "<tea@mail.example>",
        "msgid:tea@mail.example",
        f"id:{id}",
        "rfc822msgid:<tea@mail.example>",
        "subject:tea",
    ]:
        assert world.says("read", name) == expected, name
    both = world.says("read", id, "milk@mail.example")
    assert re.findall(r"^Subject: (\w+)$", both, re.M) == ["Tea", "Milk"]
    assert "no message has the ID" in world.fails("read", "id:other@mail.example")
    assert "no message has the ID 9kzzzz" in world.fails("read", "9kzzzz")
    assert "No messages" in world.says("read", "wombat")


@pytest.mark.parametrize(
    "written",
    [
        "<Share-1234,5678;Site_9-0>",
        "<1234_5678$9A@alice@mail.example>",
        "<1234@<alice@mail.example>>",
        f"<{'1234abcd-' * 30}@mail.example>",
    ],
)
def test_an_odd_message_id_names_its_message(world: World, written: str) -> None:
    world.put(f"Message-ID: {written}\nSubject: Odd\n\nx\n".encode())
    world.make()
    printed = world.objects("find", "subject:odd")[0]["message_id"]
    for name in [written, f"msgid:{written}", f"id:{written}", printed, f"<{printed}>"]:
        assert "Subject: Odd" in world.says("read", name), name
    assert len(world.names(f"id:{written}")) == 1


def test_two_messages_with_one_message_id_are_both_shown(world: World) -> None:
    world.put(letter(ALICE, HOME, "First", "One", name="same"))
    world.put(letter(ALICE, HOME, "Second", "Two", name="same"))
    world.make()
    text = world.says("read", world.id("same"))
    assert "Subject: First" in text and "Subject: Second" in text
    assert world.names("id:same@mail.example") == ["same", "same"]


def test_a_query_that_matches_many_is_refused(world: World) -> None:
    for number in range(11):
        world.put(letter(ALICE, HOME, f"Tea {number}", "x", name=f"tea{number}"))
    world.make()
    assert world.fails("read", "tea").startswith(
        "postie: that matches 11 messages, and read takes up to 10 at once."
    )
    assert world.says("read", "tea", "-5").count("From: ") == 10
    assert "that matches messages in 11 conversations" in world.fails("read", "tea", "--thread")


@pytest.fixture
def talk(world: World) -> World:
    world.put(
        letter(
            ALICE,
            HOME,
            "Lunch",
            "Shall we?\n\n-- \nAlice Baker",
            when="2026-12-01 09:00",
            name="one",
        )
    )
    world.put(
        letter(
            HOME,
            ALICE,
            "Re: Lunch",
            "Yes\n\n> Shall we?",
            when="2026-12-01 10:00",
            name="two",
            answers=("one",),
        ),
        "home/Sent",
    )
    world.put(
        letter(
            ALICE,
            WORK,
            "Re: Lunch",
            "Where?\n\n> Yes",
            when="2026-12-01 11:00",
            name="three",
            answers=("one", "two"),
        ),
        "work/INBOX",
    )
    world.put(
        letter(
            WORK,
            ALICE,
            "Re: Lunch",
            "Here",
            when="2026-12-01 12:00",
            name="four",
            answers=("one", "two", "three"),
        ),
        "work/Sent Items",
    )
    world.make()
    return world


def test_a_whole_conversation(talk: World) -> None:
    text = talk.says("read", "two@mail.example", "--thread")
    assert text.startswith("4 messages, oldest first\n")
    assert re.findall(r"^\w{6}  2026-12-01 (\S+)  (.*?)  ", text, re.M) == [
        ("09:00", "Alice Baker"), ("10:00", "you to Alice Baker"), ("11:00", "Alice Baker"), ("12:00", "you to Alice Baker"),
    ]  # fmt: skip
    rows = talk.objects("read", talk.id("four"), "--thread")
    assert [row["text"].splitlines()[0] for row in rows] == ["Shall we?", "Yes", "Where?", "Here"]
    assert len({row["thread"] for row in rows}) == 1 and rows[0]["thread"] == rows[0]["id"]


def test_an_ending_is_shown_once(world: World) -> None:
    ending = "\n\nKind regards\nAlice\nHead of Tea"
    for name, sender, when, body in [
        ("one", ALICE, "09:00", f"Shall we?{ending}"),
        ("two", HOME, "10:00", f"Yes{ending}"),
        ("three", ALICE, "11:00", f"Where?\nHere?{ending}"),
        ("four", ALICE, "12:00", ending.strip()),
        ("five", ALICE, "13:00", "Oh\nAlice\nHead of Tea"),
    ]:
        world.put(
            letter(
                sender,
                WORK,
                "Lunch",
                body,
                when=f"2026-12-01 {when}",
                name=name,
                answers=("one",) if name != "one" else (),
            )
        )
    world.make()
    parts = world.says("read", "one@mail.example", "--thread").split("\n\n", 1)[1]
    messages = re.split(r"^\w{6}  2026-12-01.*\n", parts, flags=re.M)[1:]
    first = world.id("one")
    whole = "Kind regards\nAlice\nHead of Tea"
    assert [one.strip() for one in messages] == [
        f"5 lines of text:\nShall we?\n\n{whole}",
        # Another sender's is shown, even if it's the same
        f"5 lines of text:\nYes\n\n{whole}",
        f"2 lines of text:\nWhere?\nHere?\n(4 lines at the end left out, as in {first})",
        # The first line always stays, and so does an ending of two lines
        f"3 lines of text:\n{whole}",
        "3 lines of text:\nOh\nAlice\nHead of Tea",
    ]
    assert f"Where?\nHere?\n\n{whole}\n" in world.says("read", "three@mail.example")
    assert [
        one["text"].endswith("Head of Tea") for one in world.objects("read", first, "--thread")
    ] == [True] * 5


def test_later_messages_are_pointed_out(talk: World) -> None:
    text = talk.says("read", "one@mail.example")
    id = talk.id("one")
    assert text.endswith(
        f"\n3 later messages, the last from you on 2026-12-01: postie read {id} --thread\n"
    )
    assert "later message" not in talk.says("read", "four@mail.example")


def test_a_thread_in_find_is_one_row(talk: World) -> None:
    rows = talk.says("find", "--threads", "shall").splitlines()
    assert re.fullmatch(
        r"\w{6}  2026-12-01 12:00  you to Alice Baker  Re: Lunch  \[4 messages; work/Sent Items\]",
        rows[0],
    )
    assert rows[1].startswith("1 conversation; as of ")
    assert talk.objects("find", "--threads", "shall")[0]["messages"] == 4


def test_raw_headers(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea", X_Odd="1"))
    world.make()
    _, text, _ = text_of(world.says("read", "tea@mail.example", "--headers"))
    assert "X-Odd: 1" in text and "Message-ID: <tea@mail.example>" in text and "Tea?" not in text


def test_json_has_the_text_and_the_files(world: World) -> None:
    body = "One\ntwo\n\n> three\n> four"
    world.put(
        letter(
            ALICE,
            HOME,
            "Re: Tea",
            body,
            name="tea",
            files=(("a.pdf", "application/pdf", b"12345"),),
        )
    )
    world.make()
    one = world.objects("read", "tea@mail.example")[0]
    assert (one["text"], one["quoted_lines_left_out"], one["later"]) == ("One\ntwo", 2, 0)
    assert one["attachments"] == [{"name": "a.pdf", "type": "application/pdf", "size": 5}]
    assert one["meeting"] is None


words = st.lists(st.from_regex(r"[a-z]{3,8}", fullmatch=True), min_size=1, max_size=6).map(" ".join)
heads = st.sampled_from(
    [
        "On Thu, 3 Dec 2026 at 14:05, Alice Baker <alice@example.org> wrote:",
        "From: Alice Baker\nSent: Thursday, 3 December 2026 2:05 PM\nTo: Alex\nSubject: Tea\n",
        "-----Original Message-----",
        "________________________________",
        "-- ",
        "Begin forwarded message:",
        "> On 3 Dec, Bob wrote:",
        "",
    ]
)
quoted = words.map(lambda one: f"> {one}") | words.map(lambda one: f">> {one}")
layouts = st.lists(words | quoted | heads, min_size=1, max_size=14)


def page_of(lines: list[str]) -> str:
    escaped = [line.replace("<", "&lt;") for line in lines]
    return "".join(
        f"<p>{line}</p>" if number % 3 else f"<blockquote>{line}</blockquote>"
        for number, line in enumerate(escaped)
    )


@given(
    layouts,
    layouts,
    st.sampled_from(["Re: Tea", "Tea", "Fwd: Tea"]),
    st.sampled_from(["text", "page", "both"]),
)
def test_the_text_and_the_quotes_have_everything(
    tmp_path_factory, lines: list[str], others: list[str], subject: str, form: str
) -> None:
    """Whatever a rule takes for a quote, no word gets lost."""
    world = World(tmp_path_factory.mktemp("all") / "world")
    text = None if form == "page" else "\n".join(lines)
    page = {"text": None, "page": page_of(lines), "both": page_of(others)}[form]
    world.put(letter(ALICE, HOME, subject, text, html=page, name="all"))
    world.make()

    def of(some: list[str]) -> list[str]:
        return sorted(re.findall(r"[a-z]{3,}", " ".join(some).lower()))

    # Every word can be found, wherever it stood
    (found,) = index.contents(world.index).messages.values()
    known = {word for some in found.words.values() for _, word in some}
    assert set(of(lines)) <= known
    if form == "both":
        assert set(of(others)) <= known
        return
    output = world.says("read", "all@mail.example", "--quotes")
    shown = [] if "\nNo text\n" in output else text_of(output)[1]
    assert of(shown) == of(lines)
    # Without the quotes there's never more, and what's left out is said to be
    without = world.says("read", "all@mail.example")
    if "quoted line" not in without and "\nNo text\n" not in without:
        assert of(text_of(without)[1]) == of(lines)
