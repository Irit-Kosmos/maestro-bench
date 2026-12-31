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

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import uvicorn
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.datastructures import Headers
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import Receive, Scope, Send

import async_jobs
import config
import credentials
from api import admin as admin_api
from api import (
    agents,
    aggregators,
    analyses,
    batches,
    dashboard,
    datasets,
    downloads,
    events,
    experiment_executions,
    experiments,
    models,
    notes,
    prompts,
    providers,
    setup,
    shared,
    shares,
    studies,
    tags,
)
from api import auth as auth_api
from api import invitations as invitations_api
from api import workspaces as workspaces_api
from auth.policy import validate_config
from auth.providers import setup_providers
from auth.workspaces import scope_to_workspace
from config import API_HOST, API_PORT, CORS_ORIGINS
from db import SessionDep, init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

API_VERSION = "2.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: check the auth settings and migrate the DB on startup."""
    validate_config([p.name for p in setup_providers()])
    credentials.check_config()
    init_db()
    logger.info("Database schema is up to date")
    if interrupted := async_jobs.reap_interrupted_runs():
        logger.warning("Marked %d experiment(s) left running as interrupted", interrupted)
    logger.info("MAESTRO-bench API started")
    yield


app = FastAPI(
    title="MAESTRO-bench API",
    description="Experiment benchmarking platform for multi-agent LLM pipelines",
    version=API_VERSION,
    lifespan=lifespan,
)

# Only holds the OAuth state for the few minutes of a sign-in
app.add_middleware(
    SessionMiddleware,
    secret_key=config.SECRET_KEY,
    session_cookie=f"{config.SESSION_COOKIE_NAME}_oauth",
    max_age=600,
    same_site="lax",
    https_only=config.COOKIE_SECURE,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    # What the interface uses, and nothing else
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Accept", "Content-Type", "Last-Event-ID", "X-CSRF-Token"],
    # What a download says about itself: its name, and the experiments it left out
    expose_headers=["Content-Disposition", "X-Skipped-Experiments"],
)

app.include_router(auth_api.router)
app.include_router(workspaces_api.router)
app.include_router(invitations_api.router)
# What instance administrators can see (declared in admin/fields.py), outside any workspace
app.include_router(admin_api.router)

# What a workspace holds lives under /workspaces/{slug}: the user must belong to it,
# with the role the route needs, and the request's database session only sees it
WORKSPACE_ROUTERS = [
    datasets,
    experiments,
    agents,
    aggregators,
    experiment_executions,
    prompts,
    models,
    providers,
    analyses,
    tags,
    studies,
    notes,
    batches,
    downloads,
    dashboard,
    events,
    setup,
    shares,
]
for module in WORKSPACE_ROUTERS:
    app.include_router(
        module.router,
        prefix="/workspaces/{slug}",
        dependencies=[Depends(scope_to_workspace)],
    )


# What a public link opens: no sign-in, and nothing of the workspace but what the link reaches
app.include_router(shared.router)
app.middleware("http")(shared.public_headers)


class _GZipButStreams(GZipMiddleware):
    """
    Compress responses, except the live event stream.

    Starlette does not compress a text/event-stream response, but it still holds
    its headers back until the first event: a stream with nothing to say would
    not count as open until its first keep-alive ping, seconds later. Requests
    for a stream are passed through untouched instead.
    """

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and "text/event-stream" in Headers(scope=scope).get(
            "accept", ""
        ):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


# Lists of experiments and batches run to a hundred kilobytes and more of JSON,
# which compresses tenfold. Added last so that it wraps every other layer.
app.add_middleware(_GZipButStreams, minimum_size=1024, compresslevel=6)


@app.get("/health")
def health_check(session: SessionDep):
    """Whether the API can serve: 200 when the database answers, 503 when it does not."""
    try:
        session.exec(text("SELECT 1"))
    except Exception:
        logger.exception("The database does not answer")
        return JSONResponse(
            {"status": "unhealthy", "version": API_VERSION}, status_code=503
        )
    return {
        "status": "healthy",
        "version": API_VERSION,
        "timestamp": datetime.now(UTC).isoformat(),
    }


if __name__ == "__main__":
    uvicorn.run(app, host=API_HOST, port=API_PORT)
