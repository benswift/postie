"""An index is the same however it came to be: messages may come in any order, move, change
their flags and go, and it still equals one that was made from what's there in the end."""

import base64
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

import index
from world import World

FOLDERS = ["home/INBOX", "home/Sent", "work/INBOX", "work/Trash", "work/Drafts"]
PEOPLE = [
    "Alex <me@example.com>",
    "Alex Work <me@work.example.edu>",
    "Alice Baker <alice@example.org>",
    "Bob <bob@example.net>",
]
SAID = [
    "The garden party moves to Thursday because the harbour is closed for the voyage",
    "Please bring the ledger, two lanterns and the marmalade that we talked about last week",
    "I looked at the budget again and the numbers for the orchid house do not add up",
    "Can the wombat stay with you while the compiler is being taught to fly",
    "Yes",
    "Nobody has seen the capybara since the meeting in the old piano shop on Quartz Street",
    "The report is late. The report is very late. The report may never come at all",
]
COUNT = 7


@dataclass(frozen=True)
class Note:
    """A message: its number, those of others that it names and quotes, and what it says."""

    number: int
    sender: int
    dated: bool
    parents: tuple[int, ...]
    how: str
    says: tuple[int, ...]
    quotes: tuple[int, ...]
    style: str
    twin: bool


@dataclass(frozen=True)
class Copy:
    """A file with a note in it. A server may have changed the headers of one."""

    note: int
    folder: int
    flags: str
    changed: bool


def notes(number: int) -> st.SearchStrategy[Note]:
    # A parent that's never there has a number of its own
    others = st.integers(0, COUNT).filter(lambda one: one != number)
    return st.builds(
        Note,
        number=st.just(number),
        sender=st.integers(0, len(PEOPLE) - 1),
        dated=st.integers(0, 5).map(bool),
        parents=st.lists(others, max_size=2, unique=True).map(tuple),
        how=st.sampled_from(["references", "reply", "position"]),
        says=st.lists(st.integers(0, len(SAID) - 1), min_size=1, max_size=2).map(tuple),
        quotes=st.lists(st.integers(0, len(SAID) - 1), max_size=3).map(tuple),
        style=st.sampled_from([">", "outlook", "html", "signature"]),
        twin=st.integers(0, 6).map(lambda one: one == 0),
    )


all_notes = st.tuples(*(notes(number) for number in range(COUNT)))
copies = st.builds(
    Copy,
    note=st.integers(0, COUNT - 1),
    folder=st.integers(0, len(FOLDERS) - 1),
    flags=st.sampled_from(["", "S", "FS", "RS", "DS"]),
    changed=st.booleans(),
)


def position(number: int, depth: int) -> str:
    """A Thread-Index: 22 bytes for the conversation, and 5 for each answer."""
    return base64.b64encode(bytes([1, *[number] * 21, *[depth] * (5 * depth)])).decode()


def text(note: Note, changed: bool) -> bytes:
    # A twin has the Message-ID of the note before it
    name = note.number - 1 if note.twin and note.number else note.number
    lines = [f"From: {PEOPLE[note.sender]}", "To: Bob <bob@example.net>"]
    lines += [f"Subject: Note {note.number}", f"Message-ID: <n{name}@example.org>"]
    if note.dated:
        lines.append(f"Date: Thu, 03 Dec 2026 {10 + note.number // 2}:00:00 +1100")
    parents = [f"<n{one}@example.org>" for one in note.parents]
    if changed:
        parents = parents[1:] if len(parents) > 1 else [*parents, "<n0@example.org>"]
    if note.how == "position":
        lines.append(f"Thread-Index: {position(min(note.parents, default=note.number), changed)}")
    elif parents and note.how == "references":
        lines.append("References: " + " ".join(parents))
    elif parents:
        lines.append(f"In-Reply-To: {parents[-1]}")
    own = [SAID[one] for one in note.says]
    quoted = [SAID[one] for one in note.quotes]
    if note.style == "html":
        lines.append("Content-Type: text/html; charset=utf-8")
        body = [f"<p>{one}</p>" for one in own]
        if quoted:
            body.append(
                "<blockquote>" + "".join(f"<p>{one}</p>" for one in quoted) + "</blockquote>"
            )
    elif not quoted:
        body = own
    elif note.style == ">":
        body = [*own, "", "On Thu, 3 Dec 2026, Bob <bob@example.net> wrote:"]
        body += [f"> {one}" for one in quoted]
    elif note.style == "outlook":
        head = ["From: Bob", "Sent: Thursday, 3 December 2026 9:00 AM", "To: Alice", "Subject: x"]
        body = [*own, "", *head, "", *quoted]
    else:
        body = [*own, "", "-- ", *quoted]
    return ("\n".join([*lines, "", *body]) + "\n").encode()


class Post(World):
    """A world in which files come, change and go."""

    def __init__(self, root: Path, written: tuple[Note, ...]) -> None:
        super().__init__(root)
        self.written = written
        self.files: list[Path] = []

    def add(self, copy: Copy) -> None:
        path = self.put(
            text(self.written[copy.note], copy.changed), FOLDERS[copy.folder], copy.flags
        )
        # Older ones can come later
        os.utime(path, (1_790_000_000 - 1000 * self.serial, 1_790_000_000 - 1000 * self.serial))
        self.files.append(path)

    def change(self, which: int, how: str, copy: Copy) -> None:
        """Do something to a file, if there is any."""
        if not self.files:
            return
        path = self.files.pop(which % len(self.files))
        stem = path.name.split(":")[0]
        if how == "remove":
            path.unlink()
            return
        folder = (
            FOLDERS[copy.folder]
            if how == "move"
            else str(path.parent.parent.relative_to(self.maildir))
        )
        target = self.maildir / folder / "cur" / f"{stem}:2,{copy.flags}"
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
        self.files.append(target)


changes = st.tuples(st.integers(0, 30), st.sampled_from(["remove", "move", "flag"]), copies)
steps = st.lists(
    st.tuples(st.lists(copies, max_size=5), st.lists(changes, max_size=3)), min_size=1, max_size=4
)


def fresh(world: World) -> index.Contents:
    """What a new index of the same mail holds."""
    other = World(world.root / "fresh")
    other.maildir.rmdir()
    other.maildir = world.maildir
    other.make()
    found = index.contents(other.index)
    shutil.rmtree(other.root)
    return found


@given(written=all_notes, history=steps)
def test_any_history(tmp_path_factory, written, history) -> None:
    world = Post(tmp_path_factory.mktemp("post") / "world", written)
    for arrivals, others in history:
        for copy in arrivals:
            world.add(copy)
        for which, how, copy in others:
            world.change(which, how, copy)
        if not world.files:
            world.add(Copy(0, 0, "S", False))
        world.make()
    assert index.contents(world.index) == fresh(world)
    shutil.rmtree(world.root)


@given(written=all_notes, some=st.lists(copies, min_size=2, max_size=8), data=st.data())
def test_any_order(tmp_path_factory, written, some, data) -> None:
    """Messages one at a time, in any order, make the conversations that they make together."""
    world = Post(tmp_path_factory.mktemp("post") / "world", written)
    for copy in some:
        world.add(copy)
    waiting = {path: path.read_bytes() for path in world.files}
    times = {path: path.stat().st_mtime for path in world.files}
    for path in world.files:
        path.unlink()
    for path in data.draw(st.permutations(world.files)):
        path.write_bytes(waiting[path])
        os.utime(path, (times[path], times[path]))
        world.make()
    assert index.contents(world.index) == fresh(world)
    shutil.rmtree(world.root)
