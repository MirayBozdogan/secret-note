import base64
import json
import re
import time
from pathlib import Path

import pytest

import handler
import local

NOTE = {"ciphertext": "c2VjcmV0", "lifetime": "1h"}


def call(route_key, body=None, **path_parameters):
    event = {"routeKey": route_key, "pathParameters": path_parameters, "body": body}
    response = handler.handler(event, None)
    return response["statusCode"], json.loads(response["body"])


def create(**changes):
    return call("POST /notes", json.dumps({**NOTE, **changes}))


def open_note(note_id):
    return call("POST /notes/{id}/open", id=note_id)


def test_note_opens_only_once(table):
    status, created = create()
    assert status == 201

    assert open_note(created["id"]) == (200, {"ciphertext": NOTE["ciphertext"]})
    assert open_note(created["id"])[0] == 404
    assert table.scan()["Items"] == []


def test_expired_note_cannot_be_opened(table):
    _, created = create()
    table.update_item(
        Key={"id": created["id"]},
        UpdateExpression="SET expires_at = :past",
        ExpressionAttributeValues={":past": int(time.time()) - 1},
    )

    assert open_note(created["id"])[0] == 404


@pytest.mark.parametrize("lifetime, seconds", handler.LIFETIMES.items())
def test_lifetime_is_stored(table, lifetime, seconds):
    create(lifetime=lifetime)

    (item,) = table.scan()["Items"]
    assert int(item["expires_at"]) == pytest.approx(time.time() + seconds, abs=5)


@pytest.mark.parametrize("note_id", ["A" * 22, "short", "x" * 3000])
def test_unknown_note(note_id):
    assert open_note(note_id)[0] == 404


@pytest.mark.parametrize(
    "changes, status",
    [
        ({"ciphertext": ""}, 400),
        ({"ciphertext": "<script>"}, 400),
        ({"ciphertext": 5}, 400),
        ({"ciphertext": "A" * (handler.MAX_CIPHERTEXT + 1)}, 413),
        ({"lifetime": "1y"}, 400),
        ({"lifetime": ["1h"]}, 400),
    ],
)
def test_bad_note_is_rejected(table, changes, status):
    assert create(**changes)[0] == status
    assert table.scan()["Items"] == []


@pytest.mark.parametrize("body", [None, "", "not json", "[]"])
def test_bad_body_is_rejected(body):
    assert call("POST /notes", body)[0] == 400


def test_base64_body():
    body = base64.b64encode(json.dumps(NOTE).encode()).decode()
    event = {"routeKey": "POST /notes", "body": body, "isBase64Encoded": True}

    assert handler.handler(event, None)["statusCode"] == 201


def test_longest_note_fits():
    # 2000 characters of up to 3 UTF-8 bytes each, plus the 12 byte IV and 16 byte tag.
    encrypted = bytes(2000 * 3 + 12 + 16)
    ciphertext = base64.urlsafe_b64encode(encrypted).decode().rstrip("=")

    assert create(ciphertext=ciphertext)[0] == 201


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css"])
def test_pages_are_served(path):
    response = handler.handler({"routeKey": f"GET {path}"}, None)

    assert response["statusCode"] == 200
    assert response["headers"]["Cache-Control"] == "no-store"


def test_terraform_has_the_same_routes():
    terraform = (Path(local.__file__).parent / "infra" / "main.tf").read_text("utf-8")

    assert set(re.findall(r'"((?:GET|POST) /[^"]*)"', terraform)) == set(handler.ROUTES)


def test_local_server_routes():
    assert local.match_route("POST", "/notes/abc/open") == ("POST /notes/{id}/open", {"id": "abc"})
    assert local.match_route("GET", "/notes/abc/open") == (None, {})
