"""NEXUS Audio 로컬 HTTP IPC 비동기 레이어 송신 클라이언트 및 MainWindow 연동 검증."""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from core.actions import ActionExecutor  # noqa: E402
from core.config_store import ConfigStore  # noqa: E402
from core.context_watcher import ContextWatcher  # noqa: E402
from core.device_registry import DeviceRegistry  # noqa: E402
from core.engine_manager import EngineManager  # noqa: E402
from core.nexus_audio_client import (  # noqa: E402
    DEFAULT_NEXUS_AUDIO_URL,
    NexusAudioClient,
    normalize_base_url,
)
from core.window_orchestrator import WindowOrchestrator  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


class _MockLayerServer:
    """`127.0.0.1:0`에 바인딩되는 경량 로컬 IPC 수신 mock HTTP 서버."""

    def __init__(self) -> None:
        self.received: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self.event = threading.Event()
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length)
                try:
                    body = json.loads(raw_body.decode("utf-8"))
                except Exception:
                    body = {}
                with parent._lock:
                    parent.received.append(
                        {
                            "path": self.path,
                            "content_type": self.headers.get("Content-Type", ""),
                            "body": body,
                        }
                    )
                    parent.event.set()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                del format, args

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = int(self.server.server_address[1])
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def clear(self) -> None:
        with self._lock:
            self.received.clear()
            self.event.clear()

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.received)

    def wait_for_count(self, count: int, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.snapshot()) >= count:
                return True
            time.sleep(0.015)
        return False

    def __enter__(self) -> _MockLayerServer:
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=1.5)


def _find_unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_url_normalization() -> None:
    assert normalize_base_url("") == DEFAULT_NEXUS_AUDIO_URL
    assert normalize_base_url("  127.0.0.1:49210/  ") == "http://127.0.0.1:49210"
    assert normalize_base_url("http://127.0.0.1:49210/api/layer/") == "http://127.0.0.1:49210"
    assert normalize_base_url("https://localhost:5000/api/layer") == "https://localhost:5000"


def test_valid_post_payload_and_proxy_bypass() -> None:
    old_http = os.environ.get("HTTP_PROXY")
    old_https = os.environ.get("HTTPS_PROXY")
    os.environ["HTTP_PROXY"] = "http://127.0.0.1:1"
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:1"
    try:
        with _MockLayerServer() as srv:
            client = NexusAudioClient(
                base_url=srv.base_url, enabled=True, timeout_sec=0.3, debounce_sec=0.05
            )
            try:
                assert client.notify_layer("bim", "Revit.exe") is True
                assert srv.wait_for_count(1, timeout=1.5), "Expected POST /api/layer"
                first = srv.snapshot()[0]
                assert first["path"] == "/api/layer"
                assert "application/json" in first["content_type"]
                assert first["body"] == {"layer": "bim", "program": "Revit.exe"}

                # '-'는 빈 문자열로 정규화되어야 함
                srv.clear()
                assert client.notify_layer("default", "-", immediate=True) is True
                assert srv.wait_for_count(1, timeout=1.5)
                assert srv.snapshot()[0]["body"] == {"layer": "default", "program": ""}
            finally:
                client.stop()
                assert not client.is_running
    finally:
        if old_http is None:
            os.environ.pop("HTTP_PROXY", None)
        else:
            os.environ["HTTP_PROXY"] = old_http
        if old_https is None:
            os.environ.pop("HTTPS_PROXY", None)
        else:
            os.environ["HTTPS_PROXY"] = old_https
    print("[1/5] Valid POST Payload, '-' Normalization & Proxy Bypass OK")


def test_server_down_non_blocking_no_exception() -> None:
    closed_port = _find_unused_port()
    client = NexusAudioClient(
        base_url=f"http://127.0.0.1:{closed_port}",
        enabled=True,
        timeout_sec=0.3,
        debounce_sec=0.04,
    )
    try:
        t0 = time.monotonic()
        assert client.notify_layer("media", "MinimalMediaPlayer.exe") is True
        elapsed = time.monotonic() - t0
        assert elapsed < 0.05, f"notify_layer blocked UI thread: {elapsed:.4f}s"
        # 워커가 실제로 타임아웃/거부 예외를 조용히 소비하도록 대기
        time.sleep(0.45)
        assert client.is_running
    finally:
        client.stop()
        assert not client.is_running
    print(f"[2/5] Server-Down Non-Blocking ({elapsed * 1000:.2f}ms) & Silent Failure OK")


def test_coalescing_debounce() -> None:
    with _MockLayerServer() as srv:
        client = NexusAudioClient(
            base_url=srv.base_url, enabled=True, timeout_sec=0.3, debounce_sec=0.08
        )
        try:
            for layer in ("default", "bim", "media", "cad", "final_layer"):
                assert client.notify_layer(layer, "Code.exe") is True
                time.sleep(0.004)
            assert srv.wait_for_count(1, timeout=1.5), "Expected coalesced POST"
            time.sleep(0.18)
            items = srv.snapshot()
            assert len(items) == 1, f"Expected exactly 1 coalesced POST, got {len(items)}: {items}"
            assert items[0]["body"] == {"layer": "final_layer", "program": "Code.exe"}
        finally:
            client.stop()
            assert not client.is_running
    print("[3/5] Continuous Switch Coalescing (5 -> 1 Latest) OK")


def test_stop_cleans_up_worker_thread() -> None:
    client = NexusAudioClient(base_url=DEFAULT_NEXUS_AUDIO_URL, enabled=True)
    client.start()
    assert client.is_running
    client.stop(join_timeout=1.0)
    assert not client.is_running
    # stop() 이후에는 새 요청 무시
    assert client.notify_layer("bim", "Revit.exe") is False
    # 재시작 가능 여부 확인
    client.start()
    assert client.is_running
    client.stop(join_timeout=1.0)
    assert not client.is_running
    print("[4/5] Worker Thread Lifecycle & Cleanup OK")


def test_main_window_and_settings_integration() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    # Python 참조를 유지해야 함수 종료 전 QApplication이 조기 파괴되지 않음
    assert app is not None

    with _MockLayerServer() as srv, tempfile.TemporaryDirectory() as tmp_dir:
        cfg_path = Path(tmp_dir) / "config.json"
        store = ConfigStore(cfg_path)
        cfg = store.load()
        assert cfg["settings"]["nexus_audio_sync_enabled"] is True
        assert cfg["settings"]["nexus_audio_url"] == DEFAULT_NEXUS_AUDIO_URL

        store.settings["nexus_audio_url"] = srv.base_url
        store.save()

        reg = DeviceRegistry()
        eng = EngineManager(registry=reg)
        watcher = ContextWatcher(ignore_self=True)
        orch = WindowOrchestrator(init_dpi_v2=False)
        executor = ActionExecutor(dry_run=True, layers=store.list_layers())

        win = MainWindow(
            config_store=store,
            registry=reg,
            engine_manager=eng,
            context_watcher=watcher,
            orchestrator=orch,
            executor=executor,
        )

        # ① 초기 기동 1회 전송 확인
        assert srv.wait_for_count(1, timeout=1.5), "Expected initial layer sync POST"
        assert srv.snapshot()[-1]["body"]["layer"] == "default"

        # ② 레이어 변경 시 활성 프로세스와 함께 비동기 전송 확인
        srv.clear()
        win._active_process = "Revit.exe"  # noqa: SLF001
        executor.shift_layer("bim", mode="set")
        assert srv.wait_for_count(1, timeout=1.5), "Expected POST on layer shift"
        assert srv.snapshot()[-1]["body"] == {"layer": "bim", "program": "Revit.exe"}

        # ③ Settings UI 연동 OFF -> 자동 전송 차단 + config.json 저장
        srv.clear()
        win.settings_page.nexus_audio_sync_chk.setChecked(False)
        assert store.settings["nexus_audio_sync_enabled"] is False
        executor.shift_layer("media", mode="set")
        time.sleep(0.2)
        assert len(srv.snapshot()) == 0, "Expected no auto-POST when sync disabled"

        # ④ '현재 레이어 즉시 전송' 버튼 -> 비활성 상태여도 1회 수동 즉시 전송
        win.settings_page.nexus_audio_send_btn.click()
        assert srv.wait_for_count(1, timeout=1.5), "Expected immediate manual POST"
        assert srv.snapshot()[-1]["body"] == {"layer": "media", "program": "Revit.exe"}

        # ⑤ URL 정규화 및 저장 확인
        win.settings_page.nexus_audio_url_edit.setText(f"{srv.base_url}/api/layer/")
        win.settings_page.nexus_audio_url_edit.editingFinished.emit()
        reloaded = ConfigStore(cfg_path).load()
        assert reloaded["settings"]["nexus_audio_url"] == srv.base_url
        assert reloaded["settings"]["nexus_audio_sync_enabled"] is False

        # ⑥ force_quit() 호출 시 워커 스레드 종료 확인
        win.force_quit()
        assert not win.audio_client.is_running

    print("[5/5] MainWindow + SettingsPage Integration & Persistence OK")


def main() -> int:
    test_url_normalization()
    test_valid_post_payload_and_proxy_bypass()
    test_server_down_non_blocking_no_exception()
    test_coalescing_debounce()
    test_stop_cleans_up_worker_thread()
    test_main_window_and_settings_integration()
    print("\nALL NEXUS AUDIO IPC CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
