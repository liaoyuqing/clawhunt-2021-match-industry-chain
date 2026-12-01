"""End to end tests for the import-chain command line."""

from __future__ import annotations

import json

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from industry_chain.cli import main
from industry_chain.models import ChainRelation

ORG = "6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c"
SITE = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


def _db_url(tmp_path) -> str:
    return "sqlite+pysqlite:///" + str(tmp_path / "cli_check.sqlite3")


def _rows(tmp_path) -> int:
    engine = create_engine(_db_url(tmp_path), future=True)
    factory = sessionmaker(bind=engine, future=True)
    with factory() as session:
        return session.execute(select(func.count()).select_from(ChainRelation)).scalar_one()


def test_cli_imports_the_bundled_sample(tmp_path, capsys, sample_rows):
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(
        "upstream_node,downstream_node,note\n"
        + "".join(f"{r['upstream_node']},{r['downstream_node']},sample\n" for r in sample_rows),
        encoding="utf-8",
    )

    code = main(
        [
            "import-chain",
            "--csv",
            str(csv_path),
            "--org-id",
            ORG,
            "--site-id",
            SITE,
            "--database-url",
            _db_url(tmp_path),
        ]
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "ok: 20 row(s) imported" in out
    assert _rows(tmp_path) == 20


def test_cli_reports_line_numbers_and_exit_code_2(tmp_path, capsys):
    csv_path = tmp_path / "broken.csv"
    csv_path.write_text(
        "upstream_node,downstream_node\n"
        "CHN-SMT,CHN-ASSEMBLY\n"
        "CHN-SMT,CHN-UNKNOWN\n",
        encoding="utf-8",
    )

    code = main(
        [
            "import-chain",
            "--csv",
            str(csv_path),
            "--org-id",
            ORG,
            "--site-id",
            SITE,
            "--database-url",
            _db_url(tmp_path),
        ]
    )

    err = capsys.readouterr().err
    assert code == 2
    assert "line 3" in err
    assert "CHN-UNKNOWN" in err
    assert _rows(tmp_path) == 0


def test_cli_json_output_is_machine_readable(tmp_path, capsys):
    csv_path = tmp_path / "broken.csv"
    csv_path.write_text("upstream_node,downstream_node\nCHN-SMT,CHN-NOPE\n", encoding="utf-8")

    code = main(
        [
            "import-chain",
            "--csv",
            str(csv_path),
            "--org-id",
            ORG,
            "--site-id",
            SITE,
            "--database-url",
            _db_url(tmp_path),
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 2
    assert payload["issues"][0]["line"] == 2
    assert payload["issues"][0]["code"] == "unknown_code"


def test_cli_dry_run_writes_nothing(tmp_path, capsys):
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(
        "upstream_node,downstream_node\nCHN-SMT,CHN-ASSEMBLY\n", encoding="utf-8"
    )

    code = main(
        [
            "import-chain",
            "--csv",
            str(csv_path),
            "--org-id",
            ORG,
            "--site-id",
            SITE,
            "--dry-run",
        ]
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "dry run" in out
    assert not (tmp_path / "cli_check.sqlite3").exists()
