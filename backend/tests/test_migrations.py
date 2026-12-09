# MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
# Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
# Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The migrations build the schema the models describe, and can be undone."""

import json

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlmodel import create_engine

import workspace_files
from db import _ALEMBIC_INI
from tests.conftest import (
    _CONNECT_ARGS,
    _create_database_if_missing,
    _test_database_url,
)


@pytest.fixture
def migrated_connection():
    """A connection to a database of its own, emptied before and after the test."""
    url = _test_database_url()
    url = url.set(database=f"{url.database}_migrations")
    _create_database_if_missing(url)
    engine = create_engine(url, connect_args=_CONNECT_ARGS)
    with engine.connect() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        connection.commit()
        yield connection
        connection.rollback()
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        connection.commit()
    engine.dispose()


def _config(connection) -> Config:
    config = Config(str(_ALEMBIC_INI))
    config.attributes["connection"] = connection
    return config


def test_migrations_match_the_models(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "head")
    migrated_connection.commit()
    # Raises when the models describe something the migrations do not create
    command.check(config)


def test_migrations_can_be_undone(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "head")
    migrated_connection.commit()
    command.downgrade(config, "base")
    migrated_connection.commit()
    command.upgrade(config, "head")
    migrated_connection.commit()


def test_moments_do_not_move_when_they_gain_a_time_zone(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "0006")
    migrated_connection.commit()
    # The application always wrote UTC, in columns without a time zone
    migrated_connection.execute(
        text(
            "INSERT INTO workspace (slug, name, created_at, archived_at) "
            "VALUES ('w', 'W', '2026-01-02 03:04:05', '2026-02-03 04:05:06')"
        )
    )
    migrated_connection.commit()

    command.upgrade(config, "head")
    migrated_connection.commit()

    created, archived = migrated_connection.execute(
        text(
            "SELECT created_at = '2026-01-02 03:04:05+00', "
            "archived_at = '2026-02-03 04:05:06+00' FROM workspace WHERE slug = 'w'"
        )
    ).one()
    assert created and archived

    command.downgrade(config, "0006")
    migrated_connection.commit()
    created = migrated_connection.execute(
        text("SELECT created_at = '2026-01-02 03:04:05' FROM workspace WHERE slug = 'w'")
    ).scalar()
    assert created


def _insert_analysis(connection, config: str) -> None:
    connection.execute(
        text(
            "INSERT INTO analysis (name, config, runs, created_at, updated_at, workspace_id) "
            "VALUES ('a', :config, '[]', now(), now(), "
            "(SELECT id FROM workspace WHERE slug = 'default'))"
        ),
        {"config": config},
    )


def test_json_text_becomes_jsonb_without_losing_anything(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "0007")
    migrated_connection.commit()
    _insert_analysis(migrated_connection, '{"truth_column": "é",   "n": [1, 2]}')
    migrated_connection.execute(
        text(
            "INSERT INTO prompt (name, created_at, workspace_id) "
            "VALUES ('p', now(), (SELECT id FROM workspace WHERE slug = 'default'))"
        )
    )
    # One version with variables, one with a blank text, one without
    for version, variables in (("1", '["a"]'), ("2", "  "), ("3", None)):
        migrated_connection.execute(
            text(
                "INSERT INTO promptversion (prompt_id, version, variables, is_active, "
                "is_default, created_at, workspace_id) VALUES "
                "((SELECT id FROM prompt), :version, :variables, true, false, now(), "
                "(SELECT id FROM workspace WHERE slug = 'default'))"
            ),
            {"version": version, "variables": variables},
        )
    migrated_connection.commit()

    command.upgrade(config, "head")
    migrated_connection.commit()

    stored = migrated_connection.execute(
        text("SELECT config FROM analysis")
    ).scalar()
    assert stored == {"truth_column": "é", "n": [1, 2]}
    variables = dict(
        migrated_connection.execute(
            text("SELECT version, variables FROM promptversion")
        ).all()
    )
    assert variables == {"1": ["a"], "2": None, "3": None}

    command.downgrade(config, "0007")
    migrated_connection.commit()
    text_back = migrated_connection.execute(text("SELECT config FROM analysis")).scalar()
    assert json.loads(text_back) == {"truth_column": "é", "n": [1, 2]}


def test_the_migration_names_the_column_that_holds_invalid_json(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "0007")
    migrated_connection.commit()
    _insert_analysis(migrated_connection, "not json")
    migrated_connection.commit()

    with pytest.raises(RuntimeError, match=r"analysis\.config: 1 row"):
        command.upgrade(config, "head")


def test_a_link_used_before_links_became_reusable_stays_closed(migrated_connection):
    config = _config(migrated_connection)
    command.upgrade(config, "0011")
    migrated_connection.commit()
    for token_hash, used_at in (("used", "now()"), ("open", "NULL")):
        migrated_connection.execute(
            text(
                "INSERT INTO invitation (workspace_id, token_hash, role, created_at, "
                f"expires_at, used_at) VALUES ((SELECT id FROM workspace WHERE slug = 'default'), "
                f"'{token_hash}', 'editor', now(), now() + interval '1 day', {used_at})"
            )
        )
    migrated_connection.commit()

    command.upgrade(config, "head")
    migrated_connection.commit()

    rows = migrated_connection.execute(
        text("SELECT token_hash, uses, revoked_at IS NOT NULL FROM invitation")
    ).all()
    assert sorted(rows) == [("open", 0, False), ("used", 1, True)]


def test_executions_get_the_row_count_of_their_results_file(migrated_connection, data_dir):
    config = _config(migrated_connection)
    command.upgrade(config, "0021")
    migrated_connection.commit()
    workspace_id = migrated_connection.execute(
        text("SELECT id FROM workspace WHERE slug = 'default'")
    ).scalar()
    results = workspace_files.results_dir(workspace_id)
    results.mkdir(parents=True)
    (results / "summary.json").write_text(json.dumps({"summary": {"total_rows": 7}}))
    (results / "rows.json").write_text(json.dumps({"rows": [{}, {}, {}]}))
    (results / "broken.json").write_text("{not json")
    for statement in (
        "INSERT INTO dataset (name, created_at, workspace_id) VALUES ('d', now(), :w)",
        "INSERT INTO experiment (name, dataset_id, status, created_at, workspace_id) "
        "VALUES ('e', (SELECT id FROM dataset), 'completed', now(), :w)",
    ):
        migrated_connection.execute(text(statement), {"w": workspace_id})
    for path in ("summary.json", "rows.json", "broken.json", "missing.json", None):
        migrated_connection.execute(
            text(
                "INSERT INTO experimentexecution (experiment_id, started_at, status, "
                "rows_done, rows_failed, dataset_snapshot, results_file_path, workspace_id) "
                "VALUES ((SELECT id FROM experiment), now(), 'completed', 0, 0, '{}', "
                ":path, :w)"
            ),
            {"path": path, "w": workspace_id},
        )
    migrated_connection.commit()

    command.upgrade(config, "head")
    migrated_connection.commit()

    counts = dict(
        migrated_connection.execute(
            text("SELECT coalesce(results_file_path, '-'), row_count FROM experimentexecution")
        ).all()
    )
    assert counts == {
        "summary.json": 7,
        "rows.json": 3,
        "broken.json": None,
        "missing.json": None,
        "-": None,
    }
