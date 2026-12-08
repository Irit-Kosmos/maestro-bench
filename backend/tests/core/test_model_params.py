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

"""Custom parameters of a model, and how a step changes them."""

import pytest

from core.model_params import (
    ModelParam,
    ParamsError,
    StepParam,
    check_param_value,
    check_step_params,
    param_type_of,
    resolve_params,
    with_param,
)


def param(name, value, type_=None):
    return ModelParam(name=name, type=type_ or param_type_of(value), value=value)


class TestTypes:
    @pytest.mark.parametrize(
        ("type_", "value"),
        [
            ("string", "high"),
            ("integer", 2048),
            ("number", 0.5),
            ("number", 1),
            ("boolean", False),
            ("json", {"type": "adaptive"}),
            ("json", ["\n\n", "END"]),
            ("json", "a string, where a field takes either"),
        ],
    )
    def test_a_value_of_its_type_is_taken(self, type_, value):
        assert ModelParam(name="p", type=type_, value=value).value == value

    @pytest.mark.parametrize(
        ("type_", "value"),
        [
            ("string", 3),
            ("integer", 1.5),
            ("integer", True),
            ("number", "0.5"),
            ("number", False),
            ("boolean", "true"),
        ],
    )
    def test_a_value_of_another_type_is_refused(self, type_, value):
        with pytest.raises(ValueError, match="'p' must be "):
            ModelParam(name="p", type=type_, value=value)

    @pytest.mark.parametrize("name", ["", "   ", "x" * 65])
    def test_a_name_must_be_given_and_short(self, name):
        with pytest.raises(ValueError):
            ModelParam(name=name, type="string", value="x")

    @pytest.mark.parametrize("name", ["top-k", "1st", " reasoning_effort "])
    def test_any_other_name_is_kept_as_typed(self, name):
        assert ModelParam(name=name, type="string", value="x").name == name.strip()

    def test_the_type_of_a_bare_value(self):
        assert [param_type_of(v) for v in ("a", 1, 1.5, True, {}, [], None)] == [
            "string",
            "integer",
            "number",
            "boolean",
            "json",
            "json",
            "json",
        ]


class TestStepParams:
    def test_names_are_set_once(self):
        with pytest.raises(ParamsError, match="'top_k' is set more than once"):
            check_step_params(
                [
                    {"name": "top_k", "type": "integer", "value": 1},
                    {"name": "top_k", "type": "integer", "value": 2},
                ]
            )

    @pytest.mark.parametrize("name", ["temperature", "api_base", "stream"])
    def test_reserved_names_are_refused(self, name):
        with pytest.raises(ParamsError, match=f"'{name}' cannot be set"):
            check_step_params([{"name": name, "type": "string", "value": "x"}])

    def test_none_given_is_none(self):
        assert check_step_params(None) == []


class TestResolve:
    def test_a_step_changes_adds_and_leaves_out_its_model_s_parameters(self):
        model = [param("reasoning_effort", "low"), param("max_tokens", 1000)]
        step = [
            StepParam(name="reasoning_effort", type="string", value="high"),
            StepParam(name="top_k", type="integer", value=5),
            StepParam(name="max_tokens", type="json", value=None, sent=False),
        ]

        assert resolve_params(model, step) == {"reasoning_effort": "high", "top_k": 5}

    def test_without_changes_the_model_s_are_sent(self):
        assert resolve_params([param("verbosity", "low")], []) == {"verbosity": "low"}

    def test_a_batch_sets_a_value_over_the_step_s(self):
        step = [StepParam(name="top_k", type="json", value=None, sent=False)]

        assert with_param(step, "top_k", 3) == [
            StepParam(name="top_k", type="integer", value=3)
        ]


class TestBatchValue:
    def test_any_json_value_is_taken(self):
        check_param_value("thinking", {"type": "enabled", "budget_tokens": 2048})

    def test_a_value_is_needed(self):
        with pytest.raises(ParamsError, match="needs a value"):
            check_param_value("top_k", None)

    def test_a_reserved_name_is_refused(self):
        with pytest.raises(ParamsError, match="cannot be set"):
            check_param_value("api_key", "sk-…")
