"""The repository About script: valid topics, a preview before any change, and no writes without "yes"."""

import importlib.util
import json
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load():
    spec = importlib.util.spec_from_file_location("github_about", ROOT / "scripts" / "github_about.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeGitHub:
    def __init__(self, description="", topics=None):
        self.state = {"description": description, "topics": topics or [], "html_url": "https://github.com/o/r"}
        self.calls = []

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "PATCH":
            self.state["description"] = body["description"]
        if method == "PUT":
            self.state["topics"] = body["names"]
        return json.loads(json.dumps(self.state))


def args(**kw):
    return Namespace(**{"repo": "o/r", "bio": "short", "dry_run": False, "yes": False, **kw})


def test_topics_follow_github_rules():
    about = load()
    assert about.validate_topics(list(about.TOPICS)) == about.TOPICS
    assert len(about.TOPICS) <= 20
    with pytest.raises(ValueError):
        about.validate_topics(["Has Spaces"])
    with pytest.raises(ValueError):
        about.validate_topics([f"t{i}" for i in range(21)])


def test_dry_run_changes_nothing():
    about = load()
    fake = FakeGitHub()
    assert about.run(args(dry_run=True), github=fake) == 0
    assert [m for m, _, _ in fake.calls] == ["GET"]


def test_nothing_is_written_without_yes():
    about = load()
    fake = FakeGitHub()
    assert about.run(args(), github=fake, ask=lambda prompt: "no") == 1
    assert [m for m, _, _ in fake.calls] == ["GET"]


def test_yes_applies_bio_and_topics_and_verifies():
    about = load()
    fake = FakeGitHub(description="old", topics=["old-topic"])
    assert about.run(args(bio="detailed"), github=fake, ask=lambda prompt: "yes") == 0
    methods = [(m, p) for m, p, _ in fake.calls]
    assert methods == [
        ("GET", "/repos/o/r"),
        ("PATCH", "/repos/o/r"),
        ("PUT", "/repos/o/r/topics"),
        ("GET", "/repos/o/r"),
    ]
    assert fake.state["description"] == about.BIOS["detailed"]
    assert fake.state["topics"] == about.TOPICS


def test_already_up_to_date_makes_no_writes():
    about = load()
    fake = FakeGitHub(description=about.BIOS["short"], topics=list(about.TOPICS))
    assert about.run(args(), github=fake, ask=lambda prompt: "yes") == 0
    assert [m for m, _, _ in fake.calls] == ["GET"]


def test_requests_are_sent_to_the_rest_api_with_the_token():
    about = load()
    sent = []

    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return self.body

    def opener(request, context=None, timeout=None):
        sent.append(request)
        return Response(b'{"ok": true}')

    github = about.GitHub("tok-123", opener=opener)
    github.call("PUT", "/repos/o/r/topics", {"names": ["qa"]})
    request = sent[0]
    assert request.full_url == "https://api.github.com/repos/o/r/topics"
    assert request.get_method() == "PUT"
    assert request.headers["Authorization"] == "Bearer tok-123"
    assert json.loads(request.data) == {"names": ["qa"]}
