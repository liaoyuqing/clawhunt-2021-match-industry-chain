"""AC2: the upstream/downstream relation is recognised from both sides.

Direction matters: an edge (A -> B) stores only that A ships to B. The factor
must still answer 0.8 when the pair is handed over as (B, A), and the evidence
must keep naming the real upstream member, not the first argument.
"""

from __future__ import annotations

from conftest import make_profile

from industry_chain.chain_graph import ChainEdge, ChainGraph
from industry_chain.factor import LEVEL_CHAIN_RELATION, score_industry_chain


def test_relation_recognised_with_upstream_as_first_argument(graph):
    """A is the chip maker, B the sensor vendor: A -> B in the CSV."""
    a = make_profile("M-UP", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    b = make_profile("M-DOWN", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(a, b, graph)

    assert result.score == 0.8
    assert result.level == LEVEL_CHAIN_RELATION
    path = result.evidence["chain_path"]
    assert path["upstream_member_id"] == "M-UP"
    assert path["downstream_member_id"] == "M-DOWN"
    assert path["upstream_node"] == "CHN-IC-WAFER"
    assert path["downstream_node"] == "CHN-SENSOR"


def test_relation_recognised_with_upstream_as_second_argument(graph):
    """Same two members, arguments swapped: direction must still be correct."""
    up = make_profile("M-UP", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    down = make_profile("M-DOWN", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(down, up, graph)

    assert result.score == 0.8
    assert result.level == LEVEL_CHAIN_RELATION
    path = result.evidence["chain_path"]
    assert path["upstream_member_id"] == "M-UP"
    assert path["downstream_member_id"] == "M-DOWN"


def test_evidence_reason_names_the_upstream_party(graph):
    """The reason text has to say which member is upstream of which."""
    up = make_profile("M-UP", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    down = make_profile("M-DOWN", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(down, up, graph)

    reason = result.reason or ""
    assert "M-UP" in reason
    assert "M-DOWN" in reason
    assert reason.index("M-UP") < reason.index("M-DOWN")
    assert "上游" in reason


def test_multi_hop_path_lists_every_stage(graph):
    """WAFER to SMT is not a direct edge; the resolved path keeps the hops."""
    up = make_profile("M-UP", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    down = make_profile("M-DOWN", tracks=("TRK-SMART-WEARABLE",), chain_node="CHN-SMT")

    result = score_industry_chain(up, down, graph)

    assert result.level == LEVEL_CHAIN_RELATION
    path = result.evidence["chain_path"]
    assert path["hops"] >= 2
    assert path["path"][0] == "CHN-IC-WAFER"
    assert path["path"][-1] == "CHN-SMT"
    assert " -> " in path["path_text"]


def test_graph_answers_both_directions():
    """One stored edge is queryable as downstream_of and as upstream_of."""
    graph = ChainGraph([ChainEdge("CHN-IC-DESIGN", "CHN-IC-WAFER")])

    assert graph.downstream_of("CHN-IC-DESIGN") == ("CHN-IC-WAFER",)
    assert graph.upstream_of("CHN-IC-WAFER") == ("CHN-IC-DESIGN",)
    assert graph.downstream_of("CHN-IC-WAFER") == ()
    assert graph.upstream_of("CHN-IC-DESIGN") == ()


def test_reverse_pair_is_not_a_chain_relation_when_unrelated():
    """Two nodes with no edge either way must not be reported as related."""
    graph = ChainGraph([ChainEdge("CHN-BRAND", "CHN-RETAIL")])
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), chain_node="CHN-IC-WAFER")
    b = make_profile("M-B", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    result = score_industry_chain(a, b, graph)

    assert result.level != LEVEL_CHAIN_RELATION
    assert result.score == 0.0


def test_same_chain_node_is_not_upstream_of_itself():
    """A member can never be its own upstream or downstream."""
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), chain_node="CHN-SMT")
    b = make_profile("M-B", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SMT")

    result = score_industry_chain(a, b, graph=None)

    assert result.level != LEVEL_CHAIN_RELATION
    assert result.score == 0.0


def test_hop_limit_stops_short_paths():
    """max_hops keeps long chains from becoming a relation."""
    graph = ChainGraph(
        [
            ChainEdge("CHN-RAW-MATERIAL", "CHN-IC-WAFER"),
            ChainEdge("CHN-IC-WAFER", "CHN-IC-PACKAGE"),
            ChainEdge("CHN-IC-PACKAGE", "CHN-SENSOR"),
        ]
    )
    a = make_profile("M-A", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-RAW-MATERIAL")
    b = make_profile("M-B", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    from industry_chain.factor import FactorConfig

    narrow = FactorConfig(max_chain_hops=1)
    result = score_industry_chain(a, b, graph, config=narrow)

    assert result.level != LEVEL_CHAIN_RELATION
    assert score_industry_chain(a, b, graph).level == LEVEL_CHAIN_RELATION
