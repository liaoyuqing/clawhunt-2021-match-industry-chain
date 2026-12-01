"""Adapters that plug this factor into S2-TAX and S2-CRM.

Both dependencies are delivered by other work orders. Until they land, the
factor runs against local snapshots behind the same interfaces:

  S2-TAX  ->  chain node dictionary + confirmed business tracks + industry codes
  S2-CRM  ->  the member record that owns those confirmed tags

Integration points for the real services are the two classes below: replace
LocalTaxDirectory / LocalCrmDirectory with HTTP clients that expose the same
three methods and nothing in the factor has to change.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol

from .catalog import TaxCatalog, default_catalog
from .profiles import IndustryProfile, build_profiles

DEFAULT_MEMBERS_PATH = Path(__file__).resolve().parent / "data" / "s2crm_members.json"


class TaxDirectory(Protocol):
    """S2-TAX integration point."""

    def chain_node_exists(self, code: str) -> bool: ...

    def track_exists(self, code: str) -> bool: ...

    def industry_meta(self, code: str) -> Mapping[str, Any]: ...


class CrmDirectory(Protocol):
    """S2-CRM integration point."""

    def member(self, member_id: str) -> IndustryProfile | None: ...

    def members(self) -> Iterable[IndustryProfile]: ...


class LocalTaxDirectory:
    """Read-only S2-TAX snapshot used by tests and offline runs."""

    def __init__(self, catalog: TaxCatalog | None = None) -> None:
        self._catalog = catalog or default_catalog()

    @property
    def catalog(self) -> TaxCatalog:
        return self._catalog

    def chain_node_exists(self, code: str) -> bool:
        return self._catalog.has_chain_node(code)

    def track_exists(self, code: str) -> bool:
        # Tracks are open ended customer defined values in phase one.
        return bool(code and code.strip())

    def industry_meta(self, code: str) -> Mapping[str, Any]:
        node = self._catalog.industry(code)
        return {
            "code": node.code,
            "name": node.name,
            "broad_class": node.broad_class,
            "section": node.section,
        }


class LocalCrmDirectory:
    """Read-only S2-CRM member snapshot used by tests and offline runs."""

    def __init__(self, path: str | Path | None = None) -> None:
        target = Path(path) if path else DEFAULT_MEMBERS_PATH
        payload = json.loads(target.read_text(encoding="utf-8"))
        rows = payload.get("members", payload if isinstance(payload, list) else [])
        self._members = build_profiles(rows)

    def member(self, member_id: str) -> IndustryProfile | None:
        return self._members.get(member_id)

    def members(self) -> Iterable[IndustryProfile]:
        return tuple(self._members.values())
