"""Lambda handler for one-time notes. It only ever sees encrypted text."""

import base64
import json
import os
import re
import secrets
import time
from functools import cache
from pathlib import Path

import boto3

STATIC = Path(__file__).parent / "static"
MAX_CIPHERTEXT = 10_000
LIFETIMES = {"1h": 3600, "1d": 86_400, "7d": 604_800}

BASE64URL = re.compile(r"[A-Za-z0-9_-]+")
NOTE_ID = re.compile(r"[A-Za-z0-9_-]{22}")

HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


@cache
def table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def respond(status, body, content_type="application/json"):
    if content_type == "application/json":
        body = json.dumps(body)
    headers = {**HEADERS, "Content-Type": f"{content_type}; charset=utf-8"}
    return {"statusCode": status, "headers": headers, "body": body}


def static_file(name, content_type):
    return lambda event: respond(200, (STATIC / name).read_text("utf-8"), content_type)


def read_json(event):
    body = event.get("body") or ""
    try:
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body)
        data = json.loads(body)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def create_note(event):
    data = read_json(event)
    ciphertext, lifetime = data.get("ciphertext"), data.get("lifetime")

    if not isinstance(ciphertext, str) or not BASE64URL.fullmatch(ciphertext):
        return respond(400, {"error": "ciphertext must be base64url text"})
    if len(ciphertext) > MAX_CIPHERTEXT:
        return respond(413, {"error": "The note is too long"})
    if not isinstance(lifetime, str) or lifetime not in LIFETIMES:
        return respond(400, {"error": f"lifetime must be one of {', '.join(LIFETIMES)}"})

    note_id = secrets.token_urlsafe(16)
    expires_at = int(time.time()) + LIFETIMES[lifetime]
    table().put_item(
        Item={"id": note_id, "ciphertext": ciphertext, "expires_at": expires_at}
    )
    return respond(201, {"id": note_id})


def open_note(event):
    note_id = event["pathParameters"]["id"]
    note = None
    if NOTE_ID.fullmatch(note_id):
        # Read and delete in one atomic step, so two readers can never both get the note.
        result = table().delete_item(Key={"id": note_id}, ReturnValues="ALL_OLD")
        note = result.get("Attributes")

    # DynamoDB may take days to remove expired items, so check the time here too.
    if note is None or note["expires_at"] <= time.time():
        return respond(404, {"error": "This note was already read, has expired or never existed"})
    return respond(200, {"ciphertext": note["ciphertext"]})


ROUTES = {
    "GET /": static_file("index.html", "text/html"),
    "GET /app.js": static_file("app.js", "text/javascript"),
    "GET /style.css": static_file("style.css", "text/css"),
    "POST /notes": create_note,
    "POST /notes/{id}/open": open_note,
}


def handler(event, context):
    return ROUTES[event["routeKey"]](event)
