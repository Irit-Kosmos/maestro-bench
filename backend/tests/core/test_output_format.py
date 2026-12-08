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

import json

import pytest

from core.output_format import (
    check_output_schema,
    checked_output,
    output_error,
    response_format,
    schema_name,
    strict_schema,
)
from experiment_utils import _response_format_of
from tables import Prompt, PromptVersion

GRADE = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "description": "From 0 to 5"},
        "level": {"type": "string", "enum": ["A1", "B2"]},
        "comment": {"type": "string"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"word": {"type": "string"}, "fix": {"type": "string"}},
                "required": ["word"],
            },
        },
    },
    "required": ["score", "errors"],
}


class TestSchema:
    def test_an_object_schema_is_kept(self):
        assert check_output_schema(GRADE) == GRADE

    @pytest.mark.parametrize(
        ("schema", "message"),
        [
            ([], "must be a JSON object"),
            ({"type": "array"}, "must describe an object"),
            ({"type": "object", "properties": {"a": {"type": "word"}}}, "not valid at"),
        ],
    )
    def test_anything_else_is_refused(self, schema, message):
        with pytest.raises(ValueError, match=message):
            check_output_schema(schema)

    def test_only_the_schema_format_keeps_one(self):
        assert checked_output("json", GRADE) is None
        assert checked_output("schema", GRADE) == GRADE
        with pytest.raises(ValueError, match="An output schema is needed"):
            checked_output("schema", None)


class TestStrict:
    def test_every_property_is_required_and_no_other_allowed(self):
        strict = strict_schema(GRADE)

        assert strict["required"] == ["score", "level", "comment", "errors"]
        assert strict["additionalProperties"] is False

    def test_an_optional_property_takes_null(self):
        properties = strict_schema(GRADE)["properties"]

        assert properties["score"] == GRADE["properties"]["score"]
        assert properties["comment"] == {"type": ["string", "null"]}
        assert properties["level"] == {
            "type": ["string", "null"],
            "enum": ["A1", "B2", None],
        }

    def test_objects_in_lists_are_strict_too(self):
        item = strict_schema(GRADE)["properties"]["errors"]["items"]

        assert item["required"] == ["word", "fix"]
        assert item["additionalProperties"] is False
        assert item["properties"]["fix"] == {"type": ["string", "null"]}

    def test_a_schema_without_a_type_is_made_nullable_around_it(self):
        schema = {"type": "object", "properties": {"any": {"anyOf": [{"type": "string"}]}}}

        assert strict_schema(schema)["properties"]["any"] == {
            "anyOf": [{"anyOf": [{"type": "string"}]}, {"type": "null"}]
        }

    def test_the_schema_written_is_left_as_it_is(self):
        written = json.dumps(GRADE)
        strict_schema(GRADE)

        assert json.dumps(GRADE) == written


class TestResponseFormat:
    def test_text_sends_none(self):
        assert response_format("text", None, "Grader") is None

    def test_json_asks_for_any_object(self):
        assert response_format("json", None, "Grader") == {"type": "json_object"}

    def test_a_schema_is_sent_strict_under_the_prompt_s_name(self):
        sent = response_format("schema", GRADE, "Language grader (v2)")

        assert sent == {
            "type": "json_schema",
            "json_schema": {
                "name": "Language_grader_v2",
                "strict": True,
                "schema": strict_schema(GRADE),
            },
        }

    def test_a_name_with_nothing_the_provider_takes(self):
        assert schema_name("✓✓") == "output"

    def test_a_run_records_what_the_prompt_asks_for(self):
        version = PromptVersion(
            prompt_id=1,
            version="1",
            output_format="schema",
            output_schema=json.dumps(GRADE),
            prompt=Prompt(name="Grader"),
        )

        assert json.loads(_response_format_of(version)) == response_format(
            "schema", GRADE, "Grader"
        )
        assert _response_format_of(PromptVersion(prompt_id=1, version="1")) is None


class TestOutputError:
    SENT = response_format("schema", GRADE, "Grader")

    def test_text_is_never_checked(self):
        assert output_error(None, "anything") is None

    def test_an_answer_that_follows_the_schema(self):
        answer = {"score": 4, "level": None, "comment": None, "errors": []}

        assert output_error(self.SENT, json.dumps(answer)) is None

    def test_a_fenced_answer_is_read_like_a_run_reads_it(self):
        answer = {"score": 4, "level": "A1", "comment": "ok", "errors": []}

        assert output_error(self.SENT, f"```json\n{json.dumps(answer)}\n```") is None

    def test_says_where_an_answer_differs(self):
        answer = {
            "score": 4,
            "level": None,
            "comment": None,
            "errors": [{"word": 3, "fix": None}],
        }

        error = output_error(self.SENT, json.dumps(answer))

        assert error == (
            "The answer does not follow the schema at errors.0.word: "
            "must be of type string"
        )

    def test_rows_failing_alike_share_one_message(self):
        def answer(level):
            return json.dumps(
                {"score": 4, "level": level, "comment": None, "errors": []}
            )

        errors = {output_error(self.SENT, answer(level)) for level in ("C3", "Z9")}

        assert errors == {
            'The answer does not follow the schema at level: must be one of "A1", "B2", null'
        }

    def test_a_missing_property(self):
        error = output_error(self.SENT, json.dumps({"score": 4}))

        assert error is not None
        assert error.startswith("The answer does not follow the schema: ")

    def test_an_answer_that_is_not_json(self):
        assert output_error(self.SENT, "Score: 4") == "The answer is not JSON"
        assert output_error({"type": "json_object"}, "Score: 4") == (
            "The answer is not JSON"
        )

    def test_json_wants_an_object(self):
        assert output_error({"type": "json_object"}, "[1]") == (
            "The answer is not a JSON object"
        )
        assert output_error({"type": "json_object"}, '{"a": 1}') is None
