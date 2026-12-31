"""What `postie find` prints, and what it says about queries that aren't right."""

import re
import shlex
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from world import ZONE, World, letter

ALICE = "Alice Baker <alice@example.org>"
JOSE = "José Núñez-O'Hara <jose@lists.example.org>"
HOME = "Alex Example <me@example.com>"
WORK = "Alex Example <me@work.example.edu>"


@pytest.fixture
def mail(world: World) -> World:
    put = world.put
    for number in range(1, 31):
        put(
            letter(
                ALICE,
                HOME,
                f"Report {number}",
                "The numbers",
                when=f"2026-10-{number:02} 09:00",
                name=f"r{number}",
            )
        )
    lunch = letter(
        JOSE,
        HOME,
        "Lunch?",
        "Alice's café, at 12:30. See https://example.org/menu/today?day=3#soup",
        when="2026-11-01 09:00",
        name="lunch",
    )
    put(lunch)
    put(lunch, "work/INBOX", "")
    put(
        letter(
            "Shop <shop@shop.example>",
            HOME,
            "Report your order",
            "Win",
            when="2026-11-02 09:00",
            name="spam",
        ),
        "home/Junk Email",
        "",
    )
    put(
        letter(ALICE, HOME, "Report on tea", "Old", when="2026-11-03 09:00", name="trash"),
        "home/Trash",
    )
    world.make()
    return world


def test_the_newest_come_first_and_the_end_says_how_many(mail: World) -> None:
    lines = mail.says("find", "subject:report").splitlines()
    assert len(lines) == 21
    assert re.fullmatch(
        r"\w{6}  2026-10-30 09:00  Alice Baker  Report 30  \[home/INBOX\]", lines[0]
    )
    assert re.fullmatch(
        r"20 of 30, newest first \(-n 50, or --all\); 2 more in trash and spam \(in:anywhere\); as of \d\d:\d\d",
        lines[-1],
    )
    assert (
        mail.says("find", "subject:report", "-n", "3")
        .splitlines()[-1]
        .startswith("3 of 30, newest first (-n 50, or --all)")
    )
    every = mail.says("find", "--all", "subject:report").splitlines()
    assert len(every) == 31
    assert every[-1].startswith("30 messages, newest first; 2 more")
    assert mail.says("find", "--newest", "report").splitlines()[:-1] == lines[:-1]


@pytest.fixture
def lanterns(world: World) -> World:
    now = datetime.now(ZONE)
    hay = " ".join(f"word{number}" for number in range(300))
    for name, days, subject, text, answers in [
        ("passing", 1, "News", f"{hay} lantern", ()),
        ("new", 2, "The lantern", "Where is the lantern?", ()),
        ("spring", 200, "The lantern", "Where is the lantern?", ()),
        ("old", 3000, "The lantern", "Where is the lantern?", ()),
        ("kettle", 6, "Kettle", "Where is the kettle?", ()),
        ("wombat", 5, "Wombat", "Where is the wombat?", ("kettle",)),
        ("both", 1000, "Kettle", "The kettle of the wombat", ()),
        *((f"kettle{number}", 3, "Kettle", "Where is the kettle?", ()) for number in range(5)),
    ]:
        world.put(
            letter(
                ALICE, HOME, subject, text, when=now - timedelta(days), name=name, answers=answers
            )
        )
    world.make()
    return world


def test_the_best_come_first_if_a_query_has_words(lanterns: World) -> None:
    # A message about a word is better than one that has it somewhere, and a new one is
    # better than the same from years ago
    assert lanterns.best("lantern") == ["new", "spring", "old", "passing"]
    assert lanterns.names("lantern") == ["passing", "new", "spring", "old"]
    assert lanterns.best("lantern older_than:1w") == ["spring", "old"]
    # A rare word is worth more than one that many have
    assert lanterns.best("kettle OR wombat newer_than:1w")[0] == "wombat"
    assert lanterns.names("kettle OR wombat newer_than:1w")[0].startswith("kettle")
    # One that lacks a word, which an earlier message has, comes after those with all
    assert lanterns.best("kettle wombat") == ["both", "wombat"]
    assert lanterns.names("kettle wombat") == ["wombat", "both"]
    # Words in a certain place don't rank
    assert lanterns.best("subject:news OR subject:lantern")[0] == "passing"


def test_the_best_conversations_come_first(lanterns: World) -> None:
    def threads(*words: str) -> list[str]:
        rows = lanterns.objects("find", "--threads", *words)[:-1]
        return [row["message_id"].removesuffix("@mail.example") for row in rows]

    assert threads("lantern") == ["new", "spring", "old", "passing"]
    assert threads("lantern", "--newest") == ["passing", "new", "spring", "old"]
    # Each by the last message in it
    assert threads("kettle wombat") == ["both", "wombat"]
    assert threads("kettle wombat", "--newest") == ["wombat", "both"]


def test_the_end_says_what_comes_first(lanterns: World) -> None:
    def end(*words: str) -> str:
        return lanterns.says("find", *words).splitlines()[-1].partition("; as of")[0]

    assert end("lantern") == "4 messages, best first"
    assert end("lantern", "-n", "3") == "3 of 4, best first (-n 50, --all, or --newest)"
    assert end("lantern", "--newest", "-n", "3") == "3 of 4, newest first (-n 50, or --all)"
    assert end("lantern", "--threads") == "4 conversations, best first"
    assert end("subject:lantern") == "3 messages, newest first"
    assert end("lantern subject:news") == "1 message"
    for words, order in [("lantern", "best"), ("subject:lantern", "newest")]:
        assert lanterns.objects("find", words)[-1]["order"] == order
    assert lanterns.objects("find", "lantern", "--newest")[-1]["order"] == "newest"


def test_trash_and_spam_only_count_if_named(mail: World) -> None:
    assert "trash" not in mail.names("report") and "spam" not in mail.names("report")
    assert mail.names("report in:trash") == ["trash"]
    assert mail.names("report in:spam") == ["spam"]
    assert mail.names("report in:anywhere after:2026-11-01") == ["trash", "spam"]
    assert mail.names("report", "in:Junk Email") == ["spam"]


def test_a_message_in_two_folders_is_one_result(mail: World) -> None:
    lines = mail.says("find", "lunch").splitlines()
    assert lines[0].endswith("José Núñez-O'Hara  Lunch?  [home/INBOX, work/INBOX]")
    assert lines[1].startswith("1 message; as of ")
    (one, total) = mail.objects("find", "lunch")
    assert [place["folder"] for place in one["places"]] == ["home/INBOX", "work/INBOX"]
    assert all((mail.maildir / place["path"]).is_file() for place in one["places"])
    assert (total["total"], total["shown"], total["hidden"]) == (1, 1, 0)


def test_places_are_those_of_one_copy(mail: World) -> None:
    # It came to both addresses, was archived at work, and is still in the other inbox
    both = letter(ALICE, f"{HOME}, {WORK}", "Picnic", "On Sunday?", name="picnic")
    mail.put(both, "home/INBOX")
    mail.put(both, "work/Archive")

    def is_in(places: str) -> bool:
        return mail.names("subject:picnic", places) == ["picnic"]

    assert is_in("account:home in:inbox") and is_in("account:work in:archive")
    assert not is_in("account:work in:inbox") and not is_in("account:home in:archive")
    assert is_in("in:inbox (account:work OR account:home)")
    assert not is_in("((account:work in:inbox) OR (account:home in:archive))")
    # A place that's left out is taken from the others
    assert is_in("in:inbox -account:work") and is_in("account:work -in:inbox")
    assert not is_in("in:inbox -account:home") and not is_in("account:home -in:inbox")
    # If there's nothing to take it from, no copy may be there
    assert not is_in("-in:inbox") and not is_in("in:archive -in:inbox")
    assert (
        "\nNo folder is both in:inbox and in:archive. Write OR between them to look in each\n"
        in (mail.says("find", "in:inbox in:archive"))
    )


def test_json_has_every_field(mail: World) -> None:
    one = mail.objects("find", "id:lunch@mail.example")[0]
    assert one | {"id": "", "thread": "", "places": []} == {
        "id": "",
        "message_id": "lunch@mail.example",
        "thread": "",
        "date": "2026-11-01T09:00:00+11:00",
        "time": 1793484000,
        "from": [{"name": "José Núñez-O'Hara", "address": "jose@lists.example.org"}],
        "to": [{"name": "Alex Example", "address": "me@example.com"}],
        "cc": [],
        "bcc": [],
        "subject": "Lunch?",
        "mine": False,
        "unread": False,
        "flagged": False,
        "answered": False,
        "draft": False,
        "forward": False,
        "invitation": False,
        "calendar_reply": False,
        "places": [],
        "attachments": [],
        "line": None,
        "words_earlier": False,
    }
    assert one["id"].startswith(mail.id("lunch"))


@pytest.mark.parametrize(
    "query",
    [
        "cafe",
        "CAFÉ",
        '"alice\'s café"',
        '"alice cafe"',
        '"Alice’s Café, at 12:30"',
        "12:30",
        "example.org/menu/today",
        "https://example.org/menu/today?day=3#soup",
        "menu soup",
        "from:jose",
        "from:NÚÑEZ",
        "from:ohara",
        'from:"jose o\'hara"',
        "from:lists.example.org",
        "from:@lists.example.org",
        "from:@example.org -alice@example.org",
        "from:jose@lists.example.org",
        "with:nunez to:me",
        "subject:lunch",
        "subject:lun*",
        "lunch -report",
        "newer_than:50y lunch",
        "-from:alice",
        "account:work",
        "in:work/INBOX",
        "in:inbox lunch",
    ],
)
def test_forms_that_find_a_message(mail: World, query: str) -> None:
    assert mail.names(query) == ["lunch"]


def test_or_binds_tighter_than_a_space(mail: World) -> None:
    text = mail.says("find", "from:jose OR from:alice after:2026-10-29")
    assert "\nRead as: (from:jose OR from:alice) after:2026-10-29\n3 messages" in text
    assert "Read as" not in mail.says("find", "from:jose OR from:alice")
    assert "Read as" not in mail.says("find", "(from:jose OR from:alice) after:2026-10-29")


def test_words_of_a_conversation(world: World) -> None:
    """A quote isn't indexed again, so words from both sides of a conversation still find the
    first message where they come together."""
    question = "Can we afford a lantern?"
    for name, sender, hour, text, answers in [
        ("ask", ALICE, 9, question, ()),
        ("answer", HOME, 10, f"The budget is small.\n\n> {question}", ("ask",)),
        ("thanks", ALICE, 11, f"Thanks\n\n> The budget is small.\n>> {question}", ("answer",)),
        ("again", HOME, 12, "The budget again", ("answer",)),
        ("alone", ALICE, 13, "A lantern budget", ()),
    ]:
        world.put(
            letter(
                sender,
                ALICE if sender == HOME else HOME,
                "Tea",
                text,
                when=f"2026-12-01 {hour:02}:00",
                name=name,
                answers=answers,
            )
        )
    world.make()
    for query, names in {
        "lantern budget": ["alone", "answer"],
        "lantern": ["alone", "ask"],
        "lantern budget from:me": ["answer"],
        "from:me lantern": ["answer"],
        "from:alice budget": ["alone", "thanks"],
        "from:alice budget -lantern": [],
        "after:2026-12-01 before:2026-12-02 from:me small lantern": ["answer"],
        "from:me -budget lantern": [],
        "subject:tea from:alice again": [],
        "(lantern OR wombat) budget after:2026-12-01": ["alone", "answer"],
        "again lantern": ["again"],
        "lantern -budget": ["ask"],
        "subject:tea lantern budget small": ["answer"],
        "lantern budget wombat": [],
    }.items():
        assert world.names(query) == names, query
    text = world.says("find", "lantern budget")
    assert "\n    The budget is small.\n" in text and "\n    A lantern budget\n" in text
    # Which is said, so that nobody takes the message for one with the words
    marks = [line.count("[words in an earlier message; ") for line in text.splitlines()]
    assert marks == [0, 0, 1, 0, 0]
    assert [one["words_earlier"] for one in world.objects("find", "lantern budget")[:-1]] == [
        False,
        True,
    ]
    assert "  [words in an earlier message; home/INBOX; " in world.says("read", "from:me lantern")


def test_the_answers_to_a_message_that_is_gone(world: World) -> None:
    question = world.put(letter(ALICE, HOME, "Tea?", "At ten?", name="question"))
    world.put(letter(HOME, ALICE, "Re: Tea?", "Yes", name="answer", answers=("question",)))
    world.make()
    question.unlink()
    for _ in range(2):
        assert world.names("thread:question@mail.example") == ["answer"]
        assert world.names("id:question@mail.example") == []
        world.make("--rebuild")
    assert world.names("thread:other@mail.example") == []


def test_nothing_found_says_which_part_ruled_it_out(mail: World) -> None:
    text = mail.says("find", "from:alice wombat report")
    assert re.fullmatch(
        r"No messages; as of \d\d:\d\d\nBy itself, each part matches: from:alice 30, wombat 0, report 30\n",
        text,
    )
    assert (
        'Nobody has "alise" in a name or an address. The closest: Alice Baker <alice@example.org>\n'
        in mail.says("find", "from:alise")
    )
    assert mail.objects("find", "wombat")[-1]["total"] == 0


def test_a_line_of_the_text_when_the_subject_lacks_the_word(mail: World) -> None:
    lines = mail.says("find", "soup").splitlines()
    assert lines[1] == "    Alice's café, at 12:30. See https://example.org/menu/today?day=3#soup"
    assert len(mail.says("find", "lunch").splitlines()) == 2
    long = " ".join(f"word{number}" for number in range(100)) + " needle " + " ".join(["hay"] * 100)
    mail.put(letter(ALICE, HOME, "Long", long, name="long"))
    line = mail.says("find", "needle").splitlines()[1].strip()
    assert "needle" in line and len(line) <= 125 and line.startswith("…") and line.endswith("…")


def test_what_cannot_be_seen_stays_out(mail: World) -> None:
    nasty = "\u202egpj.exe\u202c \x1b[2J\x1b]0;x\x07 pay\u200bpal \U000e0041\u2066x"
    mail.put(
        letter(
            f"{chr(0x202E)}Eve <eve@example.net>",
            HOME,
            nasty,
            nasty,
            name="nasty",
            files=(("a\u202eb.txt", "text/plain", b"x"),),
        )
    )
    for words in (
        ["find", "from:eve"],
        ["find", "from:eve", "--json"],
        ["read", "nasty@mail.example"],
        ["read", "nasty@mail.example", "--headers"],
        ["read", "nasty@mail.example", "--json"],
    ):
        text = mail.says(*words)
        assert not re.search(
            r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\U000e0000-\U000e0fff]",
            text,
        ), words
        assert not re.search(r"\\u(00[01]|20[0-6]|db40)", text), words


HABITS = [
    ["form:alice"],
    ["date:3w.."],
    ["date:2026-10-01..2026-10-05 from:alice"],
    ["date:2026-10-01.. OR from:jose report"],
    ["maildir:/home/INBOX flag:unread"],
    ['"maildir:/home/Junk Email"'],
    ["subject:/report.*30/"],
    ["subject:/big plan|lunch/ from:jose"],
    ["msgid:lunch@mail.example or i:r1@mail.example"],
    ["contact:jose flag:attach"],
    ["from:alice and not subject:lunch"],
    ["newer_than:2weeks"],
    ["filename:*.xlsx"],
    ["note:this"],
    ["--maxnum=3", "report"],
    [
        "--fields",
        "d f s l",
        "--sortfield=date",
        "--reverse",
        "--maxnum",
        "5",
        "from:alice date:3w..",
    ],
    ["-n", "5", "--format=json", "s:lunch"],
    ["-u", "-f", "d f s", "from:alice", "it's"],
]


@pytest.mark.parametrize("words", HABITS, ids=" ".join)
def test_every_command_to_try_instead_works(mail: World, words: list[str]) -> None:
    problem, instead = mail.fails("find", *words).splitlines()
    assert problem.startswith("postie: ")
    command = shlex.split(instead.removeprefix("Try: "))
    assert command[:2] == ["postie", "find"]
    mail.says(*command[1:])


def test_mistakes_say_what_to_write(mail: World) -> None:
    assert (
        mail.fails("find", "date:3w.. from:alice").splitlines()[1]
        == "Try: postie find 'newer_than:3w from:alice'"
    )
    assert (
        mail.fails("find", "--maxnum=3", "date:3w..", "tea").splitlines()[1]
        == "Try: postie find -n 3 'newer_than:3w tea'"
    )
    assert (
        mail.fails("find", "--sortfield=date", "-z", "form:alice").splitlines()[1]
        == "Try: postie find --newest from:alice"
    )
    assert mail.fails("find", "in:nowhere") == (
        'postie: there\'s no folder called "nowhere". There are: home/INBOX, home/Junk Email, home/Trash, work/INBOX\n'
    )
    assert (
        mail.fails("find", "after:2026-13-01")
        == "postie: after:2026-13-01 isn't a date: write one such as after:2026-10-01\n"
    )
    assert (
        mail.fails("search", "f:alice", "-r")
        == 'postie: there\'s no command "search"\nTry: postie find --threads from:alice\n'
    )
    assert mail.fails("raed", "x@y") == 'postie: there\'s no command "raed"\nTry: postie read x@y\n'
    assert mail.fails("send", "x@y") == 'postie: there\'s no command "send"\nTry: postie help\n'
    assert mail.fails("view", "x@y").splitlines()[1] == "Try: postie read x@y"
    failed = mail.run("find", "form:alice", "--json")
    assert (failed.status, failed.errors) == (1, "")
    assert '"instead":"postie find --json from:alice"' in failed.text


FULL = Path("/dev/full")
COMMANDS = ["help", "--version", "find tea", "find tea --json", "find form:alice"]
COMMANDS += ["read lunch@mail.example", "path lunch@mail.example", "people alice", "update"]


@pytest.mark.skipif(not FULL.exists(), reason="only Linux has a device that's always full")
@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_fails_if_its_results_cannot_be_written(mail: World, command: str) -> None:
    with FULL.open("w") as full, mail.start(*command.split(), output=full) as process:
        _, errors = process.communicate(timeout=120)
    assert (process.returncode, errors) == (1, "postie: the output can't be written\n")


def test_ages_count_from_now(mail: World) -> None:
    now = datetime.now(ZONE)
    for name, age in [
        ("minutes", timedelta(minutes=20)),
        ("hours", timedelta(hours=5)),
        ("days", timedelta(days=3)),
        ("weeks", timedelta(weeks=2)),
    ]:
        mail.put(letter(ALICE, HOME, "Age", "x", when=now - age, name=name))
    assert mail.names("subject:age newer_than:1h") == ["minutes"]
    assert mail.names("subject:age newer_than:1d") == ["minutes", "hours"]
    assert mail.names("subject:age newer_than:1w") == ["minutes", "hours", "days"]
    assert mail.names("subject:age older_than:1w") == ["weeks"]


def test_days_are_local(mail: World) -> None:
    mail.put(letter(ALICE, HOME, "Edge", "x", when="2026-12-01 00:10", name="after"))
    mail.put(letter(ALICE, HOME, "Edge", "x", when="2026-11-30 23:50", name="before"))
    assert mail.names("subject:edge after:2026-12-01") == ["after"]
    assert mail.names("subject:edge before:2026-12-01") == ["before"]
    assert mail.names("subject:edge after:2026-11-30 before:2026-12-01") == ["before"]


def test_a_query_needs_no_quotes_of_its_own(mail: World) -> None:
    assert mail.names("from:jose o'hara") == ["lunch"]
    assert mail.names("subject:report 30") == ["r30"]
    assert mail.names("from:Alice Baker", "subject:report 30") == ["r30"]


def test_names_that_are_like_others(everything: World) -> None:
    assert "Zoë Washburne" in everything.says("find", "from:zoey")
