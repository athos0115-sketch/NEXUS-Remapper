"""좌측 연결 장치 패널 — Darkroom Filament v1.1 (Quiet Pro) 스타일.

컴포넌트 내 인라인 `setStyleSheet` 및 raw HEX 하드코딩 0건을 유지하며,
QSS 역할 속성(`surfaceRole`, `btnRole`, `pillState`)과 `EmberCoreDot`으로 상태를 표현한다.
"""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.device_registry import DeviceInfo
from core.events import DeviceType
from ui.i18n import t, tr
from ui.theme import repolish
from ui.widgets import DarkroomSurfaceCard, EmberCoreDot, make_vector_icon


class DeviceItemWidget(QFrame):
    """개별 HID/입력 장치 카드 위젯 (Darkroom 스페큘러 헤어라인 + Ember 상태 도트)."""

    clicked = pyqtSignal(str)
    protection_toggled = pyqtSignal(str, bool)
    alias_changed = pyqtSignal(str, str)

    def __init__(
        self, device: DeviceInfo, selected: bool = False, lang: str = "ko"
    ) -> None:
        super().__init__()
        self.device = device
        self._selected = selected
        self._lang = lang
        self._is_flashing: bool = False
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._clear_flash)
        is_enabled = bool(not device.protected and device.is_registered)
        self.setProperty("surfaceRole", "device-card")
        self.setProperty("selected", selected)
        self.setProperty("registered", is_enabled)
        self.setProperty("flashing", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(10)

        icon_kind, icon_token = self._device_icon_meta(device.device_type)
        icon_slot = QFrame()
        icon_slot.setProperty("surfaceRole", "keycap-slot")
        icon_slot.setFixedSize(32, 32)
        ic_lay = QHBoxLayout(icon_slot)
        ic_lay.setContentsMargins(0, 0, 0, 0)
        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(make_vector_icon(icon_kind, icon_token, 16).pixmap(QSize(16, 16)))
        ic_lay.addWidget(icon_lbl)
        root.addWidget(icon_slot)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        if is_enabled and device.is_connected:
            dot = EmberCoreDot(live=True, tone="gold", size=12)
            dot.setToolTip(tr(lang, "hub_state_enabled"))
        elif is_enabled:
            dot = EmberCoreDot(live=False, tone="gold", size=12)
            dot.setToolTip(tr(lang, "hub_state_enabled"))
        elif device.is_primary_safeguard and device.protected:
            dot = EmberCoreDot(live=False, tone="orange", size=12)
            dot.setToolTip(tr(lang, "hub_state_safeguard"))
        else:
            dot = EmberCoreDot(live=False, tone="muted", size=12)
            dot.setToolTip(tr(lang, "hub_state_disabled"))
        top_row.addWidget(dot)

        self.name_lbl = QLabel(device.display_name)
        self.name_lbl.setProperty("role", "body")
        top_row.addWidget(self.name_lbl, 1)

        self.edit_alias_btn = QPushButton()
        self.edit_alias_btn.setProperty("btnRole", "quiet")
        self.edit_alias_btn.setIcon(make_vector_icon("edit", "--text-secondary", 12))
        self.edit_alias_btn.setIconSize(QSize(12, 12))
        self.edit_alias_btn.setToolTip(tr(lang, "hub_alias_tooltip"))
        self.edit_alias_btn.setFixedSize(22, 22)
        self.edit_alias_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_alias_btn.clicked.connect(self._on_edit_alias)
        top_row.addWidget(self.edit_alias_btn)

        type_badge = QLabel(self._type_badge_text(device.device_type))
        type_badge.setProperty("pillState", "neutral")
        top_row.addWidget(type_badge)
        info_col.addLayout(top_row)

        meta_parts = [device.vid_pid_label]
        if device.usage_page:
            meta_parts.append(f"UP:0x{device.usage_page:02X}")
        if device.key_count:
            meta_parts.append(f"{device.key_count}Keys")
        if device.is_registered:
            meta_parts.append("Active")
        elif not device.is_connected:
            meta_parts.append("Offline")

        meta_lbl = QLabel(" · ".join(meta_parts))
        meta_lbl.setProperty("role", "mono-muted")
        info_col.addWidget(meta_lbl)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)

        if is_enabled:
            reason_text = tr(lang, "hub_reason_enabled")
        elif device.is_primary_safeguard and device.protected:
            reason_text = tr(lang, "hub_reason_safeguard")
        else:
            reason_text = tr(lang, "hub_reason_disabled")
        reason_lbl = QLabel(reason_text)
        reason_lbl.setProperty("role", "muted")
        bottom_row.addWidget(reason_lbl, 1)

        self.lock_btn = QPushButton()
        self.lock_btn.setProperty("btnRole", "protect-badge")
        self.lock_btn.setFixedHeight(22)
        self.lock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if is_enabled:
            self.lock_btn.setText(tr(lang, "hub_state_enabled"))
            self.lock_btn.setProperty("state", "active")
        elif device.is_primary_safeguard and device.protected:
            self.lock_btn.setIcon(make_vector_icon("shield", "--filament-orange-text", 11))
            self.lock_btn.setIconSize(QSize(11, 11))
            self.lock_btn.setText(tr(lang, "hub_state_safeguard"))
            self.lock_btn.setProperty("state", "protected")
        else:
            self.lock_btn.setText(tr(lang, "hub_state_disabled"))
            self.lock_btn.setProperty("state", "standby")
        repolish(self.lock_btn)
        self.lock_btn.clicked.connect(self._on_toggle_lock)
        bottom_row.addWidget(self.lock_btn)

        info_col.addLayout(bottom_row)
        root.addLayout(info_col, 1)
        repolish(self)

    @staticmethod
    def _device_icon_meta(dev_type: DeviceType) -> tuple[str, str]:
        return {
            DeviceType.HID_DIAL: ("dial", "--filament-gold"),
            DeviceType.KEYPAD: ("keypad", "--filament-orange-text"),
            DeviceType.KEYBOARD: ("keyboard", "--text-secondary"),
            DeviceType.MOUSE: ("mouse", "--text-secondary"),
            DeviceType.HID_OTHER: ("hid", "--text-muted"),
        }.get(dev_type, ("hid", "--text-muted"))

    @staticmethod
    def _type_badge_text(dev_type: DeviceType) -> str:
        return {
            DeviceType.HID_DIAL: "Dial",
            DeviceType.KEYPAD: "Keypad",
            DeviceType.KEYBOARD: "Keyboard",
            DeviceType.MOUSE: "Mouse",
            DeviceType.HID_OTHER: "HID",
        }.get(dev_type, "HID")

    def _on_edit_alias(self) -> None:
        new_alias, ok = QInputDialog.getText(
            self,
            tr(self._lang, "hub_alias_title"),
            t(self._lang, "hub_alias_prompt", name=self.device.name),
            text=self.device.alias or self.device.display_name,
        )
        if ok:
            self.alias_changed.emit(self.device.device_id, new_alias.strip())

    def _on_toggle_lock(self) -> None:
        is_enabled = bool(not self.device.protected and self.device.is_registered)
        target_protected = is_enabled
        if not target_protected and self.device.is_primary_safeguard and self.device.protected:
            reply = QMessageBox.warning(
                self,
                tr(self._lang, "hub_safeguard_warn_title"),
                t(self._lang, "hub_safeguard_warn_body", name=self.device.display_name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.protection_toggled.emit(self.device.device_id, target_protected)

    @property
    def is_flashing(self) -> bool:
        """입력 신호 수신 시 오렌지색 테두리 점등 여부를 반환한다."""
        return self._is_flashing

    def flash_activity(self, duration_ms: int = 260) -> None:
        """입력 신호 발생 시 좌측 장치 카드 테두리를 은은한 오렌지색으로 점등한다."""
        self._is_flashing = True
        self.setProperty("flashing", True)
        repolish(self)
        self._flash_timer.start(duration_ms)

    def _clear_flash(self) -> None:
        self._is_flashing = False
        self.setProperty("flashing", False)
        repolish(self)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self.clicked.emit(self.device.device_id)
        super().mousePressEvent(event)


class DevicePanel(DarkroomSurfaceCard):
    """좌측 장치 제어 패널 (연결 장치 스캔, 별칭 편집, Protected 토글, Listen 등록)."""

    listen_toggled = pyqtSignal(bool)
    refresh_requested = pyqtSignal()
    device_selected = pyqtSignal(str)
    protection_toggled = pyqtSignal(str, bool)
    alias_changed = pyqtSignal(str, str)

    def __init__(self) -> None:
        super().__init__(warm_rim=False, radius_token="--radius-card", bg_token="--bg-surface")
        self.setMinimumWidth(296)

        self._selected_device_id: str = ""
        self._listening: bool = False
        self._lang: str = "ko"
        self._last_devices: list[DeviceInfo] = []
        self._cards_by_id: dict[str, DeviceItemWidget] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.title_lbl = QLabel("Hardware Hub")
        self.title_lbl.setProperty("role", "card-title")
        header.addWidget(self.title_lbl, 1)

        self.all_btn = QPushButton(tr(self._lang, "hub_all"))
        self.all_btn.setProperty("btnRole", "quiet")
        self.all_btn.setFixedHeight(26)
        self.all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all_btn.clicked.connect(lambda: self._select_device(""))
        header.addWidget(self.all_btn)

        self.refresh_btn = QPushButton(tr(self._lang, "hub_scan"))
        self.refresh_btn.setProperty("btnRole", "ghost")
        self.refresh_btn.setFixedHeight(26)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        self.listen_btn = QPushButton()
        self.listen_btn.setProperty("btnRole", "listen")
        self.listen_btn.setCheckable(True)
        self.listen_btn.setFixedHeight(32)
        self.listen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.listen_btn.toggled.connect(self._on_listen_btn_toggled)
        self._update_listen_button_style(False)
        layout.addWidget(self.listen_btn)

        self.count_lbl = QLabel("Scanning")
        self.count_lbl.setProperty("role", "mono-muted")
        layout.addWidget(self.count_lbl)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.list_container = QWidget()
        self.list_container.setProperty("role", "transparent-bg")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch(1)

        self.scroll.setWidget(self.list_container)
        layout.addWidget(self.scroll, 1)

    def apply_language(self, lang: str) -> None:
        """언어 전환 시 장치 패널 라벨을 즉시 갱신한다."""
        self._lang = lang
        self.title_lbl.setText(tr(lang, "hub_title"))
        self.all_btn.setText(tr(lang, "hub_all"))
        self.refresh_btn.setText(tr(lang, "hub_scan"))
        self._update_listen_button_style(self._listening)
        if self._last_devices:
            self.refresh_devices(self._last_devices)

    def _update_listen_button_style(self, active: bool) -> None:
        self.listen_btn.setProperty("active", active)
        self.listen_btn.setIcon(
            make_vector_icon(
                "record",
                "--filament-gold" if active else "--text-secondary",
                13,
            )
        )
        self.listen_btn.setIconSize(QSize(13, 13))
        self.listen_btn.setText(
            tr(self._lang, "hub_listen_on" if active else "hub_listen_off")
        )
        repolish(self.listen_btn)

    def _on_listen_btn_toggled(self, checked: bool) -> None:
        self._listening = checked
        self._update_listen_button_style(checked)
        self.listen_toggled.emit(checked)

    def set_listen_active(self, active: bool) -> None:
        """외부 상태 변경에 맞춰 Listen 버튼 상태를 동기화한다."""
        if self.listen_btn.isChecked() != active:
            self.listen_btn.blockSignals(True)
            self.listen_btn.setChecked(active)
            self.listen_btn.blockSignals(False)
        self._listening = active
        self._update_listen_button_style(active)

    def _select_device(self, device_id: str) -> None:
        self._selected_device_id = device_id
        self.device_selected.emit(device_id)

    def set_selected_device(self, device_id: str) -> None:
        """시그널 재발행 없이 현재 선택 장치 상태만 동기화한다."""
        self._selected_device_id = device_id

    def flash_device(self, device_id: str, duration_ms: int = 260) -> bool:
        """지정 `device_id` 카드의 테두리를 짧은 오렌지색 불빛으로 점등한다."""
        card = self._cards_by_id.get(device_id)
        if card is None:
            return False
        card.flash_activity(duration_ms=duration_ms)
        return True

    def refresh_devices(self, devices: list[DeviceInfo]) -> None:
        """장치 목록을 정렬(사용 중 -> 미사용 -> 메인 보호)하여 UI에 반영한다."""
        self._last_devices = list(devices)
        self._cards_by_id.clear()
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        sorted_devs = sorted(
            devices,
            key=lambda d: (
                0
                if (d.is_registered and not d.protected)
                else (2 if (d.is_primary_safeguard and d.protected) else 1),
                0 if d.device_type == DeviceType.HID_DIAL else 1,
                d.display_name.lower(),
            ),
        )

        active_count = sum(1 for d in sorted_devs if not d.protected and d.is_registered)
        idle_count = len(sorted_devs) - active_count
        self.count_lbl.setText(
            tr(self._lang, "hub_summary").format(
                total=len(sorted_devs), active=active_count, idle=idle_count
            )
        )

        for dev in sorted_devs:
            card = DeviceItemWidget(
                dev,
                selected=(dev.device_id == self._selected_device_id),
                lang=self._lang,
            )
            card.clicked.connect(self._select_device)
            card.protection_toggled.connect(self.protection_toggled.emit)
            card.alias_changed.connect(self.alias_changed.emit)
            self._cards_by_id[dev.device_id] = card
            self.list_layout.insertWidget(self.list_layout.count() - 1, card)
