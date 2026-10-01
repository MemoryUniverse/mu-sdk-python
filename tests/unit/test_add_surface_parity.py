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
from mu_contracts.contracts.requests import AddRequest, MemoryCreateRequest

from mu_sdk.client import MemoryClient
from mu_sdk.models.memory import MemoryCreateRequest as SdkMemoryCreateRequest

pytestmark = pytest.mark.unit

#: ``content`` is the positional first argument everywhere; it is not an option key.
_POSITIONAL = {"content"}


def _sibling_js_dir() -> Path:
    """The mu-sdk-js checkout to read. ``MU_SDK_JS_DIR`` wins (a lane working in a git worktree is
    not a sibling of this one under its canonical name); otherwise the sibling next to this repo."""
    override = os.environ.get("MU_SDK_JS_DIR", "").strip()
    return Path(override) if override else Path(__file__).resolve().parents[3] / "mu-sdk-js"


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def _fields() -> set[str]:
    return set(AddRequest.model_fields) - _POSITIONAL


def test_the_python_client_add_takes_every_canonical_add_field() -> None:
    params = set(inspect.signature(MemoryClient.add).parameters)
    missing = _fields() - params
    assert not missing, (
        f"MemoryClient.add() has no keyword for AddRequest field(s): {sorted(missing)}"
    )


def test_the_python_client_add_takes_occurred_at() -> None:
    """Pins the specific AD-312 field so the gate above cannot be satisfied by deleting it from
    ``AddRequest`` in a refactor."""
    assert "occurred_at" in AddRequest.model_fields
    assert "occurred_at" in inspect.signature(MemoryClient.add).parameters


def test_the_js_client_add_options_has_every_canonical_add_field() -> None:
    js = _sibling_js_dir() / "src" / "client.ts"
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
    assert not missing, (
        f"mu-sdk-js AddOptions has no key for AddRequest field(s): {sorted(missing)}"
    )


# ---- AD-346: the HOSTED wire body, not only the add() method ------------------------------------
def test_the_sdk_hosted_write_body_declares_exactly_the_contracts_fields() -> None:
    """``mu_sdk.models.memory.MemoryCreateRequest`` is a LOCAL re-declaration of the contract's
    hosted body (both are ``extra="forbid"``). Subset => a capability the SDK cannot send (this is
    how ``occurred_at`` was unreachable over the hosted wire); superset => a hard 422. Exact
    equality is therefore the only rule that is right in both directions."""
    contract = set(MemoryCreateRequest.model_fields)
    sdk = set(SdkMemoryCreateRequest.model_fields)
    assert sdk == contract, (
        f"hosted write body drift: SDK-only {sorted(sdk - contract)}, "
        f"contract-only {sorted(contract - sdk)}"
    )
    assert "occurred_at" in sdk


def test_the_js_hosted_write_schema_declares_exactly_the_contracts_fields() -> None:
    """The TS twin hand-writes ``memoryCreateRequestSchema`` with ``.strict()``. Read as TEXT with
    comments stripped BEFORE any splitting (``mu-core/scripts/wire_contract.py::_ts_fields`` once
    split on depth-0 commas first, so a comma inside comment prose ate the next field)."""
    js = _sibling_js_dir() / "src" / "models" / "memory.ts"
    if not js.is_file():
        if os.environ.get("MU_REQUIRE_SIBLING_REPOS", "").strip().lower() in {"1", "true", "yes"}:
            pytest.fail(f"sibling repo mu-sdk-js not checked out at {js}")
        pytest.skip(f"sibling repo mu-sdk-js not checked out at {js}")
    text = re.sub(r"/\*.*?\*/", "", js.read_text(encoding="utf-8"), flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    start = text.index("export const memoryCreateRequestSchema")
    end = text.index(".strict()", start)
    block = text[start:end]
    keys = set(re.findall(r"^\s{4}(\w+):", block, re.MULTILINE))
    assert keys == set(MemoryCreateRequest.model_fields), (
        f"mu-sdk-js memoryCreateRequestSchema drift: TS-only "
        f"{sorted(keys - set(MemoryCreateRequest.model_fields))}, contract-only "
        f"{sorted(set(MemoryCreateRequest.model_fields) - keys)}"
    )
