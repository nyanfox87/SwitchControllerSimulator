"""Unit tests for src.keymap. No BT, no pynput."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from src.keymap import load_keymap


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "km.yaml"
    p.write_text(dedent(body), encoding="utf-8")
    return p


def test_default_keymap_loads(tmp_path: Path) -> None:
    """The shipped default file must round-trip cleanly."""
    repo_root = Path(__file__).resolve().parent.parent
    km = load_keymap(repo_root / "configs" / "default_keymap.yaml")
    # Spot-check a few mappings.
    assert km.buttons["k"] == "a"
    assert km.buttons["j"] == "b"
    assert km.dpad["key.up"] == "up"
    assert km.left_stick["w"] == "up"
    assert km.left_stick["d"] == "right"


def test_empty_sections_are_ok(tmp_path: Path) -> None:
    p = _write(tmp_path, "buttons: {}\ndpad: {}\nleft_stick: {}\nright_stick: {}\n")
    km = load_keymap(p)
    assert km.buttons == {}
    assert km.dpad == {}


def test_missing_sections_default_empty(tmp_path: Path) -> None:
    p = _write(tmp_path, "buttons:\n  k: a\n")
    km = load_keymap(p)
    assert km.buttons == {"k": "a"}
    assert km.dpad == {}
    assert km.left_stick == {}
    assert km.right_stick == {}


def test_unknown_button_target_rejected(tmp_path: Path) -> None:
    p = _write(tmp_path, "buttons:\n  k: super_button\n")
    with pytest.raises(ValueError, match="super_button"):
        load_keymap(p)


def test_invalid_dpad_direction_rejected(tmp_path: Path) -> None:
    p = _write(tmp_path, "dpad:\n  key.up: north\n")
    with pytest.raises(ValueError, match="north"):
        load_keymap(p)


def test_invalid_top_level_rejected(tmp_path: Path) -> None:
    p = tmp_path / "km.yaml"
    p.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="top-level"):
        load_keymap(p)


def test_section_must_be_mapping(tmp_path: Path) -> None:
    p = _write(tmp_path, "buttons:\n  - foo\n")
    with pytest.raises(ValueError, match="buttons.*mapping"):
        load_keymap(p)


def test_all_keys_union(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        buttons:
          k: a
        dpad:
          key.up: up
        left_stick:
          w: up
        right_stick:
          key.home: up
        """,
    )
    km = load_keymap(p)
    assert km.all_keys() == {"k", "key.up", "w", "key.home"}
