"""Industry track and supply chain match factor.

Four scored levels, highest wins:

  1.0  both members share a customer defined business track
  0.8  different tracks, but the two chain nodes are upstream/downstream of each other
  0.6  different tracks, no chain relation, same national industry broad class
  0.3  different tracks, no chain relation, same national industry section

When either side has no industry data at all the factor returns the neutral
0.5 and deliberately produces no reason text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .chain_graph import ChainGraph, ChainPath
from .profiles import IndustryProfile, split_industry_code

FACTOR_NAME = "industry_chain"

LEVEL_SAME_TRACK = "same_track"
LEVEL_CHAIN_RELATION = "chain_relation"
LEVEL_SAME_BROAD_CLASS = "same_broad_class"
LEVEL_SAME_SECTION = "same_section"
LEVEL_NO_HIT = "no_hit"
LEVEL_NEUTRAL_MISSING_INDUSTRY = "neutral_missing_industry"

LEVELS_BY_PRIORITY = (
    LEVEL_SAME_TRACK,
    LEVEL_CHAIN_RELATION,
    LEVEL_SAME_BROAD_CLASS,
    LEVEL_SAME_SECTION,
)


@dataclass(frozen=True)
class FactorConfig:
    """Weights and traversal limits. Overridable per deployment."""

    weights: Mapping[str, float] = field(
        default_factory=lambda: {
            LEVEL_SAME_TRACK: 1.0,
            LEVEL_CHAIN_RELATION: 0.8,
            LEVEL_SAME_BROAD_CLASS: 0.6,
            LEVEL_SAME_SECTION: 0.3,
        }
    )
    neutral_score: float = 0.5
    max_chain_hops: int = 6
    chain_relation_requires_different_track: bool = True

    def weight(self, level: str) -> float:
        return float(self.weights[level])


DEFAULT_CONFIG = FactorConfig()


@dataclass(frozen=True)
class FactorResult:
    """Factor output: score, hit level, optional reason text and evidence.

    reason is None whenever the factor is neutral because industry data is
    missing, which is what acceptance criterion 4 asserts.
    """

    factor: str
    score: float
    level: str
    reason: str | None
    evidence: dict[str, Any]

    @property
    def is_neutral(self) -> bool:
        return self.level == LEVEL_NEUTRAL_MISSING_INDUSTRY

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor": self.factor,
            "score": self.score,
            "level": self.level,
            "reason": self.reason,
            "evidence": self.evidence,
        }


def score_industry_chain(
    member_a: IndustryProfile | Mapping[str, object],
    member_b: IndustryProfile | Mapping[str, object],
    graph: ChainGraph | None = None,
    *,
    config: FactorConfig = DEFAULT_CONFIG,
    relations: Iterable[Mapping[str, object]] | None = None,
) -> FactorResult:
    """Score one member pair on the industry / supply chain factor.

    graph may be passed directly, or relations (raw chain_relation rows) which
    are turned into a graph on the fly. Passing neither means no chain data is
    available and the 0.8 level simply never fires.
    """
    a = _as_profile(member_a)
    b = _as_profile(member_b)
    if graph is None and relations is not None:
        graph = ChainGraph.from_rows(relations)
    if graph is None:
        graph = ChainGraph()

    missing_a = _missing_fields(a)
    missing_b = _missing_fields(b)
    if missing_a or missing_b:
        return FactorResult(
            factor=FACTOR_NAME,
            score=config.neutral_score,
            level=LEVEL_NEUTRAL_MISSING_INDUSTRY,
            reason=None,
            evidence={
                "neutral": True,
                "missing_member_id": a.member_id if missing_a else b.member_id,
                "missing_fields": missing_a or missing_b,
                "members": [_profile_evidence(a), _profile_evidence(b)],
            },
        )

    hits: list[dict[str, Any]] = []

    shared_tracks = tuple(sorted(set(a.tracks) & set(b.tracks)))
    if shared_tracks:
        track = shared_tracks[0]
        hits.append(
            {
                "level": LEVEL_SAME_TRACK,
                "score": config.weight(LEVEL_SAME_TRACK),
                "evidence": {
                    "matched_track_code": track,
                    "shared_tracks": list(shared_tracks),
                    "sources": [a.track_source, b.track_source],
                    "updated_at": _updated_pair(a, b),
                },
            }
        )

    chain_path: ChainPath | None = graph.find_relation(
        a.member_id,
        a.chain_node,
        b.member_id,
        b.chain_node,
        max_hops=config.max_chain_hops,
    )
    if chain_path is not None and not (
        config.chain_relation_requires_different_track and shared_tracks
    ):
        hits.append(
            {
                "level": LEVEL_CHAIN_RELATION,
                "score": config.weight(LEVEL_CHAIN_RELATION),
                "evidence": {
                    "matched_upstream_node": chain_path.upstream_node,
                    "matched_downstream_node": chain_path.downstream_node,
                    "chain_path": chain_path.to_evidence(),
                    "sources": [a.chain_source, b.chain_source],
                    "updated_at": _updated_pair(a, b),
                },
            }
        )

    industry_hit = _industry_hit(a, b, config)
    if industry_hit is not None:
        hits.append(industry_hit)

    if not hits:
        return FactorResult(
            factor=FACTOR_NAME,
            score=0.0,
            level=LEVEL_NO_HIT,
            reason="赛道、产业链与国标行业均无交集",
            evidence={
                "members": [_profile_evidence(a), _profile_evidence(b)],
                "tracks_a": list(a.tracks),
                "tracks_b": list(b.tracks),
                "industry_a": a.industry_code,
                "industry_b": b.industry_code,
                "chain_node_a": a.chain_node,
                "chain_node_b": b.chain_node,
                "sources": [a.track_source, a.chain_source, a.industry_source],
                "updated_at": _updated_pair(a, b),
            },
        )

    hits.sort(key=lambda h: (-float(h["score"]), _priority(h["level"])))
    best = hits[0]
    evidence = dict(best["evidence"])
    evidence["members"] = [_profile_evidence(a), _profile_evidence(b)]
    evidence["all_hits"] = [
        {"level": h["level"], "score": h["score"]} for h in hits
    ]
    return FactorResult(
        factor=FACTOR_NAME,
        score=float(best["score"]),
        level=str(best["level"]),
        reason=_reason(best["level"], best["evidence"], a, b),
        evidence=evidence,
    )


def _reason(level: str, evidence: Mapping[str, Any], a: IndustryProfile, b: IndustryProfile) -> str:
    if level == LEVEL_SAME_TRACK:
        return "同一客户自定义赛道：" + str(evidence.get("matched_track_code"))
    if level == LEVEL_CHAIN_RELATION:
        path = evidence["chain_path"]
        return (
            "产业链上下游："
            + str(path["upstream_member_id"])
            + " 是 "
            + str(path["downstream_member_id"])
            + " 的上游（"
            + str(path["upstream_node"])
            + " -> "
            + str(path["downstream_node"])
            + "，"
            + str(path["path_text"])
            + "）"
        )
    if level == LEVEL_SAME_BROAD_CLASS:
        return "同一国标行业大类：" + str(evidence.get("matched_broad_class"))
    if level == LEVEL_SAME_SECTION:
        return "同一国标行业门类：" + str(evidence.get("matched_section"))
    return LEVEL_NO_HIT


def _industry_hit(
    a: IndustryProfile, b: IndustryProfile, config: FactorConfig
) -> dict[str, Any] | None:
    """Same broad class scores 0.6; same section scores 0.3."""
    pair_a = split_industry_code(a.industry_code)
    pair_b = split_industry_code(b.industry_code)
    if pair_a is None or pair_b is None:
        return None
    section_a, broad_a = pair_a
    section_b, broad_b = pair_b
    base = {
        "industry_code_a": a.industry_code,
        "industry_code_b": b.industry_code,
        "sources": [a.industry_source, b.industry_source],
        "updated_at": _updated_pair(a, b),
    }
    if broad_a == broad_b:
        evidence = dict(base)
        evidence.update(
            {
                "matched_broad_class": broad_a,
                "matched_industry_code": a.industry_code,
            }
        )
        return {
            "level": LEVEL_SAME_BROAD_CLASS,
            "score": config.weight(LEVEL_SAME_BROAD_CLASS),
            "evidence": evidence,
        }
    if section_a == section_b:
        evidence = dict(base)
        evidence.update({"matched_section": section_a})
        return {
            "level": LEVEL_SAME_SECTION,
            "score": config.weight(LEVEL_SAME_SECTION),
            "evidence": evidence,
        }
    return None


def _priority(level: str) -> int:
    try:
        return LEVELS_BY_PRIORITY.index(level)
    except ValueError:
        return len(LEVELS_BY_PRIORITY)


def _as_profile(value: IndustryProfile | Mapping[str, object]) -> IndustryProfile:
    if isinstance(value, IndustryProfile):
        return value
    return IndustryProfile.from_mapping(value)


def _missing_fields(profile: IndustryProfile) -> list[str]:
    if profile.has_tracks or profile.has_industry_code or profile.has_chain_node:
        return []
    return ["tracks", "industry_code", "chain_node"]


def _profile_evidence(profile: IndustryProfile) -> dict[str, Any]:
    return {
        "member_id": profile.member_id,
        "tracks": list(profile.tracks),
        "chain_node": profile.chain_node,
        "industry_code": profile.industry_code,
        "industry_section": (profile.industry_pair or (None, None))[0],
        "industry_broad_class": (profile.industry_pair or (None, None))[1],
        "track_source": profile.track_source,
        "chain_source": profile.chain_source,
        "industry_source": profile.industry_source,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


def _updated_pair(a: IndustryProfile, b: IndustryProfile) -> dict[str, str | None]:
    return {
        "a": a.updated_at.isoformat() if a.updated_at else None,
        "b": b.updated_at.isoformat() if b.updated_at else None,
    }
