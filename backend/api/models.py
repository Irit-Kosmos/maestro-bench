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

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from core.model_params import dump_params, load_model_params
from db import SessionDep
from schemas.models import ModelCreate, ModelResponse, ModelUpdate
from tables import Model as ModelTable

router = APIRouter(tags=["models"])


def _drop_unsupported_temperature(model: ModelTable) -> None:
    """A model that takes no temperature keeps no default one."""
    if not model.supports_temperature:
        model.default_temperature = None


def _response(model: ModelTable) -> ModelResponse:
    return ModelResponse(
        id=int(model.id) if model.id is not None else 0,
        name=model.name,
        provider=model.provider,
        description=model.description,
        supports_temperature=model.supports_temperature,
        default_temperature=model.default_temperature,
        params=load_model_params(model.params),
        is_active=model.is_active,
        created_at=model.created_at,
    )


def _get(model_id: int, session: Session) -> ModelTable:
    model = session.get(ModelTable, model_id)
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    return model


def _save(model: ModelTable, session: Session) -> ModelResponse:
    session.add(model)
    session.commit()
    session.refresh(model)
    return _response(model)


@router.get("/models")
def list_models(session: SessionDep) -> list[ModelResponse]:
    return [_response(model) for model in session.exec(select(ModelTable)).all()]


@router.post("/models", status_code=201)
def create_model(model_data: ModelCreate, session: SessionDep) -> ModelResponse:
    model = ModelTable(
        **model_data.model_dump(exclude={"params"}),
        params=dump_params(model_data.params) or "[]",
    )
    _drop_unsupported_temperature(model)
    return _save(model, session)


@router.get("/models/{model_id}")
def get_model(model_id: int, session: SessionDep) -> ModelResponse:
    return _response(_get(model_id, session))


@router.put("/models/{model_id}")
def update_model(
    model_id: int, model_data: ModelUpdate, session: SessionDep
) -> ModelResponse:
    model = _get(model_id, session)
    changes = model_data.model_dump(exclude_unset=True, exclude={"params"})
    for field, value in changes.items():
        setattr(model, field, value)
    if model_data.params is not None:
        model.params = dump_params(model_data.params) or "[]"
    _drop_unsupported_temperature(model)
    return _save(model, session)


@router.delete("/models/{model_id}", status_code=204)
def delete_model(model_id: int, session: SessionDep) -> None:
    session.delete(_get(model_id, session))
    session.commit()


@router.patch("/models/{model_id}/toggle-status")
def toggle_model_status(model_id: int, session: SessionDep) -> ModelResponse:
    model = _get(model_id, session)
    model.is_active = not model.is_active
    return _save(model, session)
