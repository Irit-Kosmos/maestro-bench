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

"""prompt output format

A prompt version says what its model answers with: text (as before), any JSON
object, or JSON that follows a schema. An execution keeps the response format it
sent, which each answer is checked against.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-08 22:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'promptversion',
        sa.Column(
            'output_format',
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=False,
            server_default='text',
        ),
    )
    op.add_column('promptversion', sa.Column('output_schema', JSONB(), nullable=True))
    op.create_check_constraint(
        'ck_promptversion_output_format',
        'promptversion',
        "output_format IN ('text', 'json', 'schema')",
    )
    op.add_column(
        'agentexecutionsnapshot',
        sa.Column('final_response_format', JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('agentexecutionsnapshot', 'final_response_format')
    op.drop_constraint('ck_promptversion_output_format', 'promptversion')
    op.drop_column('promptversion', 'output_schema')
    op.drop_column('promptversion', 'output_format')
