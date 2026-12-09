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

"""
What a prompt asks its model to answer with, and the check of what it answered.

A prompt version answers with text (the default), with any JSON object, or with JSON
that follows a schema. The schema is written as a plain JSON Schema, where a property
left out of "required" is optional. Providers that enforce a schema ("strict" mode)
want every property required and no other one: the schema sent is rewritten so, an
optional property taking null instead of being left out.

The answer is checked against what was sent: one that is not JSON, or does not follow
the schema, fails its row, the answer kept to see why.
"""

import json
import re
from typing import Any, Literal

from jsonschema import Draft202012Validator, SchemaError
from jsonschema.exceptions import ValidationError, best_match
from pydantic import JsonValue

from core.json_output import strip_markdown_fences

OutputFormat = Literal["text", "json", "schema"]

# Where a JSON Schema nests other schemas that hold properties of their own
_NESTED_ONE = ("items", "additionalProperties")
_NESTED_MANY = ("anyOf", "oneOf", "allOf", "prefixItems")
_NESTED_BY_NAME = ("properties", "$defs", "definitions")


def check_output_schema(schema: Any) -> dict[str, JsonValue]:
    """A schema a model can answer with: valid JSON Schema, of an object."""
    if not isinstance(schema, dict):
        raise ValueError("The schema must be a JSON object")
    if schema.get("type") != "object":
        raise ValueError('The schema must describe an object ("type": "object")')
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as e:
        where = "/".join(str(p) for p in e.path)
        raise ValueError(
            f"The schema is not valid{f' at {where}' if where else ''}: {e.message}"
        ) from e
    return schema


def checked_output(
    output_format: str, schema: Any
) -> dict[str, JsonValue] | None:
    """The schema a version keeps for its output format: one for "schema", else none."""
    if output_format != "schema":
        return None
    if schema is None:
        raise ValueError("An output schema is needed")
    return check_output_schema(schema)


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    """The same schema, that also takes null."""
    kind = schema.get("type")
    if isinstance(kind, str) and kind != "null":
        nullable = {**schema, "type": [kind, "null"]}
        if "enum" in nullable and None not in nullable["enum"]:
            nullable["enum"] = [*nullable["enum"], None]
        return nullable
    if isinstance(kind, list):
        return schema if "null" in kind else {**schema, "type": [*kind, "null"]}
    return {"anyOf": [schema, {"type": "null"}]}


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """
    The schema as strict mode wants it: every property of an object required and no
    other one allowed. A property that was optional takes null instead.
    """
    strict = dict(schema)
    for key in _NESTED_ONE:
        if isinstance(strict.get(key), dict):
            strict[key] = strict_schema(strict[key])
    for key in _NESTED_MANY:
        if isinstance(strict.get(key), list):
            strict[key] = [
                strict_schema(s) if isinstance(s, dict) else s for s in strict[key]
            ]
    for key in _NESTED_BY_NAME:
        if isinstance(strict.get(key), dict):
            strict[key] = {
                name: strict_schema(s) if isinstance(s, dict) else s
                for name, s in strict[key].items()
            }

    properties = strict.get("properties")
    if strict.get("type") == "object" or isinstance(properties, dict):
        properties = properties if isinstance(properties, dict) else {}
        required = set(schema.get("required") or [])
        strict["properties"] = {
            name: s if name in required or not isinstance(s, dict) else _nullable(s)
            for name, s in properties.items()
        }
        strict["required"] = list(properties)
        strict["additionalProperties"] = False
    return strict


def schema_name(prompt_name: str) -> str:
    """The schema's name for the provider: the prompt's, in the characters it takes."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", prompt_name).strip("_")[:64] or "output"


def response_format(
    output_format: str, schema: dict[str, Any] | None, prompt_name: str
) -> dict[str, Any] | None:
    """What is sent to the provider for this output format (None: text, nothing)."""
    if output_format == "json":
        return {"type": "json_object"}
    if output_format == "schema" and schema is not None:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name(prompt_name),
                "strict": True,
                "schema": strict_schema(schema),
            },
        }
    return None


def _reason(error: ValidationError) -> str:
    """What the schema wants there, never the answer's value: rows failing for the
    same reason share one message, and are grouped under it."""
    expected = error.validator_value
    match error.validator:
        case "type":
            kinds = expected if isinstance(expected, list) else [expected]
            return f"must be of type {' or '.join(map(str, kinds))}"
        case "enum":
            return "must be one of " + ", ".join(json.dumps(v) for v in expected)
        case "required" | "additionalProperties":
            # Name the property, not a value
            return error.message
        case _:
            return f"must satisfy {error.validator} {json.dumps(expected)}"


def _path(error_path) -> str:
    """Where in the answer: a dotted path, list items by index ("items.0.score")."""
    return ".".join(str(p) for p in error_path)


def output_error(sent: dict[str, Any] | None, output: str) -> str | None:
    """Why an answer does not fit the response format it was asked for (None: it does)."""
    if not sent:
        return None
    try:
        value = json.loads(strip_markdown_fences(output))
    except ValueError:
        return "The answer is not JSON"
    if sent.get("type") == "json_object":
        return None if isinstance(value, dict) else "The answer is not a JSON object"
    schema = (sent.get("json_schema") or {}).get("schema")
    if not isinstance(schema, dict):
        return None
    error = best_match(Draft202012Validator(schema).iter_errors(value))
    if error is None:
        return None
    where = _path(error.absolute_path)
    return (
        f"The answer does not follow the schema{f' at {where}' if where else ''}: "
        f"{_reason(error)}"
    )
