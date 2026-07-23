"""Unit tests for the pure stick-vector helper. Avoids importing the full
keyboard_input module so we don't need pynput at test time."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

# Load the stick resolver without importing pynput. We pull just the helper
# function out by reading its source — the function is dependency-free.
_SRC = Path(__file__).resolve().parent.parent / "src" / "keyboard_input.py"


def _load_resolver():
    """Extract `_resolve_stick_vector` from src/keyboard_input.py without
    importing pynput. We compile only the helper's source."""
    src_text = _SRC.read_text(encoding="utf-8")
    # Cheap, robust: exec the math import + function def in an isolated namespace.
    marker = "def _resolve_stick_vector"
    idx = src_text.index(marker)
    snippet = "import math\nfrom typing import Iterable\n" + src_text[idx:]
    ns: dict = {}
    exec(compile(snippet, str(_SRC), "exec"), ns)
    return ns["_resolve_stick_vector"]


resolve = _load_resolver()


def test_neutral() -> None:
    assert resolve(set()) == (0.0, 0.0)


@pytest.mark.parametrize(
    "held,expected",
    [
        ({"up"}, (0.0, 1.0)),
        ({"down"}, (0.0, -1.0)),
        ({"left"}, (-1.0, 0.0)),
        ({"right"}, (1.0, 0.0)),
    ],
)
def test_cardinal(held, expected) -> None:
    assert resolve(held) == expected


def test_opposing_pair_cancels() -> None:
    assert resolve({"up", "down"}) == (0.0, 0.0)
    assert resolve({"left", "right"}) == (0.0, 0.0)
    assert resolve({"up", "down", "left", "right"}) == (0.0, 0.0)


def test_diagonal_is_unit_length() -> None:
    x, y = resolve({"up", "right"})
    assert math.isclose(math.hypot(x, y), 1.0, rel_tol=1e-9)
    assert x > 0 and y > 0
    x, y = resolve({"down", "left"})
    assert math.isclose(math.hypot(x, y), 1.0, rel_tol=1e-9)
    assert x < 0 and y < 0
