"""Unit tests for LLM SHA-256 deterministic cache and replay mode."""

from __future__ import annotations

import pytest

from taskfactory.llm import CacheMissError, LLMClient, ManualResponseRequired


def test_replay_cache_miss_raises(tmp_path):
    client = LLMClient(backend="replay", cache_dir=tmp_path)
    with pytest.raises(CacheMissError):
        client.complete("sys", "user", tag="test")


def test_manual_roundtrip_populates_replay_cache(tmp_path):
    manual = LLMClient(backend="manual", cache_dir=tmp_path, model="test-model")
    with pytest.raises(ManualResponseRequired):
        manual.complete("sys", "hello", tag="t1")

    pending = list((tmp_path / "pending").glob("*.prompt.md"))
    assert len(pending) == 1
    resp_path = pending[0].with_name(pending[0].name.replace(".prompt.md", ".response.md"))
    resp_path.write_text("cached-answer", encoding="utf-8")

    r1 = manual.complete("sys", "hello", tag="t1")
    assert r1.text == "cached-answer"
    assert r1.from_cache is False

    replay = LLMClient(backend="replay", cache_dir=tmp_path, model="test-model")
    r2 = replay.complete("sys", "hello", tag="t1")
    assert r2.text == "cached-answer"
    assert r2.from_cache is True
