"""What `postie people` lists."""

import pytest

from world import World, letter

HOME = "Alex Example <me@example.com>"
ALICE = "Alice Baker <alice@example.org>"


@pytest.fixture
def mail(world: World) -> World:
    def put(sender: str, to: str, day: int, folder: str = "home/INBOX") -> None:
        name = f"{day}-{world.serial}"
        world.put(
            letter(sender, to, "Tea", "Hi", when=f"2026-11-{day:02} 09:00", name=name), folder
        )

    put(HOME, "alice@example.org", 3, "home/Sent")
    put(ALICE, HOME, 4)
    put(ALICE, HOME, 5)
    put("A. Baker <alice@example.org>", HOME, 20)
    put(HOME, "Alicia Chen <achen@work.example>", 8, "home/Sent")
    put("Malice <malice@mail.example>", HOME, 21)
    put('"x@alice.example" <x@alice.example>', HOME, 2)
    put("Alice Prize <prize@spam.example>", HOME, 22, "home/Junk Email")
    world.make()
    return world


def test_those_the_owner_wrote_to_come_first(mail: World) -> None:
    assert mail.says("people", "ali").splitlines()[:-1] == [
        "Alicia Chen <achen@work.example>  [you last wrote on 2026-11-08]",
        "Alice Baker <alice@example.org>  [you last wrote on 2026-11-03]",
        "Malice <malice@mail.example>  [last in mail on 2026-11-21]",
        "x@alice.example  [last in mail on 2026-11-02]",
    ]
    assert mail.says("people", "alex").startswith(
        "Alex Example <me@example.com>  [you]\n1 person; "
    )


def test_part_of_a_name_or_an_address(mail: World) -> None:
    def addresses(*words: str) -> list[str]:
        return [one["address"] for one in mail.objects("people", *words)[:-1]]

    assert addresses("alice@exam") == addresses("BAKER") == ["alice@example.org"]
    assert addresses("chen", "alicia") == addresses("@work.example") == ["achen@work.example"]
    assert set(addresses()) == set(addresses("--all")) and len(addresses()) == 5


def test_json(mail: World) -> None:
    [first, last] = mail.objects("people", "ali", "-n", "1")
    assert first == {
        "name": "Alicia Chen",
        "address": "achen@work.example",
        "mine": False,
        "written": "2026-11-08T09:00:00+11:00",
        "last": "2026-11-08T09:00:00+11:00",
    }
    assert (last["total"], last["shown"]) == (4, 1) and last["as_of"]
    assert mail.objects("people", "malice")[0]["written"] is None
    assert "1 of 4 people, those you wrote to last first (-n 50, or --all)" in mail.says(
        "people", "ali", "-n", "1"
    )


def test_nobody(mail: World) -> None:
    [_, near] = mail.says("people", "alise").splitlines()
    assert near.startswith(
        'Nobody has "alise" in a name or an address. The closest: Alice Baker <alice@example.org>, '
    )
    assert mail.objects("people", "alise")[0]["total"] == 0
