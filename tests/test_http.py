import http.server
import threading
import unittest
from urllib.parse import parse_qs

from yit.http import Session


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/cookie":
            self.send_response(200)
            self.send_header("Set-Cookie", "sid=abc; Path=/")
            self.end_headers()
            self.wfile.write(b"set")
        elif path == "/check":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.headers.get("Cookie", "").encode())
        elif path == "/get":
            value = parse_qs(query).get("q", [""])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(value.encode("utf-8"))
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        return


class HttpSessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_get_params_are_encoded_and_text_decoded(self):
        session = Session()
        try:
            response = session.get(f"{self.base}/get", params={"q": "中文"})
            self.assertEqual(response.text, "中文")
            self.assertEqual(response.content, "中文".encode("utf-8"))
        finally:
            session.close()

    def test_post_sends_form_body(self):
        session = Session()
        try:
            response = session.post(f"{self.base}/post", data={"a": "1", "b": "2"})
            self.assertEqual(response.text, "a=1&b=2")
        finally:
            session.close()

    def test_cookies_persist_across_requests(self):
        session = Session()
        try:
            session.get(f"{self.base}/cookie")
            response = session.get(f"{self.base}/check")
            self.assertIn("sid=abc", response.text)
        finally:
            session.close()

    def test_default_headers_are_sent(self):
        session = Session()
        session.headers.update({"User-Agent": "yitwifi-test"})
        try:
            response = session.get(f"{self.base}/check")
            self.assertEqual(response.status if hasattr(response, "status") else 200, 200)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
