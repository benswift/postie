"""That what `postie help` says works."""

import re
import shlex

import pytest

from world import World, letter

ALICE = "Alice Baker <alice@example.org>"
HOME = "Alex Example <me@example.com>"


@pytest.fixture
def mail(world: World) -> World:
    files = (("plan.pdf", "application/pdf", b"%PDF"), ("other.pdf", "application/pdf", b"%PDF"))
    text = "The budget report"
    world.put(letter(ALICE, HOME, "Lunch", text, name="lunch", files=files), "work/INBOX", "")
    for folder in ["Sent", "Archive", "Drafts", "Trash", "Junk Email"]:
        world.put(letter(HOME, ALICE, folder, "Hello", name=folder[:4]), f"home/{folder}")
    world.make()
    return world


def commands(mail: World) -> list[list[str]]:
    lines = re.findall(r"^  postie (.*?)(?:   .*)?$", mail.says("help"), re.M)
    id = mail.id("lunch")
    return [shlex.split(line.replace("7kq2m4", id)) for line in lines]


def test_the_examples_work(mail: World) -> None:
    assert re.search(r"[^\n]\n$", mail.says("help"))
    examples = commands(mail)
    assert len(examples) >= 9
    for words in examples:
        to = [str(mail.root) if word == "~/tmp" else word for word in words]
        assert mail.says(*to)
    assert (mail.root / "plan.pdf").is_file() and not (mail.root / "other.pdf").exists()


def test_every_search_word_is_known(mail: World) -> None:
    text = mail.says("help").split("What to search for")[1].split("In a shell")[0]
    forms = re.findall(r"(?:^|\s)(-?[a-z_0-9]+:[a-z0-9-]*)(?=\s|$)", text)
    assert len(forms) >= 25
    for form in forms:
        value = (
            ""
            if not form.endswith(":")
            else mail.id("lunch")
            if form in ("id:", "thread:")
            else "x"
        )
        mail.says("find", form + value)


def test_every_option_is_known(mail: World) -> None:
    text = mail.says("help")
    id = mail.id("lunch")
    for command, words in {"find": ["lunch"], "read": [id], "save": [id]}.items():
        line = re.search(rf"^{command} .*$", text, re.M)
        assert line
        for option in re.findall(r"--?[a-z]+", line[0]):
            value = {"-n": ["3"], "--to": [str(mail.root)]}.get(option, [])
            mail.says(command, *words, option, *value)
