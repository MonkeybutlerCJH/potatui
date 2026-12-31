# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 MonkeybutlerCJH (https://github.com/MonkeybutlerCJH)

"""UI helper function tests and Textual screen smoke tests."""

from __future__ import annotations

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from potatui.config import Config
from potatui.screens.logger import _shift_status
from potatui.screens.logger_modals import _rst_default


# ---------------------------------------------------------------------------
# _rst_default — pure function, no Textual needed
# ---------------------------------------------------------------------------

class TestRstDefault:
    def test_ssb_returns_59(self):
        assert _rst_default("SSB") == "59"

    def test_cw_returns_599(self):
        assert _rst_default("CW") == "599"

    def test_ft8_returns_minus10(self):
        assert _rst_default("FT8") == "-10"

    def test_ft4_returns_minus10(self):
        assert _rst_default("FT4") == "-10"

    def test_am_returns_59(self):
        assert _rst_default("AM") == "59"

    def test_fm_returns_59(self):
        assert _rst_default("FM") == "59"

    def test_lowercase_mode_handled(self):
        assert _rst_default("ssb") == "59"
        assert _rst_default("cw") == "599"

    def test_unknown_mode_defaults_to_59(self):
        assert _rst_default("OLIVIA") == "59"
        assert _rst_default("") == "59"


# ---------------------------------------------------------------------------
# _shift_status — pure function, no Textual needed
# ---------------------------------------------------------------------------

def _utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 4, 5, hour, minute, 0)


class TestShiftStatus:
    """POTA shift windows for a park at longitude 0:
        Early Shift: round(2 - 0/15) = 2 UTC, duration 6h  → 02:00–08:00
        Late Shift:  round(18 - 0/15) = 18 UTC, duration 8h → 18:00–02:00
    """

    def test_noon_utc_is_inactive(self):
        assert _shift_status(0.0, _utc(12, 0)) is None

    def test_early_shift_active_at_03(self):
        assert _shift_status(0.0, _utc(3, 0)) == "early"

    def test_early_shift_active_at_start(self):
        assert _shift_status(0.0, _utc(2, 0)) == "early"

    def test_early_shift_inactive_at_exact_end(self):
        # window is [02:00, 08:00) — 08:00 is NOT in the window
        assert _shift_status(0.0, _utc(8, 0)) is None

    def test_late_shift_active_at_20(self):
        assert _shift_status(0.0, _utc(20, 0)) == "late"

    def test_late_shift_active_at_start(self):
        assert _shift_status(0.0, _utc(18, 0)) == "late"

    def test_late_shift_wraps_midnight(self):
        # Late shift at lon=0 is 18:00–02:00 UTC, so 01:00 is in the window
        assert _shift_status(0.0, _utc(1, 0)) == "late"

    def test_late_shift_inactive_at_02(self):
        # 02:00 is the start of early shift, not late shift
        # Late shift ends at 02:00; early shift starts at 02:00
        result_at_02 = _shift_status(0.0, _utc(2, 0))
        # It should be 'early' not 'late' at 02:00
        assert result_at_02 == "early"

    def test_west_longitude_shifts_windows(self):
        # At lon=-75 (US Eastern):
        #   Early shift: round(2+5) = 7 UTC, 6h → 07:00–13:00 UTC
        #   Late shift:  round(18+5) = 23 UTC, 8h → 23:00–07:00 UTC (wraps midnight)
        #   Outside both: 13:00–23:00 UTC
        assert _shift_status(-75.0, _utc(9, 0)) == "early"
        assert _shift_status(-75.0, _utc(1, 0)) == "late"
        assert _shift_status(-75.0, _utc(16, 0)) is None

    def test_east_longitude_shifts_windows(self):
        # At lon=+60: round(2 - 60/15) = round(2 - 4) = round(-2) = -2 % 24 = 22 UTC early start
        # Early shift: 22:00–04:00 UTC (wraps midnight)
        assert _shift_status(60.0, _utc(23, 0)) == "early"
        assert _shift_status(60.0, _utc(12, 0)) is None


# ---------------------------------------------------------------------------
# SetupScreen — Textual smoke test
# ---------------------------------------------------------------------------

def _run_async(coro):
    return asyncio.run(coro)


class TestSetupScreenRender:
    def test_screen_mounts_and_shows_form_fields(self):
        """SetupScreen should mount without errors and expose the core form inputs."""
        from textual.app import App, ComposeResult
        from textual.widgets import Input, Static
        from potatui.screens.setup import SetupScreen

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                config = Config()
                self.push_screen(SetupScreen(config))

        async def run():
            # Patch park lookups so no network is attempted
            with patch("potatui.screens.setup.lookup_park", new=AsyncMock(return_value=None)):
                async with _TestApp().run_test(size=(120, 40)) as pilot:
                    await pilot.pause(0.1)
                    screen = pilot.app.screen
                    # Core form inputs must exist
                    assert screen.query_one("#callsign", Input) is not None
                    assert screen.query_one("#park_refs", Input) is not None
                    assert screen.query_one("#grid_sq", Input) is not None
                    assert screen.query_one("#power_w", Input) is not None

        _run_async(run())

    def test_state_row_hidden_by_default(self):
        """The 'Your State' dropdown row must be hidden until a multi-state park is entered."""
        from textual.app import App, ComposeResult
        from textual.widgets import Static
        from potatui.screens.setup import SetupScreen

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(SetupScreen(Config()))

        async def run():
            with patch("potatui.screens.setup.lookup_park", new=AsyncMock(return_value=None)):
                async with _TestApp().run_test(size=(120, 40)) as pilot:
                    await pilot.pause(0.1)
                    screen = pilot.app.screen
                    state_row = screen.query_one("#state-row")
                    # Should not have the 'visible' class (CSS hides it by default)
                    assert "visible" not in state_row.classes

        _run_async(run())

    def test_park_suggestions_hidden_by_default(self):
        """Park suggestions OptionList should be hidden until the user types."""
        from textual.app import App, ComposeResult
        from textual.widgets import Static
        from potatui.screens.setup import SetupScreen

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(SetupScreen(Config()))

        async def run():
            with patch("potatui.screens.setup.lookup_park", new=AsyncMock(return_value=None)):
                async with _TestApp().run_test(size=(120, 40)) as pilot:
                    await pilot.pause(0.1)
                    screen = pilot.app.screen
                    suggestions = screen.query_one("#park-suggestions")
                    assert "visible" not in suggestions.classes

        _run_async(run())

    def test_callsign_prepopulated_from_config(self):
        """Callsign input should be pre-filled with the config callsign."""
        from textual.app import App, ComposeResult
        from textual.widgets import Input, Static
        from potatui.screens.setup import SetupScreen

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                config = Config()
                config.callsign = "W1AW"
                self.push_screen(SetupScreen(config))

        async def run():
            with patch("potatui.screens.setup.lookup_park", new=AsyncMock(return_value=None)):
                async with _TestApp().run_test(size=(120, 40)) as pilot:
                    await pilot.pause(0.1)
                    screen = pilot.app.screen
                    callsign_input = screen.query_one("#callsign", Input)
                    assert callsign_input.value == "W1AW"

        _run_async(run())


# ---------------------------------------------------------------------------
# LoggerScreen — Textual smoke test
# ---------------------------------------------------------------------------

class TestLoggerScreenRender:
    def _make_session(self):
        from datetime import datetime
        from potatui.session import Session
        return Session(
            operator="W1AW",
            station_callsign="W1AW",
            park_refs=["US-1234"],
            active_park_ref="US-1234",
            grid="FN31",
            rig="IC-7300",
            antenna="EFHW",
            power_w=100,
            start_time=datetime.utcnow(),
        )

    def _make_test_app(self, mode="SSB", freq_khz=14200.0):
        from textual.app import App, ComposeResult
        from textual.widgets import Static
        from potatui.screens.logger import LoggerScreen

        session = self._make_session()
        config = Config()
        config.offline_mode = True  # all network workers return immediately

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(
                    LoggerScreen(session, config, {"US-1234": "Test Park"},
                                 mode=mode, freq_khz=freq_khz)
                )

        return _TestApp()

    def test_logger_screen_mounts(self):
        """LoggerScreen should mount with expected entry form widgets."""
        from textual.widgets import Input

        async def run():
            async with self._make_test_app().run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                screen = pilot.app.screen
                assert screen.query_one("#f-callsign", Input) is not None
                assert screen.query_one("#f-rst-sent", Input) is not None
                assert screen.query_one("#f-rst-rcvd", Input) is not None
                assert screen.query_one("#f-freq", Input) is not None

        _run_async(run())

    def test_rst_default_ssb_in_logger(self):
        """RST fields should be pre-filled with '59' for SSB mode."""
        from textual.widgets import Input

        async def run():
            async with self._make_test_app(mode="SSB").run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                screen = pilot.app.screen
                assert screen.query_one("#f-rst-sent", Input).value == "59"
                assert screen.query_one("#f-rst-rcvd", Input).value == "59"

        _run_async(run())

    def test_rst_default_cw_in_logger(self):
        """RST fields should be pre-filled with '599' for CW mode."""
        from textual.widgets import Input

        async def run():
            async with self._make_test_app(mode="CW").run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                screen = pilot.app.screen
                assert screen.query_one("#f-rst-sent", Input).value == "599"

        _run_async(run())

    def test_freq_field_prepopulated(self):
        """Frequency field should be pre-filled with the passed freq_khz."""
        from textual.widgets import Input

        async def run():
            async with self._make_test_app(freq_khz=7074.0).run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                screen = pilot.app.screen
                assert screen.query_one("#f-freq", Input).value == "7074.0"

        _run_async(run())


# ---------------------------------------------------------------------------
# SpotsScreen — cached spots fall back
# ---------------------------------------------------------------------------

class TestSpotsScreenCache:
    def _make_spot(self):
        from potatui.pota_api import Spot
        return Spot(
            activator="W1AW",
            reference="US-1234",
            park_name="Test Park",
            frequency=14225.0,
            band="20m",
            mode="SSB",
            spotter="K1ABC",
            spot_time="2026-04-05T12:00:00",
            comments="",
        )

    def test_offline_shows_cached_spots_flagged_stale(self):
        from datetime import UTC, datetime

        from textual.app import App, ComposeResult
        from textual.widgets import DataTable, Static

        import potatui.pota_api as pota_api
        from potatui.flrig import FlrigClient
        from potatui.pota_api import SpotsCache
        from potatui.screens.spots import SpotsScreen

        # Seed the process-level cache as if a prior fetch had succeeded.
        pota_api._spots_cache = SpotsCache(spots=[self._make_spot()], cached_at=datetime.now(UTC))

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(SpotsScreen(config=Config(), flrig=FlrigClient(), offline=True))

        async def run():
            try:
                async with _TestApp().run_test(size=(160, 50)) as pilot:
                    await pilot.pause(0.3)
                    screen = pilot.app.screen
                    table = screen.query_one("#spots-table", DataTable)
                    assert table.row_count == 1
                    error = screen.query_one("#error-msg", Static)
                    assert "stale" in error.classes
                    assert "cached" in str(error.content).lower()
            finally:
                pota_api._spots_cache = None

        _run_async(run())

    def test_offline_without_cache_shows_reason(self):
        from textual.app import App, ComposeResult
        from textual.widgets import Static

        import potatui.pota_api as pota_api
        from potatui.flrig import FlrigClient
        from potatui.screens.spots import SpotsScreen

        pota_api._spots_cache = None

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(SpotsScreen(config=Config(), flrig=FlrigClient(), offline=True))

        async def run():
            async with _TestApp().run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.3)
                screen = pilot.app.screen
                error = screen.query_one("#error-msg", Static)
                assert "no cached spots" in str(error.content).lower()
                assert "stale" not in error.classes

        _run_async(run())


# ---------------------------------------------------------------------------
# SettingsScreen — non-editable fields must survive a save
# ---------------------------------------------------------------------------

class TestSettingsScreenPreservesTheme:
    def test_collect_keeps_current_theme(self):
        """Saving Settings must not reset the command-palette theme.

        Regression test for the theme being silently reset to the Config
        dataclass default ("nord") whenever the settings screen was saved.
        """
        from textual.app import App, ComposeResult
        from textual.widgets import Static

        from potatui.screens.settings import SettingsScreen

        config = Config(callsign="W1AW")
        config.theme = "gruvbox"

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(SettingsScreen(config))

        async def run():
            async with _TestApp().run_test(size=(120, 50)) as pilot:
                await pilot.pause(0.2)
                screen = pilot.app.screen
                result = screen._collect()
                assert not isinstance(result, str), result
                assert result.theme == "gruvbox"

        _run_async(run())


# ---------------------------------------------------------------------------
# ScratchpadModal
# ---------------------------------------------------------------------------

class TestScratchpadModal:
    def _run_modal(self, modal, action):
        from textual.app import App, ComposeResult
        from textual.widgets import Static

        class _TestApp(App):
            CSS = ""

            def __init__(self):
                super().__init__()
                self.result = "UNSET"

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(modal, callback=self._got)

            def _got(self, value):
                self.result = value

        async def run():
            async with _TestApp().run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.2)
                await action(pilot)
                await pilot.pause(0.1)
                return pilot.app.result

        return _run_async(run())

    def test_prefills_textarea_and_title(self):
        from textual.widgets import Static, TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        modal = ScratchpadModal("existing note", "W1AW · US-1234")

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            assert area.text == "existing note"
            title = pilot.app.screen.query_one("#scratch-title", Static)
            assert "W1AW" in str(title.render())
            assert "US-1234" in str(title.render())
            pilot.app.screen.dismiss(None)

        assert self._run_modal(modal, action) is None

    def test_escape_dismisses_with_edited_text(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            pilot.app.screen.query_one("#scratch-area", TextArea).text = "new note\nline 2"
            await pilot.press("escape")

        assert self._run_modal(ScratchpadModal(""), action) == "new note\nline 2"

    def test_ctrl_s_dismisses_with_edited_text(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            pilot.app.screen.query_one("#scratch-area", TextArea).text = ""
            await pilot.press("ctrl+s")

        assert self._run_modal(ScratchpadModal("old note"), action) == ""


# ---------------------------------------------------------------------------
# ScratchpadLogger — F9 wiring
# ---------------------------------------------------------------------------

class TestScratchpadLogger:
    def _make_app(self, tmp_path, scratchpad=""):
        from datetime import datetime
        from textual.app import App, ComposeResult
        from textual.widgets import Static
        from potatui.screens.logger import LoggerScreen
        from potatui.session import Session

        session = Session(
            operator="W1AW", station_callsign="W1AW", park_refs=["US-1234"],
            active_park_ref="US-1234", grid="FN31", rig="IC-7300",
            antenna="EFHW", power_w=100, start_time=datetime.utcnow(),
            scratchpad=scratchpad,
        )
        config = Config()
        config.offline_mode = True
        config.log_dir = str(tmp_path)

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.logger = LoggerScreen(session, config, {"US-1234": "Test Park"})
                self.push_screen(self.logger)

        return _TestApp(), session

    def test_f9_opens_modal_and_saves_scratchpad(self, tmp_path):
        import json
        from pathlib import Path
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def run():
            app, session = self._make_app(tmp_path)
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                await pilot.press("f9")
                await pilot.pause(0.1)
                assert isinstance(pilot.app.screen, ScratchpadModal)
                pilot.app.screen.query_one("#scratch-area", TextArea).text = "K1ABC 14225"
                await pilot.press("escape")
                await pilot.pause(0.1)
                assert session.scratchpad == "K1ABC 14225"
                data = json.loads(Path(app.logger._json_path).read_text())
                assert data["scratchpad"] == "K1ABC 14225"

        _run_async(run())

    def test_resumed_session_prefills_scratchpad(self, tmp_path):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def run():
            app, _session = self._make_app(tmp_path, scratchpad="saved note")
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                await pilot.press("f9")
                await pilot.pause(0.1)
                assert isinstance(pilot.app.screen, ScratchpadModal)
                area = pilot.app.screen.query_one("#scratch-area", TextArea)
                assert area.text == "saved note"

        _run_async(run())

    def test_f9_in_reserved_keys(self):
        from potatui.commands import RESERVED_KEYS
        assert "f9" in RESERVED_KEYS


class TestScratchpadInsertShortcuts:
    def _run(self, modal, action):
        from textual.app import App, ComposeResult
        from textual.widgets import Static

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(modal)

        async def run():
            async with _TestApp().run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.2)
                await action(pilot)
                await pilot.pause(0.1)

        return _run_async(run())

    def test_f2_inserts_call_at_cursor(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            area.text = "heard  now"
            area.cursor_location = (0, 6)
            await pilot.press("f2")
            assert area.text == "heard W1AW now"

        self._run(ScratchpadModal("", get_callsign=lambda: "W1AW"), action)

    def test_f3_inserts_freq_at_cursor(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            area.text = "on  listening"
            area.cursor_location = (0, 3)
            await pilot.press("f3")
            assert area.text == "on 14225.0 listening"

        self._run(ScratchpadModal("", get_freq=lambda: "14225.0"), action)

    def test_f2_with_empty_call_is_noop(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            area.text = "existing"
            await pilot.press("f2")
            assert area.text == "existing"

        self._run(ScratchpadModal("", get_callsign=lambda: "   "), action)

    def test_logger_passes_live_call_and_freq(self, tmp_path):
        from textual.widgets import Input, TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        session_holder = {}

        async def run():
            from datetime import datetime
            from textual.app import App, ComposeResult
            from textual.widgets import Static
            from potatui.screens.logger import LoggerScreen
            from potatui.session import Session

            session = Session(
                operator="W1AW", station_callsign="W1AW", park_refs=["US-1234"],
                active_park_ref="US-1234", grid="FN31", rig="IC-7300",
                antenna="EFHW", power_w=100, start_time=datetime.utcnow(),
            )
            config = Config()
            config.offline_mode = True
            config.log_dir = str(tmp_path)
            session_holder["session"] = session

            class _TestApp(App):
                CSS = ""

                def compose(self) -> ComposeResult:
                    yield Static("")

                def on_mount(self) -> None:
                    self.logger = LoggerScreen(session, config, {"US-1234": "Test Park"})
                    self.push_screen(self.logger)

            app = _TestApp()
            async with app.run_test(size=(160, 50)) as pilot:
                await pilot.pause(0.2)
                logger = app.logger
                logger.query_one("#f-callsign", Input).value = "K1ABC"
                logger.query_one("#f-freq", Input).value = "7074.0"
                await pilot.pause(0.1)
                await pilot.press("f9")
                await pilot.pause(0.1)
                assert isinstance(pilot.app.screen, ScratchpadModal)
                await pilot.press("f2")
                await pilot.press("f3")
                area = pilot.app.screen.query_one("#scratch-area", TextArea)
                assert area.text == "K1ABC7074.0"

        _run_async(run())


class TestScratchpadTimeShortcut:
    def _run(self, modal, action):
        from textual.app import App, ComposeResult
        from textual.widgets import Static

        class _TestApp(App):
            CSS = ""

            def compose(self) -> ComposeResult:
                yield Static("")

            def on_mount(self) -> None:
                self.push_screen(modal)

        async def run():
            async with _TestApp().run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.2)
                await action(pilot)
                await pilot.pause(0.1)

        return _run_async(run())

    def test_f4_inserts_timestamp_at_cursor(self):
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            area.text = "heard at  now"
            area.cursor_location = (0, 9)
            await pilot.press("f4")
            assert area.text == "heard at 2026-12-31 14:25Z now"

        self._run(
            ScratchpadModal("", get_timestamp=lambda: "2026-12-31 14:25Z"),
            action,
        )

    def test_default_timestamp_is_utc_formatted(self):
        import re
        from textual.widgets import TextArea
        from potatui.screens.logger_modals import ScratchpadModal

        async def action(pilot):
            area = pilot.app.screen.query_one("#scratch-area", TextArea)
            await pilot.press("f4")
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z", area.text)

        self._run(ScratchpadModal(""), action)
