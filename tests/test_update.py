"""Keeping up with the maildir."""

import os
import re
import resource
import shutil
import signal
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

import pytest

import corpus
import index
from world import World, letter

ALICE = "Alice Baker <alice@example.org>"
HOME = "Alex Example <me@example.com>"


def test_an_index_is_only_made_on_request(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    assert world.fails("find", "tea") == (
        "postie: there's no index yet. Make one, with all of your own addresses\n"
        "Try: postie update --me=ADDRESS,ADDRESS…\n"
    )
    assert "Try: postie update --me=" in world.fails("update")
    assert world.fails("update", "--me=nobody") == 'postie: "nobody" isn\'t an address\n'
    assert not world.index.exists()
    assert re.fullmatch(r"1 message read; as of 20\d\d-\d\d-\d\d \d\d:\d\d\n", world.make().text)
    assert world.make().text.startswith("Nothing new; as of ")
    assert stat.S_IMODE(world.index.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(world.index.stat().st_mode) == 0o600
    world.make("--rebuild")
    assert stat.S_IMODE(world.index.stat().st_mode) == 0o600


REPEATED = {
    "attributes without quotes": ("text/html", "<p ", "a=1 ", ">"),
    "comments in a title that nothing closes": ("text/html", "<title>", "<!--a", ""),
    "empty lines of a quote": ("text/plain", "", ">\n", ""),
    "empty lines between those of a quote": ("text/plain", "", ">\n\n", ""),
    "quotes without an answer": ("text/plain", "", "Bob wrote:\n> x\n", ""),
}


@pytest.mark.parametrize("name", REPEATED)
def test_no_message_keeps_the_program_busy(tmp_path: Path, name: str) -> None:
    """Whatever a message repeats, the time grows with its size, and not with its square."""
    kind, before, piece, after = REPEATED[name]

    def seconds(size: int) -> float:
        world = World(tmp_path / str(size))
        text = before + piece * (size // len(piece)) + after
        heading = f"From: {ALICE}\nMessage-ID: <long@mail.example>\nContent-Type: {kind}\n\n"
        world.put((heading + text).encode())
        start = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        world.make()
        world.says("read", "long@mail.example")
        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - start

    assert seconds(800_000) < 24 * seconds(100_000)


def test_an_empty_maildir_has_no_known_time(world: World) -> None:
    assert world.make().text == "Nothing new; as of no known time\n"
    assert world.says("find", "tea").startswith("No messages; as of no known time\n")
    assert world.objects("find", "tea")[-1]["as_of"] is None


def test_the_usual_places(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.run("update", "--me=me@example.com", POSTIE_INDEX="")
    assert (world.root / ".cache/postie/index.db").is_file()
    outcome = world.run("find", "tea", POSTIE_INDEX="", XDG_CACHE_HOME=str(world.root / ".cache"))
    assert "1 message; as of" in outcome.text


def test_find_and_read_see_new_mail_by_themselves(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.make()
    path = world.put(letter(ALICE, HOME, "Milk", "Milk?", name="milk"))
    assert world.names("") == ["tea", "milk"] or world.names("") == ["milk", "tea"]
    assert "Milk?" in world.says("read", "milk@mail.example")
    path.unlink()
    assert world.names("milk") == []
    assert "No messages" in world.says("find", "id:milk@mail.example")


def test_an_id_outlives_a_move_and_new_flags(world: World) -> None:
    path = world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"), flags="")
    world.make()
    before = world.objects("find", "tea")[0]
    target = world.maildir / "work/Archive/cur" / path.name.replace(":2,", ":2,FRS")
    target.parent.mkdir(parents=True)
    path.rename(target)
    after = world.objects("find", f"id:{before['id'][:6]}")[0]
    assert after["id"] == before["id"]
    assert [place["path"] for place in after["places"]] == [str(target)]
    assert (after["unread"], after["flagged"], after["answered"]) == (False, True, True)
    assert world.says("path", before["id"][:6]) == f"{target}\n"


def test_two_new_names_for_one_file_are_two_copies(world: World) -> None:
    path = world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"), flags="")
    world.make()
    copies = [path.with_name(path.name + flag) for flag in ("F", "S")]
    shutil.copy(path, copies[0])
    path.rename(copies[1])
    found = world.objects("find", "tea")[0]
    assert sorted(place["path"] for place in found["places"]) == [str(copy) for copy in copies]
    assert (found["unread"], found["flagged"]) == (False, True)


def test_much_new_mail_is_left_to_update(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.make()
    for number in range(3001):
        world.put(f"From: a@example.org\nMessage-ID: <{number}@x>\nSubject: Many\n\nx\n".encode())
    text = world.says("find", "tea")
    assert text.endswith("\nNote: 3001 new messages aren't in the index yet: run postie update\n")
    assert world.objects("find", "tea")[-1]["notes"] == [
        "3001 new messages aren't in the index yet: run postie update"
    ]
    world.make()
    assert "20 of 3001, best first" in world.says("find", "many")


def test_other_addresses_or_another_maildir_make_it_again(world: World) -> None:
    world.put(letter("Other <other@example.com>", ALICE, "Tea", "Tea?", name="tea"))
    world.make()
    assert world.names("from:me") == []
    world.run("update", "--me=other@example.com")
    assert world.names("from:me") == ["tea"]
    # Without options it stays as it was made
    assert "Nothing new" in world.says("update")
    other = World(world.root / "other")
    other.put(letter("Other <other@example.com>", ALICE, "Milk", "Milk?", name="milk"))
    world.run("update", f"--maildir={other.maildir}")
    assert world.names("from:me") == ["milk"]


def test_another_versions_index_is_made_again(world: World) -> None:
    world.put(letter(HOME, ALICE, "Tea", "Tea?", name="tea"))
    world.make()
    before = index.contents(world.index)
    with sqlite3.connect(world.index) as database:
        database.execute("PRAGMA user_version = 4")
    database.close()
    assert world.fails("find", "tea") == (
        "postie: another version of postie made the index, so it has to be made again\nTry: postie update\n"
    )
    world.make()
    assert index.contents(world.index) == before
    assert world.names("from:me") == ["tea"]


def test_a_version_that_kept_the_addresses_in_another_way(world: World) -> None:
    world.put(letter(HOME, ALICE, "Tea", "Tea?", name="tea"))
    world.make()
    with sqlite3.connect(world.index) as database:
        database.execute("PRAGMA user_version = 4")
        database.execute("DROP TABLE about")
    database.close()
    assert world.fails("find", "tea") == (
        "postie: another version of postie made the index, so it has to be made again\n"
        "Try: postie update --me=ADDRESS,ADDRESS… --maildir=DIR\n"
    )
    assert "Try: postie update --me=ADDRESS,ADDRESS…" in world.fails("update")
    world.run("update", "--me=me@example.com", f"--maildir={world.maildir}")
    assert world.names("from:me") == ["tea"]


def test_a_broken_index_can_be_made_again(world: World) -> None:
    world.put(letter(HOME, ALICE, "Tea", "Tea?", name="tea"))
    world.make()
    world.index.write_bytes(b"not an index" * 1000)
    assert world.fails("find", "tea").startswith("postie: the index: ")
    assert "Try: postie update" in world.fails("update")
    assert (
        world.run("update", "--rebuild", "--me=me@example.com", f"--maildir={world.maildir}").status
        == 0
    )
    assert world.names("from:me") == ["tea"]


def test_an_empty_maildir_is_a_disk_that_is_not_there(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.make()
    shutil.move(world.maildir, world.root / "away")
    world.maildir.mkdir()
    assert "it's empty" in world.fails("update")
    text = world.says("find", "tea")
    assert "Alice Baker  Tea" in text and "Note: the index wasn't brought up to date" in text


def test_files_that_are_not_messages(world: World) -> None:
    good = world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    bad = world.put(b"\x00\x01\x02 no headers here")
    outcome = world.make()
    assert "1 message read" in outcome.text or "2 messages read" in outcome.text
    assert str(bad) in outcome.errors and str(good) not in outcome.errors
    assert world.names("") == ["tea"]


def test_a_link_to_a_folder_is_left_out(world: World) -> None:
    link = world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea")).with_name("1.host:2,S")
    link.symlink_to(world.root)
    outcome = world.make()
    assert "messages read" in outcome.text
    assert outcome.errors == f"Left out: {link}: it's a folder\n"
    assert "Nothing new" in world.make().text
    assert world.names("") == ["tea"]


def test_a_file_that_would_fill_the_memory_is_left_out(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "At three?", name="tea"))
    huge = world.put(letter(ALICE, HOME, "Films", "All of them", name="films"))
    os.truncate(huge, 1_000_000_001)
    assert f"Left out: {huge}: it's too large for a message\n" in world.make().errors
    assert world.names("") == ["tea"]


def test_several_at_once(world: World) -> None:
    corpus.write(world.root / "all", corpus.generate(seed=5, count=150))
    world.maildir.rmdir()
    world.maildir = world.root / "all"
    options = ["--me=" + ",".join(corpus.ME), f"--maildir={world.maildir}"]
    running = [world.start("update", *options) for _ in range(8)]
    for process in running:
        with process:
            text, errors = process.communicate(timeout=120)
            assert process.returncode == 0, text + errors
    other = World(world.root / "other")
    other.maildir = world.maildir
    other.make()
    assert index.contents(world.index) == index.contents(other.index)


@pytest.mark.parametrize("journal", ["", "wal"])
def test_a_file_without_tables_is_no_index(world: World, journal: str) -> None:
    world.put(letter(ALICE, HOME, "Tea", "At three?", name="tea"))
    world.index.parent.mkdir(parents=True, exist_ok=True)
    world.index.touch()
    if journal:
        with closing(sqlite3.connect(world.index)) as empty:
            empty.execute(f"PRAGMA journal_mode = {journal}")
    assert "there's no index yet" in world.fails("find", "tea")
    assert "postie update --me=" in world.fails("update")
    assert world.run("update", "--me=me@example.com", f"--maildir={world.maildir}").status == 0
    assert world.names("tea") == ["tea"]


def test_an_update_that_was_cut_short_goes_on(world: World) -> None:
    corpus.write(world.root / "all", corpus.generate(seed=6, count=400))
    world.maildir.rmdir()
    world.maildir = world.root / "all"
    other = World(world.root / "other")
    other.maildir = world.maildir
    other.make()
    options = ["--me=" + ",".join(corpus.ME), f"--maildir={world.maildir}"]
    for pause in (0.02, 0.05, 0.1, 0.2, 0.3):
        with world.start("update", *options) as process:
            time.sleep(pause)
            process.send_signal(signal.SIGKILL)
        if world.index.exists():
            outcome = world.run("find", "budget")
            assert outcome.status == 0 or "Try: postie update" in outcome.text
    assert world.run("update", *options).status == 0
    assert index.contents(world.index) == index.contents(other.index)


def test_an_update_removes_what_a_stopped_one_left(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.make()
    left = [
        world.index.with_name("index.db.new" + ending)
        for ending in ("", "-journal", "-wal", "-shm")
    ]
    for one in left:
        one.write_bytes(b"half an index")
    assert "Nothing new" in world.make().text
    assert not [one for one in left if one.exists()]
    assert world.names("tea") == ["tea"]


def test_a_search_can_go_on_while_the_index_is_made_again(world: World) -> None:
    world.put(letter(ALICE, HOME, "Tea", "Tea?", name="tea"))
    world.make()
    with closing(sqlite3.connect(f"file:{world.index}?mode=ro", uri=True)) as search:
        search.execute("BEGIN")
        assert search.execute("SELECT count(*) FROM message").fetchone() == (1,)
        # The log of the old index keeps this change, because the search doesn't see it
        world.put(letter(ALICE, HOME, "Milk", "Milk?", name="milk"))
        world.make()
        assert world.index.with_name("index.db-wal").stat().st_size > 0
        world.make("--rebuild")
        assert sorted(world.names("from:alice")) == ["milk", "tea"]
        assert search.execute("SELECT count(*) FROM message").fetchone() == (1,)
    assert sorted(world.names("from:alice")) == ["milk", "tea"]
    with closing(sqlite3.connect(world.index)) as database:
        assert database.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_the_maildir_is_never_written_to(everything: World) -> None:
    def state() -> dict[str, tuple[int, int]]:
        found = {}
        for folder, _, files in os.walk(everything.maildir):
            for name in [*files, "."]:
                known = os.stat(os.path.join(folder, name))
                found[os.path.join(folder, name)] = (known.st_mtime_ns, known.st_mode)
        return found

    before = state()
    everything.make()
    everything.says("find", "budget", "--threads")
    everything.says("find", "budget", "--json", "--all")
    everything.says("read", *[one["id"] for one in everything.objects("find")[:5]])
    assert state() == before
