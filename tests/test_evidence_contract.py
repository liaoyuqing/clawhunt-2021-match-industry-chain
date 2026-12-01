"""Evidence contract and S2 adapter tests.

Every scored result has to carry the matched code, the source field and the
updated_at timestamp, which is what the matching service shows to operators.
"""

from __future__ import annotations

from conftest import make_profile

from industry_chain.chain_graph import ChainGraph
from industry_chain.factor import FACTOR_NAME, score_industry_chain
from industry_chain.integrations import LocalCrmDirectory, LocalTaxDirectory


def test_same_track_evidence_carries_code_source_and_timestamp(graph):
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",), updated_at="2026-11-20T02:10:00Z")
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",), updated_at="2026-11-21T03:00:00Z")

    result = score_industry_chain(a, b, graph)

    assert result.factor == FACTOR_NAME
    assert result.evidence["matched_track_code"] == "TRK-SMART-WEARABLE"
    assert result.evidence["sources"] == ["members.tracks", "members.tracks"]
    assert result.evidence["updated_at"]["a"].startswith("2026-11-20")
    assert result.evidence["updated_at"]["b"].startswith("2026-11-21")


def test_chain_evidence_carries_both_ends_and_path(graph):
    a = make_profile("M-A", tracks=("TRK-INDUSTRIAL-SENSOR",), chain_node="CHN-IC-WAFER")
    b = make_profile("M-B", tracks=("TRK-HOME-ENERGY",), chain_node="CHN-SENSOR")

    path = score_industry_chain(a, b, graph).evidence["chain_path"]

    assert path["upstream_node"] == "CHN-IC-WAFER"
    assert path["downstream_node"] == "CHN-SENSOR"
    assert path["upstream_member_id"] == "M-A"
    assert path["downstream_member_id"] == "M-B"
    assert isinstance(path["path"], list)


def test_industry_evidence_carries_the_matched_level(graph):
    a = make_profile("M-A", tracks=("TRK-EMBEDDED-TOOL",), industry_code="C3912")
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",), industry_code="C3971")

    evidence = score_industry_chain(a, b, graph).evidence

    assert evidence["matched_broad_class"] == "39"
    assert evidence["matched_industry_code"] == "C3912"
    assert evidence["industry_code_b"] == "C3971"


def test_result_serialises_for_the_matching_api(graph):
    a = make_profile("M-A", tracks=("TRK-SMART-WEARABLE",))
    b = make_profile("M-B", tracks=("TRK-SMART-WEARABLE",))

    payload = score_industry_chain(a, b, graph).to_dict()

    assert set(payload) == {"factor", "score", "level", "reason", "evidence"}
    assert payload["factor"] == "industry_chain"


def test_tax_stub_exposes_the_catalog(catalog):
    directory = LocalTaxDirectory(catalog)

    assert directory.chain_node_exists("CHN-IC-WAFER") is True
    assert directory.chain_node_exists("CHN-NOPE") is False
    assert directory.industry_meta("C3971")["broad_class"] == "39"
    assert directory.track_exists("TRK-SMART-WEARABLE") is True


def test_crm_stub_returns_member_profiles():
    directory = LocalCrmDirectory()

    member = directory.member("M-1001")
    assert member is not None
    assert member.chain_node == "CHN-BRAND"
    assert member.industry_code == "C3971"
    assert len(list(directory.members())) == 7


def test_stub_members_can_be_scored_directly():
    """The two S2 stubs plug into the factor without extra glue."""
    directory = LocalCrmDirectory()
    a = directory.member("M-1004")
    b = directory.member("M-1005")

    result = score_industry_chain(a, b, ChainGraph())

    assert result.score == 1.0
    assert result.level == "same_track"
