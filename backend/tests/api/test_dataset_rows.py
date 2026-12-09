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

import dataset_rows
from api import datasets
from tables import Dataset
from tests.conftest import api_client, scoped


@pytest.fixture
def client(engine, datasets_dir):
    return api_client(engine, datasets)


def _add_dataset(engine, file_path: str) -> int:
    with scoped(engine) as s:
        dataset = Dataset(name="d", file_path=file_path)
        s.add(dataset)
        s.commit()
        s.refresh(dataset)
        return dataset.id


def test_csv_round_trip_keeps_cells_as_written(client, engine, datasets_dir):
    (datasets_dir / "a.csv").write_text(
        'id,text\n1.10,"line one\nline two"\n2.0,plain\n', encoding="utf-8"
    )
    dataset_id = _add_dataset(engine, "a.csv")

    body = client.get(f"/datasets/{dataset_id}/rows").json()
    assert body["headers"] == ["id", "text"]
    assert body["total_rows"] == 2
    assert body["rows"][0] == {"id": "1.10", "text": "line one\nline two"}
    assert body["read_only_reason"] is None

    body["rows"][1]["text"] = "edited"
    saved = client.put(
        f"/datasets/{dataset_id}/rows",
        json={"rows": body["rows"], "revision": body["revision"]},
    )
    assert saved.status_code == 200

    reread = client.get(f"/datasets/{dataset_id}/rows").json()
    assert reread["rows"] == body["rows"]
    assert reread["revision"] == saved.json()["revision"]
    assert "1.10," in (datasets_dir / "a.csv").read_text(encoding="utf-8")


def test_save_with_stale_revision_is_refused(client, engine, datasets_dir):
    (datasets_dir / "a.csv").write_text("id\n1\n", encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.csv")
    body = client.get(f"/datasets/{dataset_id}/rows").json()

    (datasets_dir / "a.csv").write_text("id\n1\n2\n", encoding="utf-8")

    response = client.put(
        f"/datasets/{dataset_id}/rows",
        json={"rows": [{"id": "9"}], "revision": body["revision"]},
    )
    assert response.status_code == 409
    assert (datasets_dir / "a.csv").read_text(encoding="utf-8") == "id\n1\n2\n"


def test_json_list_keeps_value_types(client, engine, datasets_dir):
    rows = [{"q": "a", "score": 3}, {"q": "b", "score": 4.5}]
    (datasets_dir / "a.json").write_text(json.dumps(rows), encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.json")

    body = client.get(f"/datasets/{dataset_id}/rows").json()
    assert body["headers"] == ["q", "score"]
    assert body["rows"] == rows

    rows[0]["score"] = 5
    client.put(
        f"/datasets/{dataset_id}/rows",
        json={"rows": rows, "revision": body["revision"]},
    )
    assert json.loads((datasets_dir / "a.json").read_text(encoding="utf-8")) == rows


def test_single_object_json_is_read_only(client, engine, datasets_dir):
    (datasets_dir / "a.json").write_text('{"a": 1}', encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.json")

    body = client.get(f"/datasets/{dataset_id}/rows").json()
    assert body["read_only_reason"]

    response = client.put(
        f"/datasets/{dataset_id}/rows",
        json={"rows": [], "revision": body["revision"]},
    )
    assert response.status_code == 400


def test_csv_with_duplicate_columns_is_read_only(client, engine, datasets_dir):
    (datasets_dir / "a.csv").write_text("a,a\n1,2\n", encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.csv")

    assert client.get(f"/datasets/{dataset_id}/rows").json()["read_only_reason"]


def test_dataset_over_the_row_limit_is_refused(
    client, engine, datasets_dir, monkeypatch
):
    monkeypatch.setattr(dataset_rows, "MAX_ROWS", 2)
    (datasets_dir / "a.csv").write_text("id\n1\n2\n3\n", encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.csv")

    assert client.get(f"/datasets/{dataset_id}/rows").status_code == 413


# ---------------------------------------------------------------------------
# Agreement between columns
# ---------------------------------------------------------------------------

RATED = "id,a,b,c,text\n1,4,4,5,x\n2,3,2,3,y\n3,5,5,5,z\n4,,3,2,w\n"


def _rated_dataset(engine, datasets_dir) -> int:
    (datasets_dir / "rated.csv").write_text(RATED, encoding="utf-8")
    return _add_dataset(engine, "rated.csv")


def test_agreement_of_two_columns(client, engine, datasets_dir):
    dataset_id = _rated_dataset(engine, datasets_dir)

    response = client.get(
        f"/datasets/{dataset_id}/agreement", params={"columns": ["a", "b"]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["value_type"] == "numeric"
    assert body["n_rows"] == 4
    assert [m["key"] for m in body["metrics"]][:2] == ["accuracy", "mae"]
    assert body["metrics"][0]["label"] == "Exact agreement"
    assert body["columns"][0] == {"column": "a", "n": 3, "n_missing": 1, "mean": 4.0}

    (pair,) = body["pairs"]
    assert (pair["a"], pair["b"], pair["n"]) == ("a", "b", 3)
    assert pair["metrics"]["accuracy"]["value"] == pytest.approx(2 / 3)
    assert body["overall"]["n_items"] == 3
    assert body["overall"]["alpha"]["value"] is not None


def test_agreement_pairs_and_value_type(client, engine, datasets_dir):
    dataset_id = _rated_dataset(engine, datasets_dir)

    three = client.get(
        f"/datasets/{dataset_id}/agreement", params={"columns": ["a", "b", "c"]}
    ).json()
    assert [(p["a"], p["b"]) for p in three["pairs"]] == [("a", "b"), ("a", "c"), ("b", "c")]

    # Free text has no scale: the columns are compared as labels
    labels = client.get(
        f"/datasets/{dataset_id}/agreement", params={"columns": ["a", "text"]}
    ).json()
    assert labels["value_type"] == "categorical"

    forced = client.get(
        f"/datasets/{dataset_id}/agreement",
        params={"columns": ["a", "b"], "value_type": "categorical"},
    ).json()
    assert forced["value_type"] == "categorical"
    assert [m["key"] for m in forced["metrics"]] == ["accuracy", "cohen_kappa"]


@pytest.mark.parametrize(
    ("columns", "message"),
    [
        (["a"], "between 2 and"),
        (["a", "a"], "only be selected once"),
        (["a", "nope"], "Unknown column: nope"),
    ],
)
def test_agreement_refuses_bad_columns(client, engine, datasets_dir, columns, message):
    dataset_id = _rated_dataset(engine, datasets_dir)
    response = client.get(
        f"/datasets/{dataset_id}/agreement", params={"columns": columns}
    )
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_agreement_of_a_missing_dataset(client):
    response = client.get("/datasets/999/agreement", params={"columns": ["a", "b"]})
    assert response.status_code == 404


def test_info_and_preview_follow_the_rows_saved(client, engine, datasets_dir):
    (datasets_dir / "a.csv").write_text("id,text\n1,a\n2,b\n", encoding="utf-8")
    dataset_id = _add_dataset(engine, "a.csv")
    assert client.get(f"/datasets/{dataset_id}/info").json()["total_rows"] == 2
    body = client.get(f"/datasets/{dataset_id}/rows").json()

    saved = client.put(
        f"/datasets/{dataset_id}/rows",
        json={"rows": [*body["rows"], {"id": "3", "text": "c"}], "revision": body["revision"]},
    )
    assert saved.status_code == 200

    # What was read of the file before is not served again once it changed
    assert client.get(f"/datasets/{dataset_id}/info").json()["total_rows"] == 3
    preview = client.get(f"/datasets/{dataset_id}/preview").json()
    assert (preview["total_rows"], preview["sample_data"][-1]) == (3, {"id": "3", "text": "c"})
