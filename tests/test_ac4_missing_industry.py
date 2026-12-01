"""AC4: missing industry data scores 0.5 and produces no reason text.

A member without any confirmed track, chain stage or national industry code
cannot be compared. The factor then degrades to the neutral 0.5 instead of
guessing, and it deliberately leaves the reason empty so the UI shows nothing
explaining a match that was never computed.
"""

from __future__ import annotations

from conftest import make_profile

from industry_chain.chain_graph import ChainEdge, ChainGraph
from industry_chain.factor import (
    DEFAULT_CONFIG,
    LEVEL_NEUTRAL_MISSING_INDUSTRY,
    score_industry_chain,
)


def test_member_without_any_industry_data_scores_0_5(graph):
    """Side A carries no industry data at all."""
    empty = make_profile("M-EMPTY")
    full = make_profile(
        "M-FULL", tracks=("TRK-SMART-WEARABLE",), chain_node="CHN-BRAND", industry_code="C3971"
    )

    result = score_industry_chain(empty, full, graph)

    assert result.score == 0.5
    assert result.level == LEVEL_NEUTRAL_MISSING_INDUSTRY
    assert result.is_neutral is True
    assert result.reason is None


def test_missing_data_on_side_b_is_symmetric(graph):
    """The neutral branch does not depend on argument order."""
    empty = make_profile("M-EMPTY")
    full = make_profile(
        "M-FULL", tracks=("TRK-SMART-WEARABLE",), chain_node="CHN-BRAND", industry_code="C3971"
    )

    result = score_industry_chain(full, empty, graph)

    assert result.score == 0.5
    assert result.reason is None
    assert result.evidence["missing_member_id"] == "M-EMPTY"


def test_both_sides_empty_still_scores_0_5(graph):
    result = score_industry_chain(make_profile("M-A"), make_profile("M-B"), graph)

    assert result.score == 0.5
    assert result.level == LEVEL_NEUTRAL_MISSING_INDUSTRY
    assert result.reason is None


def test_neutral_result_has_no_reason_text_anywhere(graph):
    """Neither the dataclass nor its serialised form carries a reason string."""
    result = score_industry_chain(make_profile("M-A"), make_profile("M-B"), graph)

    payload = result.to_dict()
    assert payload["reason"] is None
    assert payload["score"] == 0.5
    assert payload["level"] == LEVEL_NEUTRAL_MISSING_INDUSTRY
    assert payload["evidence"]["neutral"] is True
    assert payload["evidence"]["missing_fields"] == ["tracks", "industry_code", "chain_node"]


def test_neutral_beats_a_real_chain_relation():
    """Even when a chain edge exists, missing industry data stays neutral."""
    graph = ChainGraph([ChainEdge("CHN-IC-WAFER", "CHN-SENSOR")])
    empty = make_profile("M-EMPTY")
    full = make_profile("M-FULL", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(empty, full, graph)

    assert result.score == 0.5
    assert result.reason is None


def test_neutral_score_matches_the_configured_default():
    """The neutral value is configurable but defaults to the contract 0.5."""
    assert DEFAULT_CONFIG.neutral_score == 0.5


def test_neutral_result_does_not_leak_partial_hits(graph):
    """No all_hits list is emitted for a neutral result."""
    result = score_industry_chain(make_profile("M-EMPTY"), make_profile("M-EMPTY"), graph)

    assert "all_hits" not in result.evidence


# --- partial data: neutral only when nothing at all can be compared ---------


def test_only_tracks_against_only_industry_code_is_neutral(graph):
    """A has a track only, B has an industry code only: no shared dimension."""
    a = make_profile("M-TRACK-ONLY", tracks=("TRK-SMART-WEARABLE",))
    b = make_profile("M-INDUSTRY-ONLY", industry_code="C3971")

    result = score_industry_chain(a, b, graph)

    assert result.score == 0.5
    assert result.level == LEVEL_NEUTRAL_MISSING_INDUSTRY
    assert result.reason is None
    assert result.evidence["comparable_dimensions"] == []
    assert result.evidence["missing_fields_a"] == ["industry_code", "chain_node"]
    assert result.evidence["missing_fields_b"] == ["tracks", "chain_node"]


def test_only_chain_node_against_only_track_is_neutral(graph):
    """A has a chain stage only, B has a track only: still nothing comparable."""
    a = make_profile("M-CHAIN-ONLY", chain_node="CHN-SENSOR")
    b = make_profile("M-TRACK-ONLY", tracks=("TRK-HOME-ENERGY",))

    result = score_industry_chain(a, b, graph)

    assert result.score == 0.5
    assert result.level == LEVEL_NEUTRAL_MISSING_INDUSTRY
    assert result.reason is None
    assert result.evidence["comparable_dimensions"] == []


def test_one_comparable_dimension_keeps_the_normal_scale(graph):
    """Industry codes on both sides: 0.6 must still fire without tracks."""
    a = make_profile("M-A", industry_code="C3912")
    b = make_profile("M-B", industry_code="C3971")

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 0.6
    assert result.level == "same_broad_class"
    assert result.evidence["comparable_dimensions"] == ["industry_code"]
    assert result.reason is not None


def test_shared_track_without_industry_data_still_scores_1_0(graph):
    """A shared track is a comparable dimension, so 1.0 must not degrade."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",))
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",))

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 1.0
    assert result.level == "same_track"
    assert result.evidence["comparable_dimensions"] == ["tracks"]


def test_chain_relation_without_national_industry_data_still_scores_0_8():
    """Both sides carry a chain stage, so the 0.8 level must still fire."""
    graph = ChainGraph([ChainEdge("CHN-IC-WAFER", "CHN-SENSOR")])
    a = make_profile("M-UP", chain_node="CHN-IC-WAFER")
    b = make_profile("M-DOWN", chain_node="CHN-SENSOR")

    result = score_industry_chain(a, b, graph)

    assert result.score == 0.8
    assert result.level == "chain_relation"
    assert result.evidence["comparable_dimensions"] == ["chain_node"]
    assert result.evidence["chain_path"]["upstream_member_id"] == "M-UP"


def test_comparable_but_unmatched_pair_keeps_the_no_hit_reason(graph):
    """A comparable dimension that misses must not fall back to the neutral 0.5."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",))
    b = make_profile("M-B", tracks=("TRK-CIVIL-SERVICE",))

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 0.0
    assert result.level == "no_hit"
    assert result.reason
    assert result.evidence["comparable_dimensions"] == ["tracks"]
