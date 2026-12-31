# Scratchpad — Design

**Date:** 2026-12-31

## Intent

Give operators a quick per-activation notepad inside the logger. Press a key, type
free-form notes (callsigns heard, frequencies, reminders), close, and keep logging
without leaving the screen. The note belongs to the activation: it is saved with the
session and comes back when that session is resumed.

## Goals

- F9 in the logger opens a modal with a multi-line text area pre-filled with the
  current activation's scratchpad.
- Closing the modal saves the text onto the session and writes the session JSON.
- Resuming a session restores its scratchpad.
- Old session files without the field still load.

## Non-goals

- No export to ADIF or inclusion in the session summary (possible follow-up).
- No per-QSO use — QSOs already have their own `notes` field.
- No global/persistent pad across activations.

## Approaches

- **A. `scratchpad: str` field on `Session`** (chosen) — lives in the session JSON,
  saved by the existing save path, restored by the existing resume path, no new files.
- **B. Sidecar `*-notes.txt` file next to the log** — readable outside potatui, but a
  third file to create/sync/clean up and resume would still need to load it.
- **C. Separate notes store in config dir** — splits the activation across unrelated
  locations; rejected.

## Design (decided / builder calls)

- **Model** (`potatui/session.py`): add `scratchpad: str = ""` to `Session`
  (alongside `my_state`). Include it in `to_dict()`; `from_dict()` uses
  `d.setdefault("scratchpad", "")`.
- **Editor**: `ScratchpadModal(ModalScreen[str | None])` in
  `potatui/screens/logger_modals.py`, containing a Textual 8 `TextArea`
  (multi-line, scrolls, Ctrl+Z undo) pre-filled with the current scratchpad.
  Title shows the activation context (callsign + park). A one-line footer hints
  the close key. Escape saves and closes (dismisses with the text); dirty-check not
  needed — always save on close. Ctrl+S also saves and closes.
- **Logger** (`potatui/screens/logger.py`): bind `f9` to a `scratchpad` action
  (shown in BINDINGS), push the modal via `self.app.push_screen(...)` with a
  callback that stores the returned text on `self.session.scratchpad` and calls
  `self._save_session()`. No callback result (cancelled) leaves the note untouched.
- **Reserved key** (`potatui/commands.py`): add `"f9"` to `RESERVED_KEYS`.
- **CSS**: modal styles live in the modal's `CSS` block, following the pattern of
  the other modals in `logger_modals.py`.
- **Docs**: update `CLAUDE.md` (key bindings table, architecture notes) and bump
  `_LAST_UPDATED` in `logger_modals.py` in the implementation commit.

## Left to the builder

- Exact modal sizing, placeholder text, and footer wording.
- Whether an indicator in the logger header is worth adding when notes are non-empty
  (optional; default none).
