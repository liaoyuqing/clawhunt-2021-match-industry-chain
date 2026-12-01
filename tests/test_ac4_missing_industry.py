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
