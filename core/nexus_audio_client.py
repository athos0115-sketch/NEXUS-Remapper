"""NEXUS Audio 로컬 HTTP IPC 비동기 레이어 송신 클라이언트 모듈.

메인 UI 스레드를 절대 블로킹하지 않도록 단일 데몬 워커 스레드와
1슬롯 최신 상태 유지(coalescing / debounce 80ms) 큐로 동작하며,
시스템 프록시(AppGuard/PAC 등)를 우회하는 `ProxyHandler({})` 오프너만 사용한다.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from typing import Final

DEFAULT_NEXUS_AUDIO_URL: Final[str] = "http://127.0.0.1:49210"
DEFAULT_TIMEOUT_SEC: Final[float] = 0.3
DEFAULT_DEBOUNCE_SEC: Final[float] = 0.08
LAYER_ENDPOINT_PATH: Final[str] = "/api/layer"


def normalize_base_url(url: str) -> str:
    """수신 서버 URL을 정규화하여 끝 슬래시 및 `/api/layer`가 제거된 베이스 URL을 반환한다."""
    cleaned = str(url or "").strip()
    if not cleaned:
        return DEFAULT_NEXUS_AUDIO_URL

    if not cleaned.lower().startswith(("http://", "https://")):
        cleaned = f"http://{cleaned}"

    cleaned = cleaned.rstrip("/")
    if cleaned.lower().endswith(LAYER_ENDPOINT_PATH):
        cleaned = cleaned[: -len(LAYER_ENDPOINT_PATH)].rstrip("/")

    return cleaned or DEFAULT_NEXUS_AUDIO_URL


class NexusAudioClient:
    """로컬 NEXUS Audio HTTP IPC 서버로 활성 레이어 상태를 비동기 송신한다."""

    def __init__(
        self,
        base_url: str = DEFAULT_NEXUS_AUDIO_URL,
        enabled: bool = True,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        debounce_sec: float = DEFAULT_DEBOUNCE_SEC,
    ) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)

        self._base_url: str = normalize_base_url(base_url)
        self._enabled: bool = bool(enabled)
        self._timeout_sec: float = max(0.05, float(timeout_sec))
        self._debounce_sec: float = max(0.0, float(debounce_sec))

        # 시스템 프록시를 우회하는 전용 오프너 고정 생성 (urlopen 직접 호출 금지)
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        self._pending: tuple[str, str] | None = None
        self._pending_ready_at: float = 0.0
        self._stop_requested: bool = False
        self._thread: threading.Thread | None = None

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def base_url(self) -> str:
        with self._lock:
            return self._base_url

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def _ensure_worker_locked(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._worker_loop,
            name="NexusAudioIpcWorker",
            daemon=True,
        )
        self._thread.start()

    def start(self) -> None:
        """워커 스레드를 명시적으로 시작한다 (`stop()` 이후 재사용 가능)."""
        with self._cond:
            self._stop_requested = False
            self._ensure_worker_locked()

    def configure(
        self,
        *,
        enabled: bool | None = None,
        base_url: str | None = None,
    ) -> None:
        """연동 활성화 여부와 수신 서버 주소를 스레드 안전하게 갱신한다."""
        with self._cond:
            if base_url is not None:
                self._base_url = normalize_base_url(base_url)
            if enabled is not None:
                self._enabled = bool(enabled)
                if not self._enabled:
                    self._pending = None
            self._cond.notify_all()

    def notify_layer(
        self,
        layer: str,
        program: str = "",
        *,
        immediate: bool = False,
        force: bool = False,
    ) -> bool:
        """활성 레이어와 프로그램명을 비동기 송신 큐(최신 1건 유지)에 적재한다."""
        clean_layer = str(layer or "").strip()
        if not clean_layer:
            return False

        raw_program = str(program or "").strip()
        clean_program = "" if raw_program == "-" else raw_program

        with self._cond:
            if self._stop_requested or (not self._enabled and not force):
                return False
            self._ensure_worker_locked()
            self._pending = (clean_layer, clean_program)
            delay = 0.0 if immediate else self._debounce_sec
            self._pending_ready_at = time.monotonic() + delay
            self._cond.notify()
            return True

    def _worker_loop(self) -> None:
        while True:
            with self._cond:
                while not self._stop_requested and self._pending is None:
                    self._cond.wait()
                if self._stop_requested:
                    return

                remaining = self._pending_ready_at - time.monotonic()
                if remaining > 0.0:
                    self._cond.wait(timeout=remaining)
                    continue

                item = self._pending
                self._pending = None
                target_url = self._base_url
                timeout = self._timeout_sec

            if item is None:
                continue

            layer, program = item
            self._post_layer(target_url, layer, program, timeout)

    def _post_layer(
        self,
        base_url: str,
        layer: str,
        program: str,
        timeout: float,
    ) -> bool:
        endpoint = f"{base_url}{LAYER_ENDPOINT_PATH}"
        payload = json.dumps(
            {"layer": layer, "program": program},
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                resp.read()
            return True
        except Exception:
            # NEXUS Audio 미실행·연결 거부·타임아웃 등은 조용히 무시
            return False

    def stop(self, join_timeout: float = 1.0) -> None:
        """대기 중인 전송을 취소하고 데몬 워커 스레드를 안전하게 종료한다."""
        with self._cond:
            self._stop_requested = True
            self._pending = None
            thread = self._thread
            self._thread = None
            self._cond.notify_all()

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=join_timeout)
