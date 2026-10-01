"""Drift gate: every canonical ``AddRequest`` field must be reachable from EVERY ``add()`` surface.

AD-312 threaded ``occurred_at`` through the engine and the local path but not through
``SharedMemoryService.add`` or either SDK, and nothing noticed: ``mu-contracts``'
``test_sdk_wire_parity`` compares request *body shapes*, not the ``add()`` *method* a caller types.
This test closes that gap for the surfaces this repo can see:

* ``MemoryClient.add`` (Python SDK) — a keyword for every ``AddRequest`` field.
* ``AddOptions`` in the sibling ``mu-sdk-js/src/client.ts`` — a camelCase key for every field
  (read as TEXT, like ``test_sdk_wire_parity``; skips only when the sibling is absent and
  ``MU_REQUIRE_SIBLING_REPOS`` is not set).

Adding a field to ``AddRequest`` without adding it to both clients turns this red.
"""

from __future__ import annotations

import inspect
import os
import re
from pathlib import Path

import pytest
from mu_contracts.contracts.requests import AddRequest

from mu_sdk.client import MemoryClient

pytestmark = pytest.mark.unit

#: ``content`` is the positional first argument everywhere; it is not an option key.
_POSITIONAL = {"content"}


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def _fields() -> set[str]:
    return set(AddRequest.model_fields) - _POSITIONAL


def test_the_python_client_add_takes_every_canonical_add_field() -> None:
    params = set(inspect.signature(MemoryClient.add).parameters)
    missing = _fields() - params
    assert (
        not missing
    ), f"MemoryClient.add() has no keyword for AddRequest field(s): {sorted(missing)}"


def test_the_python_client_add_takes_occurred_at() -> None:
    """Pins the specific AD-312 field so the gate above cannot be satisfied by deleting it from
    ``AddRequest`` in a refactor."""
    assert "occurred_at" in AddRequest.model_fields
    assert "occurred_at" in inspect.signature(MemoryClient.add).parameters


def test_the_js_client_add_options_has_every_canonical_add_field() -> None:
    js = Path(__file__).resolve().parents[3] / "mu-sdk-js" / "src" / "client.ts"
    if not js.is_file():
        if os.environ.get("MU_REQUIRE_SIBLING_REPOS", "").strip().lower() in {"1", "true", "yes"}:
            pytest.fail(f"sibling repo mu-sdk-js not checked out at {js}")
        pytest.skip(f"sibling repo mu-sdk-js not checked out at {js}")
    text = js.read_text(encoding="utf-8")
    block = re.search(r"export interface AddOptions\b[^{]*\{(.*?)\n\}", text, re.DOTALL)
    assert block, "could not find `export interface AddOptions` in mu-sdk-js/src/client.ts"
    # Strip comments (their prose contains `word?:`-looking text), then collect `key?:` / `key:`.
    body = re.sub(r"/\*.*?\*/", "", block.group(1), flags=re.DOTALL)
    body = re.sub(r"//[^\n]*", "", body)
    keys = set(re.findall(r"^\s*(\w+)\??:", body, re.MULTILINE))
    missing = {_camel(f) for f in _fields()} - keys
    assert (
        not missing
    ), f"mu-sdk-js AddOptions has no key for AddRequest field(s): {sorted(missing)}"
