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
Pure helpers for batches: expanding variations into grid points, checking that
a prompt can replace another, and labelling the resulting experiments.

A *variation* is one axis of the grid: ``{"step_key", "agent_id", "field",
"values"}``, where the step is one run of an agent in the experiment (see
core.steps). A batch's experiments are the cartesian product of its axes; each
experiment sits at one *point* ``{step_key: {field: value}}``.

The dataset is the one axis that is not a step's: it sits under the key
``"dataset"`` (``{"dataset": {"dataset_id": 7}}``), and comes with, for each
dataset, the columns that stand for the base dataset's (``column_maps``).

A custom parameter of a step's model (see core.model_params) is varied by an
axis of field ``"param"`` that names it (``"param": "reasoning_effort"``). In a
point it sits under ``"param:<name>"``, so that a step can vary several.
"""

import itertools
import json
import math
from typing import Any

from core.model_params import ParamsError, check_param_value
from core.steps import agent_id_of

# Fields of an agent's experiment configuration that a batch may vary
VARIABLE_FIELDS = ("model_id", "prompt_version_id", "temperature")
ID_FIELDS = ("model_id", "prompt_version_id")

# A custom parameter of the step's model, named by the axis
PARAM_FIELD = "param"
_PARAM_PREFIX = f"{PARAM_FIELD}:"

# The dataset axis: the experiment's dataset, not a field of one of its steps
DATASET_AXIS = "dataset"
DATASET_FIELD = "dataset_id"

# Safety net against a typo turning into hundreds of paid runs
MAX_BATCH_EXPERIMENTS = 50

Point = dict[str, dict[str, Any]]


class VariationError(ValueError):
    """The requested variations cannot be turned into a batch."""


def is_dataset_axis(variation: dict) -> bool:
    return variation["field"] == DATASET_FIELD


def point_field(variation: dict) -> str:
    """Key of an axis's value in a point: its field, "param:<name>" for a parameter."""
    if variation["field"] == PARAM_FIELD:
        return f"{_PARAM_PREFIX}{variation['param']}"
    return variation["field"]


def param_of(field: str) -> str | None:
    """The parameter a point's field sets, if it is one."""
    return field.removeprefix(_PARAM_PREFIX) if field.startswith(_PARAM_PREFIX) else None


def variation_step(variation: dict) -> str:
    """Step an axis varies. Axes stored before agents could repeat name an agent only."""
    if is_dataset_axis(variation):
        return DATASET_AXIS
    return str(variation.get("step_key") or variation["agent_id"])


def _normalize_column_maps(raw: dict | None, dataset_ids: list) -> dict[str, dict[str, str]]:
    """Each dataset's columns that differ from the base dataset's: {base column: its column}.

    A column kept under its own name is left out, unless another base column takes
    it too: it would otherwise be read under that other name only (see
    dataset_utils.apply_column_map).
    """
    maps: dict[str, dict[str, str]] = {}
    for dataset_id, columns in (raw or {}).items():
        if int(dataset_id) not in dataset_ids:
            continue
        picked = {str(base): str(column) for base, column in (columns or {}).items() if column}
        taken = {column for base, column in picked.items() if column != base}
        renamed = {
            base: column
            for base, column in picked.items()
            if column != base or column in taken
        }
        if renamed:
            maps[str(int(dataset_id))] = renamed
    return maps


def _normalize_dataset_axis(variation: dict) -> dict:
    values = list(dict.fromkeys(variation["values"]))
    if not values or any(v is None or isinstance(v, bool) or int(v) != v for v in values):
        raise VariationError("Variation of the dataset needs dataset ids")
    values = [int(v) for v in values]
    return {
        "step_key": DATASET_AXIS,
        "field": DATASET_FIELD,
        "values": values,
        "column_maps": _normalize_column_maps(variation.get("column_maps"), values),
    }


def column_map_of(variation: dict, dataset_id: int) -> dict[str, str]:
    """Columns of a dataset of the axis that stand for the base dataset's ones."""
    return dict((variation.get("column_maps") or {}).get(str(dataset_id), {}))


def normalize_variations(variations: list[dict]) -> list[dict]:
    """Validate the axes and drop duplicate values (keeping the order)."""
    if not variations:
        raise VariationError("A batch needs at least one variation")

    seen: set[tuple[str, str]] = set()
    normalized = []
    for variation in variations:
        if is_dataset_axis(variation):
            if (DATASET_AXIS, DATASET_FIELD) in seen:
                raise VariationError("The dataset is varied more than once")
            seen.add((DATASET_AXIS, DATASET_FIELD))
            normalized.append(_normalize_dataset_axis(variation))
            continue
        step, field = variation_step(variation), variation["field"]
        try:
            agent_id_of(step)
        except ValueError as e:
            raise VariationError(str(e)) from e
        if field not in (*VARIABLE_FIELDS, PARAM_FIELD):
            raise VariationError(f"Field '{field}' cannot be varied")
        param = (variation.get("param") or "").strip() if field == PARAM_FIELD else None
        if field == PARAM_FIELD and not param:
            raise VariationError("Variation of a parameter needs its name")
        axis = point_field({"field": field, "param": param})
        if (step, axis) in seen:
            raise VariationError(f"Step {step} varies '{param or field}' more than once")
        seen.add((step, axis))

        values = _distinct(variation["values"])
        if not values:
            raise VariationError(f"Variation of '{param or field}' has no values")
        _check_values(field, param, values)
        normalized.append(
            {
                "step_key": step,
                "agent_id": agent_id_of(step),
                "field": field,
                **({"param": param} if param else {}),
                "values": values,
            }
        )
    # The dataset first: it varies slowest, so the experiments of a dataset sit
    # together, and it leads their names
    normalized.sort(key=lambda v: not is_dataset_axis(v))
    return normalized


def _distinct(values: list) -> list:
    """Values without repeats, in order; a parameter's may be objects or arrays.

    1 and 1.0, or 1 and True, are told apart: as parameters they differ.
    """
    seen: set[str] = set()
    kept = []
    for value in values:
        key = json.dumps([type(value).__name__, value], sort_keys=True)
        if key not in seen:
            seen.add(key)
            kept.append(value)
    return kept


def _is_temperature(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _check_values(field: str, param: str | None, values: list) -> None:
    if param is not None:
        for value in values:
            try:
                check_param_value(param, value)
            except ParamsError as e:
                raise VariationError(str(e)) from e
    elif field == "temperature":
        # None is the model's own default temperature
        if not all(v is None or _is_temperature(v) for v in values):
            raise VariationError("Temperature values must be numbers >= 0")
    elif None in values:
        raise VariationError(f"Variation of '{field}' needs a value")
    elif field in ID_FIELDS and not all(
        isinstance(v, int) and not isinstance(v, bool) for v in values
    ):
        raise VariationError(f"Variation of '{field}' needs ids")


def count_points(variations: list[dict]) -> int:
    return math.prod(len(v["values"]) for v in variations)


def is_base_point(point: Point, base_values: dict[tuple[str, str], Any]) -> bool:
    """Whether the point takes, on every axis, the value of the base configuration."""
    return all(
        fields[field] == base_values[(step, field)]
        for step, fields in point.items()
        for field in fields
    )


def expand_variations(variations: list[dict]) -> list[Point]:
    """Cartesian product of the axes, first axis varying slowest."""
    points: list[Point] = []
    for combo in itertools.product(*(v["values"] for v in variations)):
        point: Point = {}
        for variation, value in zip(variations, combo, strict=True):
            point.setdefault(variation_step(variation), {})[point_field(variation)] = value
        points.append(point)
    return points


def serialize_point(point: Point) -> str:
    return json.dumps(point)


def parse_point(raw: str | None) -> Point:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return {str(step): fields for step, fields in data.items()}


def prompt_variable_names(raw: str | None) -> set[str]:
    """Variable names of a prompt version ("variables" is a JSON list or object)."""
    if not raw:
        return set()
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return set()
    if isinstance(parsed, list):
        return {str(name) for name in parsed}
    if isinstance(parsed, dict):
        return set(parsed)
    return set()


def mapped_variable_names(input_mappings: list[dict] | None) -> set[str] | None:
    """Variables an agent's mappings feed, or None when it has no mappings.

    Without mappings the orchestrator hands the agent the whole row plus every
    previous output, so any prompt can run.
    """
    if not input_mappings:
        return None
    return {
        m["variable"] for m in input_mappings if m.get("variable") and m.get("source")
    }


def unmapped_variables(
    prompt_variables: set[str], input_mappings: list[dict] | None
) -> set[str]:
    """Variables of a prompt that the agent's mappings do not provide."""
    mapped = mapped_variable_names(input_mappings)
    return set() if mapped is None else prompt_variables - mapped


def format_param(name: str, value: Any) -> str:
    """Label of a parameter's value: "reasoning_effort=high"."""
    shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return f"{name}={shown}"


def format_temperature(value: float | None, *, supported: bool = True) -> str:
    """Label of a temperature; "no T" when the model takes none (it is ignored)."""
    if not supported:
        return "no T"
    return "default T" if value is None else f"T={value:g}"


def variant_label(parts: list[str]) -> str:
    return " · ".join(parts)


def batch_status(statuses: list[str]) -> str:
    """Overall status of a batch from the statuses of its experiments."""
    if not statuses:
        return "pending"
    if any(s == "running" for s in statuses):
        return "running"
    if any(s in ("pending", "queued") for s in statuses):
        return "pending"
    if all(s == "completed" for s in statuses):
        return "completed"
    if any(s == "completed" for s in statuses):
        return "partial"
    if any(s == "failed" for s in statuses):
        return "failed"
    return "cancelled"
