"""Environment driven configuration for the industry chain factor."""

from __future__ import annotations

import os

DATABASE_URL_ENV = 'DATABASE_URL'
TAX_CATALOG_ENV = 'S2_TAX_CATALOG'
CRM_MEMBERS_ENV = 'S2_CRM_MEMBERS'

# Offline fallback only; deployments inject DATABASE_URL through the environment.
DEFAULT_DATABASE_URL = 'sqlite+pysqlite:///./chain_relation_dev.sqlite3'


def database_url() -> str:
    """Return the database URL. Credentials never live in the repository."""
    return os.environ.get(DATABASE_URL_ENV) or DEFAULT_DATABASE_URL


def tax_catalog_path() -> str | None:
    """Optional override that points the S2-TAX stub at a larger catalog dump."""
    return os.environ.get(TAX_CATALOG_ENV) or None


def crm_members_path() -> str | None:
    """Optional override that points the S2-CRM stub at a larger member dump."""
    return os.environ.get(CRM_MEMBERS_ENV) or None
