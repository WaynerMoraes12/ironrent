"""O recorte é opcional: se o modelo não carrega, as fotos seguem só com ajustes (sem erro 500)."""

import sys
import types

from app.services import segment


def test_model_that_fails_to_load_means_no_segmenter(monkeypatch):
    fake = types.ModuleType("rembg")

    def broken(name):
        raise PermissionError("sem permissão para ler o modelo")

    fake.new_session = broken
    fake.remove = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "rembg", fake)
    monkeypatch.delenv("IRONRENT_RECORTE", raising=False)
    segment._rembg_segmenter.cache_clear()
    try:
        assert segment.get_segmenter() is None
    finally:
        segment._rembg_segmenter.cache_clear()


def test_disabled_by_env(monkeypatch):
    monkeypatch.setenv("IRONRENT_RECORTE", "0")
    segment._rembg_segmenter.cache_clear()
    try:
        assert segment.get_segmenter() is None
    finally:
        segment._rembg_segmenter.cache_clear()


def test_app_starts_loading_the_model_in_background(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    calls = []
    monkeypatch.setattr(segment, "warm_up", lambda: calls.append("warm"))
    with TestClient(create_app(create_tables=False, warm_up_models=True)):
        pass
    assert calls == ["warm"]
    with TestClient(create_app(create_tables=False, warm_up_models=False)):
        pass
    assert calls == ["warm"]


def test_concurrent_first_calls_load_the_model_once(monkeypatch):
    import threading
    import time

    loads = []
    fake = types.ModuleType("rembg")

    def slow_session(name):
        loads.append(name)
        time.sleep(0.2)
        return object()

    fake.new_session = slow_session
    fake.remove = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "rembg", fake)
    monkeypatch.delenv("IRONRENT_RECORTE", raising=False)
    segment._rembg_segmenter.cache_clear()
    try:
        threads = [threading.Thread(target=segment.get_segmenter) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(loads) == 1
    finally:
        segment._rembg_segmenter.cache_clear()
