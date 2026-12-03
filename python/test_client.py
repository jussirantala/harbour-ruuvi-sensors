"""Client tests with a fake opener (no network)."""
import io
import json
import unittest
import urllib.error

import client

client.RETRY_WAIT = 0


class Resp(io.BytesIO):
    def __init__(self, status, body):
        io.BytesIO.__init__(self, json.dumps(body).encode() if not isinstance(body, bytes) else body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(*answers):
    seen = []

    def _open(req, timeout):
        seen.append(req)
        a = answers[min(len(seen) - 1, len(answers) - 1)]
        if isinstance(a, Exception):
            raise a
        status, body = a
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "x", {},
                                         io.BytesIO(json.dumps(body).encode()))
        return Resp(status, body)
    _open.seen = seen
    return _open


class ClientTest(unittest.TestCase):
    def test_success_and_auth_header(self):
        o = opener((200, {"result": "success", "data": {"sensors": []}}))
        c = client.Client("TOK", opener=o)
        self.assertEqual(c.sensors_dense(), {"sensors": []})
        r = o.seen[0]
        self.assertEqual(r.get_header("Authorization"), "Bearer TOK")
        self.assertIn("measurements=true", r.full_url)
        self.assertIn("sharedToMe=true", r.full_url)

    def test_unauthorized(self):
        o = opener((401, {"result": "error", "error": "No authorization header", "code": "ER_UNAUTHORIZED"}))
        with self.assertRaises(client.ApiError) as cm:
            client.Client(None, opener=o).user()
        self.assertTrue(cm.exception.unauthorized)
        self.assertIsNone(o.seen[0].get_header("Authorization"))

    def test_verify_sub_code(self):
        o = opener((403, {"result": "error", "error": "That code is incorrect.", "code": "ER_TOKEN_EXPIRED",
                          "sub_code": "ER_SUB_INVALID_CODE"}))
        with self.assertRaises(client.ApiError) as cm:
            client.Client(opener=o).verify("a@b.c", "abcd")
        self.assertEqual(cm.exception.sub_code, "ER_SUB_INVALID_CODE")

    def test_verify_stores_token(self):
        o = opener((200, {"result": "success", "data": {"email": "a@b.c", "accessToken": "T", "newUser": False}}))
        c = client.Client(opener=o)
        c.verify("a@b.c", " AB12 ")
        self.assertEqual(c.token, "T")
        self.assertIn("token=AB12", o.seen[0].full_url)

    def test_throttled(self):
        o = opener((429, {"result": "error", "error": "slow down", "code": "ER_THROTTLED"}))
        with self.assertRaises(client.ApiError) as cm:
            client.Client("T", opener=o).sensors_dense()
        self.assertTrue(cm.exception.throttled)
        self.assertEqual(len(o.seen), 1)          # 4xx is not retried

    def test_network_retry_then_ok(self):
        o = opener(urllib.error.URLError("down"), (200, {"result": "success", "data": 1}))
        self.assertEqual(client.Client("T", opener=o).user(), 1)
        self.assertEqual(len(o.seen), 2)

    def test_network_gives_up(self):
        o = opener(urllib.error.URLError("down"))
        with self.assertRaises(client.NetworkError):
            client.Client("T", opener=o).user()
        self.assertEqual(len(o.seen), client.RETRIES + 1)

    def test_history_params(self):
        o = opener((200, {"result": "success", "data": {"measurements": []}}))
        client.Client("T", opener=o).history("AA:BB:CC:DD:EE:FF", 1000)
        u = o.seen[0].full_url
        for part in ("sensor=AA%3ABB", "since=1000", "mode=sparse", "sort=asc"):
            self.assertIn(part, u)
        self.assertNotIn("until", u)


if __name__ == "__main__":
    unittest.main()
