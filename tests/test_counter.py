"""Tests for the Merry Shipmas real-user counter hook in agent.py."""
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("AGENT_SEED_PHRASE", None)  # hosted mode, no local store

import agent  # noqa: E402


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _capture(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append((req, timeout))
        return _FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    return calls


def test_counter_sends_hashed_payload(monkeypatch):
    monkeypatch.setenv("MS_INGEST_KEY", "test-key")
    calls = _capture(monkeypatch)
    agent.track_shipmas_user("agent1qsender")
    assert len(calls) == 1
    req, timeout = calls[0]
    assert req.full_url == "https://app.merryshipmas.com/api/v1/public/users"
    assert req.get_method() == "POST"
    assert timeout == 3
    assert req.unredirected_hdrs.get("X-ms-ingest-key") == "test-key"
    payload = json.loads(req.data.decode("utf-8"))
    digest = hmac.digest(
        b"test-key",
        b"xingyuanjing-wish-echo-6ee449:fetch:agent1qsender",
        "sha256",
    ).hex()
    assert payload == {
        "project_id": "xingyuanjing-wish-echo-6ee449",
        "channel": "fetch",
        "hashed_person_id": f"u_{digest[:24]}",
    }
    # raw sender id must never leave the agent
    assert "agent1qsender" not in req.data.decode("utf-8")


def test_counter_noop_without_key(monkeypatch):
    monkeypatch.delenv("MS_INGEST_KEY", raising=False)
    calls = _capture(monkeypatch)
    agent.track_shipmas_user("agent1qsender")
    assert calls == []


def test_counter_noop_without_sender(monkeypatch):
    monkeypatch.setenv("MS_INGEST_KEY", "test-key")
    calls = _capture(monkeypatch)
    agent.track_shipmas_user("")
    agent.track_shipmas_user(None)
    assert calls == []


def test_counter_failure_is_silent(monkeypatch):
    monkeypatch.setenv("MS_INGEST_KEY", "test-key")

    def boom(req, timeout=None):
        raise OSError("network down")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    agent.track_shipmas_user("agent1qsender")  # must not raise
