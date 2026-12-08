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

"""Responses go out compressed, except the live event stream."""

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

import main

BODY = "experiment " * 500


def client() -> TestClient:
    app = FastAPI()
    app.get("/big")(lambda: PlainTextResponse(BODY))
    app.get("/small")(lambda: PlainTextResponse("ok"))
    app.add_middleware(main._GZipButStreams, minimum_size=1024)
    return TestClient(app)


def test_a_big_response_is_compressed():
    response = client().get("/big", headers={"Accept-Encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"
    assert response.text == BODY


def test_a_small_response_is_not():
    response = client().get("/small", headers={"Accept-Encoding": "gzip"})

    assert "content-encoding" not in response.headers


def test_a_request_for_an_event_stream_is_passed_through():
    response = client().get(
        "/big", headers={"Accept-Encoding": "gzip", "Accept": "text/event-stream"}
    )

    assert "content-encoding" not in response.headers
    assert response.text == BODY


def test_the_app_compresses_its_responses():
    assert any(m.cls is main._GZipButStreams for m in main.app.user_middleware)
