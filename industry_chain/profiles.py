"""Industry profile value object fed by S2-TAX and S2-CRM."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Mapping


@dataclass(frozen=True)
class IndustryProfile:
    """One member company as seen by this factor.

    tracks holds the customer defined business track codes confirmed in S2-TAX.
    chain_node is the confirmed S2-TAX chain stage code.
    industry_code is the national industry code in the normalized form
    C3912, that is the section letter followed by the numeric division.
    """

    member_id: str
    tracks: tuple[str, ...] = ()
    chain_node: str | None = None
    industry_code: str | None = None
    track_source: str = "members.tracks"
    chain_source: str = "members.chain_node"
    industry_source: str = "members.industry_code"
    updated_at: datetime | None = None

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> "IndustryProfile":
        tracks_raw = data.get("tracks") or ()
        if isinstance(tracks_raw, str):
            tracks_raw = (tracks_raw,)
        tracks = tuple(sorted({str(t).strip() for t in tracks_raw if str(t).strip()}))
        updated_at = _parse_dt(data.get("updated_at"))
        return cls(
            member_id=str(data.get("member_id") or ""),
            tracks=tracks,
            chain_node=_clean(data.get("chain_node")),
            industry_code=_clean(data.get("industry_code")),
            track_source=str(data.get("track_source") or "members.tracks"),
            chain_source=str(data.get("chain_source") or "members.chain_node"),
            industry_source=str(data.get("industry_source") or "members.industry_code"),
            updated_at=updated_at,
        )

    @property
    def has_tracks(self) -> bool:
        return bool(self.tracks)

    @property
    def has_chain_node(self) -> bool:
        return bool(self.chain_node)

    @property
    def has_industry_code(self) -> bool:
        return bool(self.industry_code)

    @property
    def industry_pair(self) -> tuple[str, str] | None:
        """Return (section, broad_class) for the normalized industry code.

        A code such as C3912 maps to section C and broad class 39, which are
        the two tiers this factor scores at 0.3 and 0.6.
        """
        code = self.industry_code
        if not code:
            return None
        if len(code) < 3 or not code[0].isalpha() or not code[1:3].isdigit():
            return None
        return (code[0], code[1:3])


def split_industry_code(code: str | None) -> tuple[str, str] | None:
    """Normalize C3912 into (section, broad_class); return None when malformed."""
    if not code:
        return None
    text_value = str(code).strip().upper()
    if len(text_value) < 3:
        return None
    if not text_value[0].isalpha() or not text_value[1:3].isdigit():
        return None
    return (text_value[0], text_value[1:3])


def _clean(value: object) -> str | None:
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _parse_dt(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def build_profiles(rows: Iterable[Mapping[str, object]]) -> dict[str, IndustryProfile]:
    """Index S2-CRM member rows by member_id."""
    return {p.member_id: p for p in (IndustryProfile.from_mapping(r) for r in rows)}
