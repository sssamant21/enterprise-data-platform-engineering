"""In-process WSGI contract exercise. No listener, credentials or external data."""
import json
import re
import unittest
from http import HTTPStatus
from wsgiref.util import setup_testing_defaults

DATA = {("A", 1): {"01": 2000, "02": 2500},
        ("A", 2): {"01": 2300, "02": 2500},
        ("B", 1): {"01": 900}}
HEAD = {"A": 2, "B": 1}
GRANTS = {"finance": ("A", {1, 2}), "support": ("A", {2}), "branch": ("B", {1})}
ROUTE = re.compile(r"/v1/releases/(current|[1-9][0-9]{0,8})/lines/([0-9]{2})")


def application(env, start_response):
    def reply(status, data=None, extra=()):
        media = "application/json"
        if data is None:
            media = "application/problem+json"
            data = {"type": "about:blank", "status": status, "title": HTTPStatus(status).phrase}
        body = json.dumps(data, separators=(",", ":")).encode()
        headers = [("Content-Type", media), ("Content-Length", str(len(body))),
                   ("Cache-Control", "no-store"), *extra]
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [body]

    # The fixture substitutes for an authenticated server-side principal.
    grant = GRANTS.get(env.get("lab.principal"))
    if grant is None:
        return reply(403)
    match = ROUTE.fullmatch(env["PATH_INFO"])
    if not match:
        return reply(404)
    if env["REQUEST_METHOD"] != "GET":
        return reply(405, extra=[("Allow", "GET")])
    if env["QUERY_STRING"]:
        return reply(400)
    tenant, allowed = grant
    selector, code = match.groups()
    revision = HEAD[tenant] if selector == "current" else int(selector)
    if revision not in allowed:
        return reply(404)
    # Simulate failure of the selected release after authorization.
    rows = None if env.get("lab.unavailable") else DATA.get((tenant, revision))
    if rows is None:
        return reply(503, extra=[("Retry-After", "5")])
    if code not in rows:
        return reply(404)
    return reply(200, {"release": revision, "line": code, "cents": rows[code],
                       "currency": "USD"})


def request(principal="finance", selector="current", code="01", method="GET",
            query="", unavailable=False):
    env = {"REQUEST_METHOD": method, "PATH_INFO": f"/v1/releases/{selector}/lines/{code}",
           "QUERY_STRING": query, "lab.principal": principal, "lab.unavailable": unavailable}
    setup_testing_defaults(env)
    response = []
    body = b"".join(application(env, lambda status, headers: response.extend([status, headers])))
    status, headers = response
    headers = dict(headers)
    if int(headers["Content-Length"]) != len(body):
        raise ValueError("incorrect body length")
    return int(status[:3]), headers, json.loads(body)


class Contract(unittest.TestCase):
    def test_current(self):
        status, headers, data = request()
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(data, {"release": 2, "line": "01", "cents": 2300, "currency": "USD"})

    def test_original(self):
        self.assertEqual(request(selector="1")[2]["cents"], 2000)

    def test_scope(self):
        self.assertEqual(request("branch")[2]["cents"], 900)
        self.assertEqual(request("branch", code="02")[0], 404)

    def test_unknown_principal(self):
        self.assertEqual(request(None)[0], 403)

    def test_history_policy(self):
        self.assertEqual(request("support", "1"), request("support", "2", "99"))
        self.assertEqual(request("support", "1")[0], 404)

    def test_bad_query(self):
        self.assertEqual(request(query="sort=day")[0], 400)

    def test_method(self):
        status, headers, _ = request(method="POST")
        self.assertEqual((status, headers["Allow"]), (405, "GET"))

    def test_unavailable_then_recover(self):
        status, headers, data = request(selector="1", unavailable=True)
        self.assertEqual((status, headers["Retry-After"]), (503, "5"))
        self.assertEqual(headers["Content-Type"], "application/problem+json")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(data["status"], status)
        self.assertNotIn("cents", data)
        self.assertEqual(request(selector="1")[2]["release"], 1)

    def test_identifier_width(self):
        self.assertEqual(request(code="1")[0], 404)


if __name__ == "__main__":
    for response in (request(), request(selector="1"), request("support", "1"),
                     request(unavailable=True)):
        print(response[0], response[2], flush=True)
    unittest.main(verbosity=2)
