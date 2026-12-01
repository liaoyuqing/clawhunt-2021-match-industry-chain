"""S2-TAX catalog adapter.

The real deployment reads the dictionary and tag center (S2-TAX) over HTTP.
This module keeps the same shape locally: a loaded catalog object with chain
nodes and the national industry (GB/T 4754 style) hierarchy, so the factor and
the CSV importer depend on an interface rather than on a database dump.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG_PATH = PACKAGE_DIR / "data" / "tax_catalog.json"


@dataclass(frozen=True)
class ChainNode:
    """One industry chain stage node published by S2-TAX."""

    code: str
    name: str
    stage: str = ""
    updated_at: datetime | None = None
    source: str = "tax_catalog.chain_nodes"


@dataclass(frozen=True)
class IndustryNode:
    """One national industry code with its broad class and section."""

    code: str
    name: str
    broad_class: str
    broad_class_name: str
    section: str
    section_name: str
    updated_at: datetime | None = None
    source: str = "tax_catalog.industries"


class UnknownCatalogCode(KeyError):
    """Raised when a code is not present in the S2-TAX catalog."""

    def __init__(self, kind: str, code: str) -> None:
        super().__init__(code)
        self.kind = kind
        self.code = code

    def __str__(self) -> str:
        return f"unknown {self.kind} code in S2-TAX catalog: {self.code}"


class TaxCatalog:
    """In-memory view of the S2-TAX dictionaries this factor needs."""

    def __init__(
        self,
        chain_nodes: Mapping[str, ChainNode],
        industries: Mapping[str, IndustryNode],
        *,
        version: str = "",
    ) -> None:
        self._chain_nodes = dict(chain_nodes)
        self._industries = dict(industries)
        self.version = version

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TaxCatalog":
        chain_nodes = {
            str(item["code"]): ChainNode(
                code=str(item["code"]),
                name=str(item.get("name", "")),
                stage=str(item.get("stage", "")),
                updated_at=_parse_dt(item.get("updated_at")),
            )
            for item in payload.get("chain_nodes", [])
        }
        industries = {
            str(item["code"]): IndustryNode(
                code=str(item["code"]),
                name=str(item.get("name", "")),
                broad_class=str(item.get("broad_class", str(item["code"])[:2])),
                broad_class_name=str(item.get("broad_class_name", "")),
                section=str(item.get("section", "")),
                section_name=str(item.get("section_name", "")),
                updated_at=_parse_dt(item.get("updated_at")),
            )
            for item in payload.get("industries", [])
        }
        return cls(chain_nodes, industries, version=str(payload.get("version", "")))

    def chain_node(self, code: str) -> ChainNode:
        try:
            return self._chain_nodes[code]
        except KeyError as exc:
            raise UnknownCatalogCode("chain node", code) from exc

    def industry(self, code: str) -> IndustryNode:
        try:
            return self._industries[code]
        except KeyError as exc:
            raise UnknownCatalogCode("industry", code) from exc

    def has_chain_node(self, code: str) -> bool:
        return code in self._chain_nodes

    def has_industry(self, code: str) -> bool:
        return code in self._industries

    @property
    def chain_node_codes(self) -> tuple[str, ...]:
        return tuple(sorted(self._chain_nodes))

    @property
    def industry_codes(self) -> tuple[str, ...]:
        return tuple(sorted(self._industries))


_DEFAULT: TaxCatalog | None = None


def load_catalog(path: str | Path | None = None) -> TaxCatalog:
    """Load the catalog from disk. Defaults to the bundled S2-TAX stub."""
    target = Path(path) if path else DEFAULT_CATALOG_PATH
    payload = json.loads(target.read_text(encoding="utf-8"))
    return TaxCatalog.from_dict(payload)


def default_catalog() -> TaxCatalog:
    """Process wide lazy singleton for the bundled stub."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = load_catalog()
    return _DEFAULT


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
