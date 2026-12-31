"""A maildir with an index of its own, and the program to try on them."""

import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.policy import default
from email.utils import format_datetime
from pathlib import Path
from typing import IO
from zoneinfo import ZoneInfo

PROGRAM = Path(os.environ.get("POSTIE", Path(__file__).parent.parent / ".work/postie-test"))
ME = ("me@example.com", "me@work.example.edu")
ZONE = ZoneInfo("Australia/Sydney")


@dataclass(frozen=True)
class Outcome:
    text: str
    errors: str
    status: int


def at(text: str) -> datetime:
    """A time in the zone that the tests run in, such as ``2026-12-03 14:05``."""
    return datetime.fromisoformat(text).replace(tzinfo=ZONE)


def letter(
    sender: str,
    to: str,
    subject: str,
    body: str | None = None,
    *,
    when: str | datetime = "2026-12-03 14:05",
    name: str,
    answers: tuple[str, ...] = (),
    html: str | None = None,
    files: tuple[tuple[str, str, bytes], ...] = (),
    **headers: str,
) -> bytes:
    """A message. ``name`` is the first part of its Message-ID, ``answers`` has those of the
    messages before it, and each file has a name, a type and its contents."""
    message = EmailMessage(policy=default.clone(max_line_length=998, cte_type="8bit"))
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = format_datetime(at(when) if isinstance(when, str) else when)
    message["Message-ID"] = f"<{name}@mail.example>"
    if answers:
        message["In-Reply-To"] = f"<{answers[-1]}@mail.example>"
        message["References"] = " ".join(f"<{one}@mail.example>" for one in answers)
    for header, value in headers.items():
        message[header.replace("_", "-")] = value
    if body is not None:
        message.set_content(body)
        if html is not None:
            message.add_alternative(html, subtype="html")
    elif html is not None:
        message.set_content(html, subtype="html")
    for file_name, kind, contents in files:
        main, sub = kind.split("/")
        message.add_attachment(contents, maintype=main, subtype=sub, filename=file_name)
    return message.as_bytes()


class World:
    """One maildir and one index."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.maildir = root / "Maildir"
        self.index = root / "cache/index.db"
        self.serial = 0
        self.maildir.mkdir(parents=True)

    def put(self, data: bytes, folder: str = "home/INBOX", flags: str = "S") -> Path:
        """File a message."""
        self.serial += 1
        for part in ("cur", "new", "tmp"):
            (self.maildir / folder / part).mkdir(parents=True, exist_ok=True)
        path = self.maildir / folder / "cur" / f"17000{self.serial:05}.M1P1.host:2,{flags}"
        path.write_bytes(data)
        return path

    def start(
        self, *words: str, output: int | IO[str] = subprocess.PIPE, **settings: str
    ) -> subprocess.Popen[str]:
        """Start the program with nothing of this machine's but its system."""
        environment = {
            "HOME": str(self.root),
            "PATH": os.environ["PATH"],
            "TZ": ZONE.key,
            "POSTIE_INDEX": str(self.index),
        } | {name: value for name, value in os.environ.items() if name.startswith("CINCH_")}
        return subprocess.Popen(
            [PROGRAM, *words],
            env=environment | settings,
            cwd=self.root,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
        )

    def run(self, *words: str, **settings: str) -> Outcome:
        with self.start(*words, output=subprocess.PIPE, **settings) as process:
            try:
                text, errors = process.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
        assert process.returncode in (0, 1), f"{words} ended with {process.returncode}: {errors}"
        assert "compiler bug" not in errors, errors
        return Outcome(text, errors, process.returncode)

    def make(self, *words: str) -> Outcome:
        """Make the index, or bring it up to date."""
        first = [] if self.index.exists() else ["--me=" + ",".join(ME), f"--maildir={self.maildir}"]
        outcome = self.run("update", *first, *words)
        assert outcome.status == 0, outcome
        return outcome

    def says(self, *words: str) -> str:
        """What a command that has to succeed prints."""
        outcome = self.run(*words)
        assert (outcome.status, outcome.errors) == (0, ""), outcome
        return outcome.text

    def fails(self, *words: str) -> str:
        """What a command that has to fail says."""
        outcome = self.run(*words)
        assert outcome.status == 1, outcome
        return outcome.errors if words[0] == "path" else outcome.text

    def objects(self, *words: str) -> list[dict]:
        """The objects that a command gives with ``--json``."""
        return [json.loads(line) for line in self.says(*words, "--json").splitlines()]

    def names(self, *words: str) -> list[str]:
        """The names of the messages that a query finds, newest first."""
        return self.best("--newest", *words)

    def best(self, *words: str) -> list[str]:
        """The names of the messages that a query finds, in the usual order."""
        found = self.objects("find", "--all", *words)
        return [str(one["message_id"]).removesuffix("@mail.example") for one in found[:-1]]

    def id(self, name: str) -> str:
        """The short ID of a message."""
        return self.says("find", f"id:{name}@mail.example").split()[0]
