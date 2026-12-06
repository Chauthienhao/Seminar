from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from app import synthesizer


@pytest.fixture(autouse=True)
def empty_cache(monkeypatch):
    with synthesizer._cache_lock:
        synthesizer._cache.clear()
        synthesizer._cache_bytes = 0
        synthesizer._inflight.clear()
    monkeypatch.setattr(synthesizer.settings, "CACHE_MAX_ITEMS", 200)
    monkeypatch.setattr(synthesizer.settings, "CACHE_MAX_BYTES", 1024)


def test_identical_concurrent_requests_generate_once(monkeypatch):
    started = Event()
    release = Event()
    calls = []

    class FakeSpeech:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        def write_to_fp(self, buffer):
            started.set()
            assert release.wait(timeout=5)
            buffer.write(b"ID3-audio")

    monkeypatch.setattr(synthesizer, "gTTS", FakeSpeech)
    with ThreadPoolExecutor(max_workers=4) as executor:
        first = executor.submit(synthesizer.synthesize, "Xin chào", "vi")
        assert started.wait(timeout=5)
        others = [executor.submit(synthesizer.synthesize, "Xin chào", "vi") for _ in range(3)]
        release.set()
        assert first.result(timeout=5) == b"ID3-audio"
        assert all(task.result(timeout=5) == b"ID3-audio" for task in others)
    assert len(calls) == 1
    assert calls[0]["timeout"][0] == 5
    assert synthesizer._inflight == {}


def test_cache_memory_limit_evicts_old_audio(monkeypatch):
    class FakeSpeech:
        def __init__(self, **kwargs):
            pass

        def write_to_fp(self, buffer):
            buffer.write(b"x" * 8)

    monkeypatch.setattr(synthesizer, "gTTS", FakeSpeech)
    monkeypatch.setattr(synthesizer.settings, "CACHE_MAX_BYTES", 10)
    synthesizer.synthesize("one", "en")
    synthesizer.synthesize("two", "en")
    assert len(synthesizer._cache) == 1
    assert synthesizer._cache_bytes == 8
    assert synthesizer._cache_key("two", "en") in synthesizer._cache


def test_synthesis_failure_can_be_retried(monkeypatch):
    class BrokenSpeech:
        def __init__(self, **kwargs):
            raise RuntimeError("network unavailable")

    monkeypatch.setattr(synthesizer, "gTTS", BrokenSpeech)
    with pytest.raises(RuntimeError):
        synthesizer.synthesize("retry", "en")
    assert synthesizer._inflight == {}
    assert not synthesizer._cache
