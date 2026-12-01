"""AC1: each of the four rule levels has a test and yields its configured score."""

from __future__ import annotations

from conftest import make_profile

from industry_chain.chain_graph import ChainGraph
from industry_chain.factor import (
    LEVEL_CHAIN_RELATION,
    LEVEL_SAME_BROAD_CLASS,
    LEVEL_SAME_SECTION,
    LEVEL_SAME_TRACK,
    score_industry_chain,
)


def test_level_same_track_scores_1_0(graph):
    """Level 1: both members share the customer defined track."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",), industry_code="C3899")

    result = score_industry_chain(a, b, graph)

    assert result.score == 1.0
    assert result.level == LEVEL_SAME_TRACK
    assert "TRK-SMART-WEARABLE" in (result.reason or "")
    assert result.evidence["matched_track_code"] == "TRK-SMART-WEARABLE"


def test_level_chain_relation_scores_0_8(graph):
    """Level 2: different tracks, but the chain nodes are upstream/downstream."""
    a = make_profile("M-A", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    b = make_profile("M-B", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(a, b, graph)

    assert result.score == 0.8
    assert result.level == LEVEL_CHAIN_RELATION
    assert result.evidence["chain_path"]["hops"] >= 1


def test_level_same_broad_class_scores_0_6():
    """Level 3: different tracks, no chain data, same two digit broad class."""
    a = make_profile("M-A", tracks=("TRK-EMBEDDED-TOOL",), industry_code="C3912")
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 0.6
    assert result.level == LEVEL_SAME_BROAD_CLASS
    assert result.evidence["matched_broad_class"] == "39"


def test_level_same_section_scores_0_3():
    """Level 4: different tracks and broad classes, same section letter."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")
    b = make_profile("M-B", tracks=("TRK-INDUSTRIAL-SENSOR",), industry_code="C3512")

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 0.3
    assert result.level == LEVEL_SAME_SECTION
    assert result.evidence["matched_section"] == "C"


def test_highest_level_wins_when_several_match(graph):
    """Same track plus same broad class must report the higher 1.0."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")

    result = score_industry_chain(a, b, graph)

    assert result.score == 1.0
    assert result.level == LEVEL_SAME_TRACK
    assert len(result.evidence["all_hits"]) >= 2


def test_no_overlap_scores_zero():
    """No shared track, no chain link, different sections."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")
    b = make_profile("M-B", tracks=("TRK-CIVIL-SERVICE",), industry_code="L7210")

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 0.0
    assert result.level == "no_hit"


def test_config_weights_are_used():
    """The four levels are configurable, which keeps the scale auditable."""
    from industry_chain.factor import FactorConfig

    config = FactorConfig(weights={"same_track": 0.9, "chain_relation": 0.7, "same_broad_class": 0.55, "same_section": 0.25})
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",))
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",))

    result = score_industry_chain(a, b, ChainGraph(), config=config)

    assert result.score == 0.9
