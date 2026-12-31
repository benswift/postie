"""`postie save` and `postie path`."""

import stat
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default
from pathlib import Path

import pytest

from world import World, letter

ALICE = "Alice Baker <alice@example.org>"
HOME = "Alex Example <me@example.com>"
PDF = "application/pdf"


@pytest.fixture
def mail(world: World) -> World:
    files = (
        ("Plan.pdf", PDF, b"one"),
        ("Plan.pdf", PDF, b"two"),
        ("résumé 2026.doc", "application/msword", bytes(range(256))),
    )
    world.put(letter(ALICE, HOME, "Files", "See", name="files", files=files))
    world.put(letter(ALICE, HOME, "None", "See", name="none"))
    world.make()
    return world


def test_all_of_the_attachments(mail: World) -> None:
    paths = [Path(line) for line in mail.says("save", mail.id("files"), "--to", "out").splitlines()]
    assert [path.name for path in paths] == ["Plan.pdf", "Plan (2).pdf", "résumé 2026.doc"]
    assert [path.read_bytes() for path in paths] == [b"one", b"two", bytes(range(256))]
    assert all(path.is_absolute() and path.parent == mail.root / "out" for path in paths)
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in paths)


def test_one_by_its_name(mail: World) -> None:
    assert (
        mail.says("save", "files@mail.example", "résumé 2026.doc")
        == f"{mail.root}/résumé 2026.doc\n"
    )
    assert (
        mail.says("save", "files@mail.example", "PLAN (2).pdf", "--to=~/tmp/x")
        == f"{mail.root}/tmp/x/Plan (2).pdf\n"
    )
    assert (mail.root / "tmp/x/Plan (2).pdf").read_bytes() == b"two"
    assert mail.says("save", "files@mail.example", "doc").endswith("/résumé 2026 (2).doc\n")


def test_an_enclosed_message(world: World) -> None:
    inner = letter(ALICE, HOME, "Budget 24/25", "See", name="in", files=(("a.pdf", PDF, b"one"),))
    outer = EmailMessage(policy=default)
    outer["From"], outer["Message-ID"] = "Zoe <zoe@example.org>", "<out@mail.example>"
    outer.set_content("Have a look")
    outer.add_attachment(message_from_bytes(inner, policy=default))
    world.put(outer.as_bytes())
    world.make()
    assert world.names("has:attachment") == world.names("filename:budget") == ["out"]
    paths = [Path(line) for line in world.says("save", "out@mail.example").splitlines()]
    assert [path.name for path in paths] == ["Budget 24-25.eml", "a.pdf"]
    saved = message_from_bytes(paths[0].read_bytes(), policy=default)
    assert (saved["Message-ID"], paths[1].read_bytes()) == ("<in@mail.example>", b"one")
    assert [one["type"] for one in world.objects("read", "out@mail.example")[0]["attachments"]] == [
        "message/rfc822",
        PDF,
    ]


def test_nothing_is_ever_replaced(mail: World) -> None:
    (mail.root / "Plan.pdf").write_text("mine")
    (mail.root / "Plan (2).pdf").symlink_to(mail.root / "elsewhere")
    names = [Path(line).name for line in mail.says("save", "files@mail.example").splitlines()]
    assert len(set(names) | {"Plan.pdf", "Plan (2).pdf"}) == 5
    assert (mail.root / "Plan.pdf").read_text() == "mine"
    assert not (mail.root / "elsewhere").exists()


def test_nothing_is_saved_in_a_maildir(mail: World) -> None:
    before = sorted(mail.maildir.rglob("*"))
    folder, link = mail.maildir / "home/INBOX/cur", mail.root / "link"
    link.symlink_to(folder)
    for one in (mail.maildir, folder, folder / "new/er", link, link / "new"):
        assert mail.fails("save", "files@mail.example", f"--to={one}") == (
            f"postie: {one}: it's in the maildir, and postie never changes that\n"
        )
    assert sorted(mail.maildir.rglob("*")) == before
    beside = f"{mail.maildir}2"
    assert mail.says("save", "files@mail.example", "doc", f"--to={beside}").startswith(beside)


def test_a_maildir_behind_a_link_is_safe_too(mail: World) -> None:
    (mail.root / "link").symlink_to(mail.maildir)
    mail.make(f"--maildir={mail.root}/link")
    assert "never changes" in mail.fails("save", "files@mail.example", f"--to={mail.maildir}/new")
    assert not (mail.maildir / "new").exists()


def test_what_cannot_be_saved(mail: World) -> None:
    assert mail.fails("save", "none@mail.example") == "postie: that message has no attachments\n"
    assert mail.fails("save", "files@mail.example", "plan") == (
        'postie: "plan" could be several attachments: Plan.pdf, Plan (2).pdf, résumé 2026.doc\n'
    )
    assert mail.fails("save", "files@mail.example", "x.txt").startswith(
        'postie: there\'s no attachment called "x.txt". There are: '
    )
    assert mail.fails("save", "other@mail.example").startswith("postie: no message has the ID")
    assert mail.fails("save").startswith("postie: save needs the ID of a message")


@pytest.mark.parametrize(
    "name",
    [
        "../../evil",
        "/etc/evil",
        "..",
        ".",
        "~/evil",
        "a/../../evil",
        "..\\evil",
        "evil\x01\n",
        "-rf",
        "",
    ],
)
def test_a_name_cannot_lead_out_of_the_folder(world: World, name: str) -> None:
    quoted = name.replace("\\", "\\\\").encode()
    encoded = b"".join(b"%%%02X" % byte for byte in name.encode())
    data = b"""From: Eve <eve@example.net>
Message-ID: <evil@mail.example>
Subject: Evil
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary=a

--a
Content-Type: application/pdf; name="%s"
Content-Disposition: attachment; filename*=utf-8''%s

x
--a--
""" % (quoted.replace(b"\n", b""), encoded)
    world.put(data)
    world.make()
    inner = world.root / "in/ner"
    (path,) = world.says("save", "evil@mail.example", "--to", str(inner)).splitlines()
    assert Path(path).parent == inner and Path(path).read_bytes().strip() == b"x"
    assert [one.name for one in inner.iterdir()] == [Path(path).name]
    assert not Path(path).name.startswith((".", "~", "-")) or Path(path).name == "-rf"


def test_the_file_of_a_message(mail: World) -> None:
    path = Path(mail.says("path", mail.id("none")).removesuffix("\n"))
    assert path.is_file() and b"<none@mail.example>" in path.read_bytes()
    both = mail.says("path", "none@mail.example", "<files@mail.example>").splitlines()
    assert [Path(one).is_file() for one in both] == [True, True]


@pytest.mark.parametrize("id", ["wombat", "9kzzzz", "other@mail.example"])
def test_path_prints_nothing_but_paths(mail: World, id: str) -> None:
    outcome = mail.run("path", id, "none@mail.example")
    assert (outcome.status, outcome.text) == (1, "")
    assert outcome.errors.startswith("postie: ")
    assert mail.run("path").text == ""
    assert mail.run("path", "--frobnicate").text == ""
