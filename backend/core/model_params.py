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
Custom parameters of a model: what is sent to its provider besides the prompt.

A model carries a list of named, typed values (``reasoning_effort = "high"``,
``thinking = {"type": "adaptive"}``…), sent as they are in the provider's
request. A step of an experiment may give a parameter another value, add one,
or not send one of its model's; a batch may vary one. What a step finally sends
is ``resolve_params`` of the two.
"""

from __future__ import annotations

import json
import math
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    JsonValue,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

ParamType = Literal["string", "integer", "number", "boolean", "json"]

# Names the application sets itself, or that would change where a request goes
# or who pays for it: never taken from a model or a step. "temperature" and
# "response_format" have settings of their own (the model's temperature, the
# prompt's output format).
RESERVED_PARAM_NAMES = frozenset(
    {
        "model",
        "messages",
        "stream",
        "temperature",
        "response_format",
        # Where the request goes and with which key
        "api_key",
        "api_base",
        "base_url",
        "api_version",
        "custom_llm_provider",
        "organization",
        "extra_headers",
        "headers",
        # LiteLLM's own behaviour
        "mock_response",
        "num_retries",
        "timeout",
        "callbacks",
        "allowed_openai_params",
        "drop_params",
    }
)

# Any name, spelled as the provider spells it: a wrong one shows in the run's result.
ParamName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]


def param_type_of(value: JsonValue) -> ParamType:
    """The type a value has on its own, for a value given without one (a batch's)."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "json"


_EXPECTED: dict[ParamType, str] = {
    "string": "a string",
    "integer": "an integer",
    "number": "a number",
    "boolean": "true or false",
    "json": "JSON",
}


def _fits(param_type: ParamType, value: JsonValue) -> bool:
    match param_type:
        case "string":
            return isinstance(value, str)
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "number":
            return (
                isinstance(value, int | float)
                and not isinstance(value, bool)
                and math.isfinite(value)
            )
        case "boolean":
            return isinstance(value, bool)
        case "json":
            return True


class ModelParam(BaseModel):
    """A parameter sent to the model's provider."""

    name: ParamName
    type: ParamType
    # Any JSON for "json": an object, an array, or a value of a field that takes
    # several kinds (OpenAI's "stop" is a string or an array)
    value: JsonValue

    @model_validator(mode="after")
    def _value_fits_type(self) -> ModelParam:
        if not _fits(self.type, self.value):
            raise ValueError(f"'{self.name}' must be {_EXPECTED[self.type]}")
        return self


class StepParam(ModelParam):
    """A step's own choice for a parameter: another value, or not sending it.

    When ``sent`` is false the model's value is left out of the request, and
    ``type`` and ``value`` say nothing.
    """

    sent: bool = True


def _distinct_allowed_names[P: ModelParam](params: list[P]) -> list[P]:
    names = [p.name for p in params]
    if duplicate := next((n for n in names if names.count(n) > 1), None):
        raise ValueError(f"'{duplicate}' is set more than once")
    if reserved := next((n for n in names if n in RESERVED_PARAM_NAMES), None):
        raise ValueError(f"'{reserved}' cannot be set as a parameter")
    return params


# What a model or a step may be given: names that are distinct and not reserved
ModelParams = Annotated[list[ModelParam], AfterValidator(_distinct_allowed_names)]
StepParams = Annotated[list[StepParam], AfterValidator(_distinct_allowed_names)]

_step_params = TypeAdapter(StepParams)
# Stored parameters were checked when written: they are read as they are, even
# a name reserved since (call_llm refuses to send one)
_stored_model_params = TypeAdapter(list[ModelParam])
_stored_step_params = TypeAdapter(list[StepParam])


class ParamsError(ValueError):
    """Parameters that a model or a step cannot be given."""


def _first_error(error: ValidationError) -> str:
    message = error.errors()[0]["msg"]
    return message.removeprefix("Value error, ")


def check_step_params(raw: object) -> list[StepParam]:
    """A step's parameters as a request gives them; raises ParamsError."""
    try:
        return _step_params.validate_python(raw or [])
    except ValidationError as e:
        raise ParamsError(_first_error(e)) from e


def check_param_value(name: str, value: JsonValue) -> None:
    """A value a batch gives a parameter; raises ParamsError."""
    if value is None:
        raise ParamsError(f"'{name}' needs a value")
    try:
        _step_params.validate_python(
            [{"name": name, "type": param_type_of(value), "value": value}]
        )
    except ValidationError as e:
        raise ParamsError(_first_error(e)) from e


def load_model_params(raw: str | None) -> list[ModelParam]:
    """A model's stored parameters."""
    return _stored_model_params.validate_json(raw) if raw else []


def load_step_params(raw: str | None) -> list[StepParam]:
    """A step's stored parameters."""
    return _stored_step_params.validate_json(raw) if raw else []


def dump_params(params: list[ModelParam] | list[StepParam]) -> str | None:
    """Parameters as stored: None when there are none."""
    if not params:
        return None
    return json.dumps([p.model_dump() for p in params])


def resolve_params(
    model_params: list[ModelParam], step_params: list[StepParam]
) -> dict[str, JsonValue]:
    """What a step sends: its model's parameters, as the step changes them."""
    values = {p.name: p.value for p in model_params}
    for param in step_params:
        if param.sent:
            values[param.name] = param.value
        else:
            values.pop(param.name, None)
    return values


def with_param(step_params: list[StepParam], name: str, value: JsonValue) -> list[StepParam]:
    """A step's parameters, with one set to a value (how a batch varies it)."""
    return [p for p in step_params if p.name != name] + [
        StepParam(name=name, type=param_type_of(value), value=value)
    ]
