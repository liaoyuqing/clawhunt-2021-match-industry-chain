# clawhunt-2021-match-industry-chain

打分因子实现：会员空间匹配引擎的「行业赛道与产业链上下游」因子。

This repository delivers one factor of the member space match engine: it scores a
pair of member companies by business track and by supply chain position, stores
the upstream/downstream relations in a normalised table, and imports those
relations from CSV with per line validation.

## 交付范围

In scope:

- `industry_chain/factor.py` — the four scored levels plus the neutral branch
- `industry_chain/chain_graph.py` — directed graph and bidirectional path lookup
- `industry_chain/models.py` + `alembic/versions/20261118_0001_*.py` — `chain_relation`
- `industry_chain/importer.py` + `industry_chain/cli.py` — CSV import with line numbers
- `industry_chain/catalog.py`, `profiles.py`, `integrations.py` — S2-TAX / S2-CRM adapters
- `data/chain_relation_sample_20.csv` — 20 fictional smart hardware relations
- `tests/` — 63 tests, one file per acceptance criterion plus schema, HTTP and CLI; 58 of them run on the default SQLite setup, the remaining 5 exercise PostgreSQL specifics and are skipped unless `DATABASE_URL` points at PostgreSQL 16

Out of scope: the match engine itself, the S2-TAX and S2-CRM services, scoring
persistence, weight administration UI, and any other factor.

## 打分规则

| level | score | condition | level id |
| --- | --- | --- | --- |
| 1 | 1.0 | both members confirmed the same customer defined track | `same_track` |
| 2 | 0.8 | different tracks, chain nodes are upstream/downstream (either direction) | `chain_relation` |
| 3 | 0.6 | different tracks, no chain relation, same national industry broad class | `same_broad_class` |
| 4 | 0.3 | different tracks, no chain relation, same national industry section | `same_section` |
| - | 0.0 | nothing shared | `no_hit` |
| - | 0.5 | no dimension is comparable: for each of track, chain stage and industry code at least one side lacks it | `neutral_missing_industry` |

The highest matching level wins. Three dimensions can be compared: the customer
track, the chain stage and the national industry code. A dimension is
comparable only when both members carry it. When at least one dimension is
comparable the factor scores on the normal scale, even if nothing matches and
the result is a plain 0.0 with a reason. Only when no dimension is comparable at
all does the neutral branch fire, and it returns `reason = null` on purpose: no
explanation is produced for a comparison that could not be made. The neutral
evidence names the side that lacks data (`missing_member_id`) and lists the
missing dimensions per side (`missing_fields_a`, `missing_fields_b`).

Each scored result carries evidence: the matched track code or industry code,
the resolved chain path (`upstream_member_id`, `downstream_member_id`,
`upstream_node`, `downstream_node`, `path`, `path_text`, `hops`), the source
field names, and the `updated_at` timestamp of both members.

### 上下游是否只算一跳

不算只一跳，多跳也算。产业链关系按有向图传递：因子在两个方向上各做一次
广度优先搜索，默认最多 `max_chain_hops` 跳（默认 6，可通过 `FactorConfig`
覆盖）。直接相邻的一跳边与隔几个环节的多跳路径同样计 0.8，区别只体现在证据里：
`path` 给出完整环节序列，`hops` 给出跳数，验收方据此可判断两个会员相隔几层。
把 `max_chain_hops` 调大可以放宽搜索深度，调成 1 就退化为只认直接相邻的一跳边。

## 快速开始

    python -m venv .venv
    . .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    pytest

Offline runs use SQLite. Deployments set `DATABASE_URL` in the environment;
nothing is read from a file in the repository.

    DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<database>

Apply the migration (PostgreSQL 16 with pgvector is the target platform):

    DATABASE_URL=... alembic upgrade head

Optional environment overrides:

| variable | meaning |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL for the chain_relation store |
| `S2_TAX_CATALOG` | path to a larger S2-TAX catalog dump |
| `S2_CRM_MEMBERS` | path to a larger S2-CRM member dump |

## CSV 导入

    python -m industry_chain.cli import-chain \
        --csv data/chain_relation_sample_20.csv \
        --org-id 6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c \
        --site-id 0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d \
        --database-url sqlite+pysqlite:///./chain_relation_dev.sqlite3

Required columns are `upstream_node` and `downstream_node`; `note` and `source`
are optional. Every row is checked against the S2-TAX chain dictionary before
anything is written:

- an unknown chain node code is rejected as `unknown_code`
- a node that is both ends of the same row is rejected as `self_loop`
- an empty cell is rejected as `empty_field`
- the same pair twice, or a pair already stored for the org and site, is
  rejected as `duplicate_relation`

Rejections are printed with the physical line number of the file, so the header
is line 1 and the first data row is line 2. Nothing is written when a single row
fails, and the process exits with code 2. `--dry-run` validates only, `--json`
prints the report as JSON for scripts.

Exit codes: 0 stored (or dry run clean), 2 rejected, 1 internal error.

## 与 S2-TAX / S2-CRM 的对接点

`industry_chain/integrations.py` defines two protocols and two local
implementations:

- `TaxDirectory.chain_node_exists(code)` / `track_exists(code)` /
  `industry_meta(code)` — the S2-TAX side: chain node dictionary, confirmed
  business tracks, national industry codes with broad class and section.
- `CrmDirectory.member(member_id)` / `members()` — the S2-CRM side: the member
  record that owns the confirmed tags, exposed as `IndustryProfile`.

Replace `LocalTaxDirectory` and `LocalCrmDirectory` with HTTP clients that
implement the same methods and the factor, importer and CLI stay unchanged. The
bundled JSON files (`industry_chain/data/tax_catalog.json`,
`industry_chain/data/s2crm_members.json`) are read only snapshots used by tests
and offline runs; every code and every company in them is fictional.

The HTTP surface of the factor is a FastAPI app (`industry_chain/api.py`):

| method | path | purpose |
| --- | --- | --- |
| GET | `/healthz` | liveness |
| POST | `/internal/matching/industry-chain/score` | score a member pair |
| POST | `/internal/matching/chain-relations/import` | import CSV text, per line errors |
| GET | `/internal/matching/chain-relations/catalog` | list known chain nodes |

## 测试

    pytest -q

Test files map to the acceptance criteria:

| file | tests | covers |
| --- | --- | --- |
| `tests/test_ac1_rule_levels.py` | 7 | each of the four levels scores its configured value, highest wins |
| `tests/test_ac2_chain_direction.py` | 8 | relation recognised from both argument orders, evidence names upstream |
| `tests/test_ac3_csv_import_errors.py` | 7 | unknown code, self loop, blank, duplicate, all with line numbers |
| `tests/test_ac4_missing_industry.py` | 13 | neutral 0.5 only when no dimension is comparable, no degradation of 1.0/0.8/0.6/0.0 when one dimension is comparable |
| `tests/test_chain_relation_model.py` | 6 | schema columns, uuid key, check constraints, soft delete, tenant scope |
| `tests/test_api_surface.py` | 6 | FastAPI endpoints including per line import errors |
| `tests/test_importer_cli.py` | 4 | CLI exit codes, stderr line numbers, JSON output, dry run |
| `tests/test_evidence_contract.py` | 7 | evidence fields, S2 stubs, end to end scoring through the stubs |

## 目录结构

    industry_chain/
      api.py            FastAPI app
      catalog.py        S2-TAX catalog adapter
      chain_graph.py    directed graph, bidirectional lookup
      cli.py            import-chain command
      config.py         environment driven settings
      factor.py         the scoring factor
      importer.py       CSV validation and import
      integrations.py   S2-TAX / S2-CRM protocols and local stubs
      models.py         chain_relation table
      profiles.py       member industry profile value object
      data/             fictional S2-TAX and S2-CRM snapshots
    alembic/            migration creating chain_relation
    data/               sample CSV with 20 relations

All tables follow the platform conventions: uuid primary key, `org_id`,
`site_id`, `created_by`, `created_at`, `updated_at` and `deleted_at` soft delete.
Money, if it ever appears in this module, is stored in cents.
