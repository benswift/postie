"""Fixtures: a world for each test, and one with the made-up corpus for all of them."""

from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

import corpus
from world import ME, World

settings.register_profile(
    "usual", max_examples=100, deadline=None, suppress_health_check=list(HealthCheck)
)
settings.register_profile("long", settings.get_profile("usual"), max_examples=3000)
settings.load_profile("usual")


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "world")


@pytest.fixture(scope="session")
def everything(tmp_path_factory: pytest.TempPathFactory) -> World:
    """The corpus, indexed. Tests only read it."""
    world = World(tmp_path_factory.mktemp("everything") / "world")
    world.maildir.rmdir()
    corpus.write(world.maildir, corpus.generate())
    assert tuple(corpus.ME) == ME
    world.make()
    return world
