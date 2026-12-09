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
Request and response models for batches API
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, JsonValue, model_validator

from schemas.experiment_executions import LatestExecutionFigures
from schemas.experiments import MAX_SAMPLING_SEED, SamplingType
from schemas.people import PersonResponse

# A step's model, prompt version, temperature or custom parameter (named by the
# axis), or the experiment's dataset
VariableField = Literal[
    "model_id", "prompt_version_id", "temperature", "param", "dataset_id"
]


class VariationSpec(BaseModel):
    """One axis of a batch's grid: the field of a step and the values it takes."""

    # Step of the experiment, by key ("12", "12#2"…); an agent alone ("agent_id")
    # means its first step
    step_key: str | None = None
    agent_id: int | None = None
    field: VariableField
    # The custom parameter a "param" axis varies (see core.model_params)
    param: str | None = None
    # Ids, temperatures (None is the model's own default), or a parameter's
    # values, of any JSON type
    values: list[JsonValue] = Field(min_length=1)
    # Dataset axis only: for each dataset (by id), the columns that stand for the
    # base dataset's ones, as {base column: its column}. A base column left out
    # is read under its own name.
    column_maps: dict[int, dict[str, str]] | None = None

    @model_validator(mode="after")
    def _needs_a_step(self):
        if self.field == "dataset_id":
            return self
        if self.step_key is None and self.agent_id is None:
            raise ValueError("A variation needs a step_key")
        if (self.field == "param") != (self.param is not None):
            raise ValueError("A parameter is named by a variation of field 'param' only")
        return self


class BatchBaseConfig(BaseModel):
    """What every experiment of the batch shares (the same as an experiment's)."""

    dataset_id: int
    agent_configurations: dict = {}

    sampling_type: SamplingType | None = None
    sampling_size: int | None = None
    sampling_start_row: int | None = None
    sampling_end_row: int | None = None
    # Seed of the batch's random sample; drawn at random when left out
    sampling_seed: int | None = Field(default=None, ge=0, le=MAX_SAMPLING_SEED)
    # Columns of the dataset read under other names (see ExperimentCreate.column_map)
    column_map: dict[str, str] | None = None


class BatchCreate(BaseModel):
    name: str = Field(min_length=1)
    description: str | None = None
    # Experiment the batch is derived from; not part of the batch
    base_experiment_id: int | None = None
    config: BatchBaseConfig
    # Each axis includes the value of the base configuration: it is one of the runs
    variations: list[VariationSpec] = Field(min_length=1)
    # Leave out the run where every axis has its base value, when the base is an
    # experiment that already exists (base_experiment_id)
    skip_base_point: bool = False


class VariationValueResponse(BaseModel):
    value: JsonValue
    label: str
    # Dataset axis only: the columns of this dataset read under other names
    column_map: dict[str, str] | None = None


class VariationResponse(BaseModel):
    # "dataset" for the dataset axis, which has no agent
    step_key: str
    agent_id: int | None
    # The step's name: its agent's, then "name #2"…; "Dataset" for the dataset axis
    agent_name: str
    field: VariableField
    param: str | None = None
    values: list[VariationValueResponse]


class VariantCoordinate(BaseModel):
    """Where an experiment sits on one axis."""

    step_key: str
    agent_id: int | None
    field: VariableField
    param: str | None = None
    value: JsonValue
    label: str


class BatchExperimentResponse(LatestExecutionFigures):
    id: int
    name: str
    status: str
    coordinates: list[VariantCoordinate]
    created_at: datetime
    # Latest execution of the experiment
    execution_id: int | None = None
    execution_status: str | None = None
    # Latest execution that completed, which is not always the latest one
    last_completed_execution_id: int | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    row_count: int | None = None
    # Agents of the latest execution, in run order
    agent_names: list[str] = []


class BatchResponse(BaseModel):
    id: int
    name: str
    description: str | None
    created_at: datetime
    # None when nobody is known to have made it (made before authors were kept, or the account is gone)
    author: PersonResponse | None = None
    base_experiment_id: int | None
    base_experiment_name: str | None = None
    dataset_id: int | None = None
    dataset_name: str | None = None
    variations: list[VariationResponse]
    # pending, running, completed, partial (not all completed), failed or cancelled
    status: str
    counts: dict[str, int]
    # Executions of all the experiments. The tokens and cost add up the latest
    # execution of each, which are the ones the experiments table shows
    execution_count: int = 0
    # Status of the executions that are not the latest of their experiment,
    # from the newest to the oldest
    earlier_execution_statuses: list[str] = []
    total_tokens: int | None = None
    total_cost_usd: float | None = None
    experiments: list[BatchExperimentResponse]


class BatchCancelResponse(BaseModel):
    batch_id: int
    cancelled: int


class BatchRerunResponse(BaseModel):
    batch_id: int
    started: int
    skipped: int
