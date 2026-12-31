# Scratchpad Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a per-activation scratchpad to potatui: F9 opens a modal text editor whose contents persist in the session JSON and are restored on resume.

**Architecture:** A `scratchpad` string field on `Session`, a `ScratchpadModal` (Textual `TextArea`) in `logger_modals.py`, and an F9 binding on `LoggerScreen` whose callback writes the dismissed text onto the session and saves the JSON.

**Tech Stack:** Python 3.14, Textual 8 (`ModalScreen`, `TextArea`, `Binding`), pytest + Textual `run_test` pilot.

**Spec:** `docs/superpowers/specs/2026-12-31-scratchpad-design.md`

## Global Constraints

- Run commands with the project venv: `.venv/bin/python -m pytest ...`
- Every `.py` file starts with the GPL-3.0-or-later / MonkeybutlerCJH license header.
- Cross-platform code; `pathlib.Path` only, no Unix-specific paths.
- Textual 8: use `self.app.push_screen(...)` from inside a `Screen`; `self.dismiss(...)` inside a `ModalScreen`.
- Before every implementation commit: update `_LAST_UPDATED` in `potatui/screens/logger_modals.py` to `2026-12-31`.
- Add `"f9"` to `RESERVED_KEYS` in `potatui/commands.py`.
- Do not export scratchpad to ADIF, do not show it in the session summary, do not add a global pad.

## Review Focus

- Old session JSON files with no `scratchpad` key must still load and default to `""` (no `TypeError` / `KeyError`).
- Clearing the text and closing (`Escape` or `Ctrl+S`) must save `""`, not keep the previous note.
- Multi-line text (including blank lines, trailing newline) must survive modal edit → session JSON → resume round-trip intact.
- `Escape` or `Ctrl+S` while the `TextArea` has focus must dismiss the modal with the text; they must not be swallowed by the widget.
- Typing `f9` in a Commander shortcut capture (or assigning F9 via Commander) must be rejected because F9 is now reserved.

---

### Task 1: Session scratchpad field

**Files:**
- Modify: `potatui/session.py`
- Test: `tests/test_session.py`

**Interfaces:**
- Consumes: existing `Session` dataclass, `Session.to_dict()`, `Session.from_dict()`.
- Produces: `Session.scratchpad: str = ""`; key `"scratchpad"` in `to_dict()`; `from_dict()` defaults missing key to `""`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_session.py`:

```python
class TestSessionScratchpad:
    def test_defaults_to_empty_string(self):
        assert make_session().scratchpad == ""

    def test_to_dict_includes_scratchpad(self):
        s = make_session()
        s.scratchpad = "K1ABC 14225 listening"
        assert s.to_dict()["scratchpad"] == "K1ABC 14225 listening"

    def test_round_trip_preserves_scratchpad(self):
        s = make_session()
        s.scratchpad = "line one\n\nline three\n"
        restored = Session.from_dict(s.to_dict())
        assert restored.scratchpad == "line one\n\nline three\n"

    def test_missing_scratchpad_key_defaults_to_empty(self):
        d = make_session().to_dict()
        del d["scratchpad"]
        assert Session.from_dict(d).scratchpad == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_session.py -k Scratchpad -v`
Expected: FAIL with `AttributeError` / `KeyError` on `scratchpad`.

- [ ] **Step 3: Implement the field in `potatui/session.py`**

In `Session` add `scratchpad: str = ""` after `my_state`. Add `"scratchpad": self.scratchpad,` to `to_dict()`. Add `d.setdefault("scratchpad", "")` in `from_dict()` alongside the existing `setdefault` lines.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_session.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add potatui/session.py tests/test_session.py
git commit -m "feat(session): add scratchpad field to Session"
```

---

### Task 2: ScratchpadModal

**Files:**
- Modify: `potatui/screens/logger_modals.py`
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `ModalScreen`, `TextArea` from `textual.widgets`.
- Produces: `ScratchpadModal(initial_text: str, context: str = "")` — `ModalScreen[str | None]`. Widgets: `TextArea(id="scratch-area")`, `Static(id="scratch-title")`, `Static(id="scratch-hint")`, container `Container(id="scratch-box")`. Dismisses with `TextArea.text` on Escape or Ctrl+S.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_ui.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_ui.py -k ScratchpadModal -v`
Expected: FAIL with `ImportError` for `ScratchpadModal`.

- [ ] **Step 3: Implement `ScratchpadModal` in `potatui/screens/logger_modals.py`**

Add near the other modal classes (before the Logger screen section), importing `TextArea` from `textual.widgets` and `Binding` from `textual.binding` if not already imported:

```python
class ScratchpadModal(ModalScreen[str | None]):
    BINDINGS = [
        Binding("escape", "save_close", "Save & close"),
        Binding("ctrl+s", "save_close", "Save & close"),
    ]
    ...
```

`compose()` yields a `Container(id="scratch-box")` containing a title `Static(f"Scratchpad — {context}" if context else "Scratchpad", id="scratch-title")`, `TextArea(initial_text, id="scratch-area")`, and a hint `Static("Esc or Ctrl+S — save & close", id="scratch-hint")`. Focus the `TextArea` in `on_mount()`. `action_save_close()` calls `self.dismiss(self.query_one("#scratch-area", TextArea).text)`. Give it a reasonable CSS block (centered, wide `#scratch-box`, `#scratch-area` height ~ `1fr`), following the other modals' style. Bump `_LAST_UPDATED` to `"2026-12-31"`.

Note: the `BINDINGS` on the modal win over the TextArea's own key handling for `escape`/`ctrl+s`; verify the tests pass — if `ctrl+s` is captured by the app rather than the modal, move to an `on_key` handler on the modal that checks `event.key in ("escape", "ctrl+s")` and calls `save_close`, stopping the event.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_ui.py -k ScratchpadModal -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add potatui/screens/logger_modals.py tests/test_ui.py
git commit -m "feat(logger): add ScratchpadModal"
```

---

### Task 3: Logger F9 wiring + reserved key

**Files:**
- Modify: `potatui/screens/logger.py`
- Modify: `potatui/commands.py`
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `ScratchpadModal` and `Session.scratchpad` from Tasks 1–2; existing `LoggerScreen._save_session()` and `self._json_path`.
- Produces: `Binding("f9", "scratchpad", "Scratchpad")` in `LoggerScreen.BINDINGS`; `LoggerScreen.action_scratchpad()`; `"f9"` in `RESERVED_KEYS`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_ui.py` (follows the `_TestApp` + `_run_async` pattern already used in `TestLoggerScreenRender`):

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_ui.py -k ScratchpadLogger -v`
Expected: FAIL — no modal pushed / `f9` not in bindings / `f9` not reserved.

- [ ] **Step 3: Implement**

In `potatui/screens/logger.py`:
- Add `Binding("f9", "scratchpad", "Scratchpad"),` to `LoggerScreen.BINDINGS` (after `f8`).
- Add `action_scratchpad()`:

```python
def action_scratchpad(self) -> None:
    from potatui.screens.logger_modals import ScratchpadModal

    def _on_closed(text: str | None) -> None:
        if text is None:
            return
        self.session.scratchpad = text
        self._save_session()

    context = f"{self.session.station_callsign} · {self.session.active_park_ref}"
    self.app.push_screen(ScratchpadModal(self.session.scratchpad, context), callback=_on_closed)
```

In `potatui/commands.py`: add `"f9"` to `RESERVED_KEYS`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_ui.py -k Scratchpad -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add potatui/screens/logger.py potatui/commands.py tests/test_ui.py
git commit -m "feat(logger): bind F9 to per-activation scratchpad"
```

---

### Task 4: Docs and full verification

**Files:**
- Modify: `CLAUDE.md`

**Interfaces:**
- Consumes: final behavior from Tasks 1–3.
- Produces: updated `CLAUDE.md` sections.

- [ ] **Step 1: Update `CLAUDE.md`**

Add F9 / Scratchpad to the Logger Screen Key Bindings table; document the `Session.scratchpad` field under QSO/Session notes; mention `ScratchpadModal` in the `logger_modals.py` architecture list and `f9` in the RESERVED_KEYS description.

- [ ] **Step 2: Run the full test suite**

Run: `.venv/bin/python -m pytest -v`
Expected: all PASS (including ruff and mypy gates in `tests/test_lint.py`).

- [ ] **Step 3: Re-bump `_LAST_UPDATED` if the date has changed, then commit**

```bash
git add CLAUDE.md potatui/screens/logger_modals.py
git commit -m "docs: document scratchpad feature"
```
