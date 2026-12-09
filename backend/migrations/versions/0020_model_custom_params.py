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

"""model custom params

A model gets a list of custom parameters sent to its provider (reasoning_effort,
thinking…), which a step of an experiment may change, and its snapshot records
what was sent. They replace the model's context window, never sent anywhere,
and its default max tokens, which becomes a "max_tokens" parameter.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-08 16:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0020'
down_revision: str | None = '0019'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'model',
        sa.Column(
            'params',
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.execute(
        """
        UPDATE model
        SET params = jsonb_build_array(jsonb_build_object(
            'name', 'max_tokens', 'type', 'integer', 'value', default_max_tokens
        ))
        WHERE default_max_tokens IS NOT NULL
        """
    )
    op.drop_column('model', 'default_max_tokens')
    op.drop_column('model', 'max_tokens')

    op.add_column(
        'experimentagentconfig', sa.Column('params', postgresql.JSONB(), nullable=True)
    )
    op.add_column(
        'agentexecutionsnapshot',
        sa.Column('final_params', postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('agentexecutionsnapshot', 'final_params')
    op.drop_column('experimentagentconfig', 'params')

    op.add_column('model', sa.Column('max_tokens', sa.Integer(), nullable=True))
    op.add_column('model', sa.Column('default_max_tokens', sa.Integer(), nullable=True))
    # A "max_tokens" parameter goes back to being the default max tokens; the
    # other parameters are lost
    op.execute(
        """
        UPDATE model
        SET default_max_tokens = (param->>'value')::integer
        FROM model AS m
        CROSS JOIN LATERAL jsonb_array_elements(m.params) AS param
        WHERE m.id = model.id
          AND param->>'name' = 'max_tokens'
          AND param->>'type' = 'integer'
        """
    )
    op.drop_column('model', 'params')
