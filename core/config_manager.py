"""사용자 데이터 디렉터리 기반 `config.json` 경로 관리 및 최초 1회 자동 마이그레이션 모듈.

`Program Files` 설치 환경(쓰기 권한 제한)에서도 `PermissionError`가 발생하지 않도록
설정 파일 기본 저장 경로를 `%APPDATA%\\NEXUS_Remapper\\config.json`으로 분리한다.
기존 실행 파일/작업 폴더에 `config.json`이 남아 있으면 대상 경로가 비어 있을 때만
최초 1회 복사(원본 읽기 전용 보존)하여 자동 마이그레이션한다.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

APP_DATA_DIR_NAME = "NEXUS_Remapper"


def get_app_base_dir() -> Path:
    """실행 환경(`sys.frozen` 여부)에 따라 애플리케이션 기준 디렉터리를 반환한다."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir(app_name: str = APP_DATA_DIR_NAME) -> Path:
    """OS 사용자 데이터 디렉터리(`%APPDATA%\\NEXUS_Remapper`) 경로를 반환한다."""
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        base = Path(appdata)
    elif os.name == "nt":
        base = Path.home() / "AppData" / "Roaming"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / app_name


def get_legacy_config_path(
    filename: str = "config.json",
    legacy_dir: Path | None = None,
) -> Path:
    """기존 포터블/개발 폴더 기준의 `config.json` 경로를 반환한다."""
    base_dir = legacy_dir if legacy_dir is not None else get_app_base_dir()
    return base_dir / filename


def migrate_legacy_config(
    filename: str = "config.json",
    legacy_dir: Path | None = None,
    user_data_dir: Path | None = None,
) -> Path:
    """기존 폴더의 `config.json`을 사용자 데이터 폴더로 최초 1회 안전하게 복사한다.

    - 대상 경로(`%APPDATA%\\NEXUS_Remapper\\config.json`)가 이미 존재하면 덮어쓰지 않는다.
    - `Program Files` 등 읽기 전용 폴더에서도 실패하지 않도록 이동 대신 복사를 수행한다.
    """
    data_dir = user_data_dir if user_data_dir is not None else get_user_data_dir()
    target_path = data_dir / filename
    if target_path.is_file():
        return target_path

    legacy_path = get_legacy_config_path(filename=filename, legacy_dir=legacy_dir)
    if not legacy_path.is_file():
        return target_path

    try:
        if legacy_path.resolve() == target_path.resolve():
            return target_path
    except OSError:
        pass

    # 손상된 JSON을 덮어쓰지 않도록 UTF-8 JSON 파싱 검증 후 복사
    try:
        raw_text = legacy_path.read_text(encoding="utf-8")
        json.loads(raw_text)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_path, target_path)
    except (OSError, ValueError):
        return target_path

    return target_path


def get_config_path(
    filename: str = "config.json",
    migrate: bool = True,
) -> Path:
    """`config.json`의 사용자 데이터 절대 경로를 반환하며 필요 시 최초 1회 마이그레이션한다."""
    if migrate:
        return migrate_legacy_config(filename=filename)
    return get_user_data_dir() / filename
