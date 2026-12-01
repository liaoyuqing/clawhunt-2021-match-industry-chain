"""Industry track and supply chain factor for the member space match engine."""

from __future__ import annotations

from .chain_graph import ChainEdge, ChainGraph, ChainPath
from .factor import DEFAULT_CONFIG, FACTOR_NAME, FactorConfig, FactorResult, score_industry_chain
from .profiles import IndustryProfile

__all__ = [
    'ChainEdge',
    'ChainGraph',
    'ChainPath',
    'DEFAULT_CONFIG',
    'FACTOR_NAME',
    'FactorConfig',
    'FactorResult',
    'IndustryProfile',
    'score_industry_chain',
]
__version__ = '1.0.0'
