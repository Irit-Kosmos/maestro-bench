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

"""execution row count

Lists of experiments, batches and executions show how many rows each execution
processed. That number was read from the execution's results file on every
request; it is now stored on the execution when the file is written. Existing
executions get it from their file, read once here; a file that is missing or
cannot be read leaves it empty.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-08 23:00:00.000000
"""
import json
import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from analysis import row_count
from workspace_files import confine, results_dir

revision: str = '0022'
down_revision: str | None = '0021'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

logger = logging.getLogger(__name__)


def _file_row_count(workspace_id: int, stored_path: str) -> int | None:
    try:
        path = confine(results_dir(workspace_id), stored_path)
        with open(path) as f:
            return row_count(json.load(f))
    except (OSError, TypeError, ValueError) as e:
        logger.warning("Row count of %s left empty: %s", stored_path, e)
        return None


def upgrade() -> None:
    op.add_column(
        'experimentexecution', sa.Column('row_count', sa.Integer(), nullable=True)
    )

    executions = sa.table(
        'experimentexecution',
        sa.column('id', sa.Integer()),
        sa.column('workspace_id', sa.Integer()),
        sa.column('results_file_path', sa.String()),
        sa.column('row_count', sa.Integer()),
    )
    connection = op.get_bind()
    stored = connection.execute(
        sa.select(
            executions.c.id, executions.c.workspace_id, executions.c.results_file_path
        ).where(executions.c.results_file_path.is_not(None))
    ).all()
    for execution_id, workspace_id, stored_path in stored:
        count = _file_row_count(workspace_id, stored_path)
        if count is not None:
            connection.execute(
                executions.update()
                .where(executions.c.id == execution_id)
                .values(row_count=count)
            )


def downgrade() -> None:
    op.drop_column('experimentexecution', 'row_count')
