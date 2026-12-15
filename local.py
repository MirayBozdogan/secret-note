"""Run the app on this computer with a fake AWS. Notes are lost when it stops."""

import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import boto3
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).parent / "src"))
import handler

PORT = 8000
FAKE_AWS = {
    "AWS_ACCESS_KEY_ID": "fake",
    "AWS_SECRET_ACCESS_KEY": "fake",
    "AWS_DEFAULT_REGION": "eu-north-1",
    "TABLE_NAME": "secret-note",
}


def create_table():
    boto3.client("dynamodb").create_table(
        TableName=FAKE_AWS["TABLE_NAME"],
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


def match_route(method, path):
    """Pick the route like API Gateway does. Returns (route key, path parameters)."""
    for route_key in handler.ROUTES:
        route_method, route_path = route_key.split(" ")
        pattern = re.sub(r"{(\w+)}", r"(?P<\1>[^/]+)", route_path)
        match = re.fullmatch(pattern, path)
        if route_method == method and match:
            return route_key, match.groupdict()
    return None, {}


class LocalGateway(BaseHTTPRequestHandler):
    def handle_request(self):
        route_key, parameters = match_route(self.command, self.path.split("?")[0])
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if route_key is None:
            self.send_error(404)
            return
        event = {
            "routeKey": route_key,
            "pathParameters": parameters,
            "body": body.decode("utf-8", "replace"),
            "isBase64Encoded": False,
        }
        response = handler.handler(event, None)
        self.send_response(response["statusCode"])
        for name, value in response["headers"].items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(response["body"].encode("utf-8"))

    do_GET = do_POST = handle_request


if __name__ == "__main__":
    os.environ.update(FAKE_AWS)
    with mock_aws():
        create_table()
        print(f"Secret Note is running at http://localhost:{PORT} (Ctrl+C to stop)")
        try:
            ThreadingHTTPServer(("127.0.0.1", PORT), LocalGateway).serve_forever()
        except KeyboardInterrupt:
            pass
