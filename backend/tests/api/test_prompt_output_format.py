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

"""What a prompt version asks its model to answer with."""

import pytest

from api import prompts
from tests.conftest import api_client

SCHEMA = {
    "type": "object",
    "properties": {"score": {"type": "integer"}, "comment": {"type": "string"}},
    "required": ["score"],
}


@pytest.fixture
def client(engine):
    return api_client(engine, prompts)


@pytest.fixture
def prompt_id(client):
    return client.post("/prompts", json={"name": "Grader"}).json()["id"]


def create(client, prompt_id, **fields):
    return client.post(
        f"/prompts/{prompt_id}/versions", json={"version": "1", **fields}
    )


def test_text_by_default(client, prompt_id):
    version = create(client, prompt_id).json()

    assert version["output_format"] == "text"
    assert version["output_schema"] is None


def test_a_schema_is_kept_as_written(client, prompt_id):
    version = create(client, prompt_id, output_format="schema", output_schema=SCHEMA)

    assert version.status_code == 201
    assert version.json()["output_schema"] == SCHEMA
    read = client.get(f"/prompt-versions/{version.json()['id']}").json()
    assert (read["output_format"], read["output_schema"]) == ("schema", SCHEMA)


def test_another_format_keeps_no_schema(client, prompt_id):
    version = create(client, prompt_id, output_format="json", output_schema=SCHEMA)

    assert version.json()["output_schema"] is None


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"output_format": "schema"}, "An output schema is needed"),
        (
            {"output_format": "schema", "output_schema": {"type": "array"}},
            "must describe an object",
        ),
        ({"output_format": "yaml"}, "Input should be"),
    ],
)
def test_an_invalid_one_is_refused(client, prompt_id, fields, message):
    response = create(client, prompt_id, **fields)

    assert response.status_code == 422
    assert message in str(response.json()["detail"])


class TestEdit:
    @pytest.fixture
    def version_id(self, client, prompt_id):
        return create(
            client, prompt_id, output_format="schema", output_schema=SCHEMA
        ).json()["id"]

    def edit(self, client, version_id, **fields):
        return client.put(f"/prompt-versions/{version_id}", json=fields)

    def test_other_fields_leave_it_alone(self, client, version_id):
        version = self.edit(client, version_id, notes="n").json()

        assert (version["output_format"], version["output_schema"]) == ("schema", SCHEMA)

    def test_a_new_schema_alone_is_checked_with_the_format(self, client, version_id):
        response = self.edit(client, version_id, output_schema={"type": "string"})

        assert response.status_code == 422
        assert "must describe an object" in response.json()["detail"]

    def test_back_to_text_drops_the_schema(self, client, version_id):
        version = self.edit(client, version_id, output_format="text").json()

        assert (version["output_format"], version["output_schema"]) == ("text", None)

    def test_to_schema_needs_one(self, client, prompt_id):
        version_id = create(client, prompt_id).json()["id"]

        response = self.edit(client, version_id, output_format="schema")

        assert response.status_code == 422
        assert response.json()["detail"] == "An output schema is needed"
