import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

auth = importlib.import_module("yit.login")


class FormParamsTest(unittest.TestCase):
    def test_standard_and_reversed_attribute_order(self):
        html = """
        <input type="hidden" name="rcn" value="abc">
        <input value="xyz" name="program_index">
        <INPUT NAME="JSVERSION" VALUE="V9">
        """
        self.assertEqual(
            auth._extract_form_params(html),
            {"rcn": "abc", "program_index": "xyz", "jsVersion": "V9"},
        )

    def test_multiline_no_cross_tag_bleed_and_unknown_ignored(self):
        html = '<input\n name="v"\n value="one">\n<input name="other" value="two">'
        params = auth._extract_form_params(html)
        self.assertEqual(params, {"v": "one"})

    def test_empty_and_malformed(self):
        self.assertEqual(auth._extract_form_params(""), {})
        self.assertEqual(auth._extract_form_params("<input name='rcn' value=''>"), {"rcn": ""})


class ResponseTest(unittest.TestCase):
    def test_parse_jsonp_and_raw_json(self):
        self.assertEqual(auth._parse_jsonp('dr1005({"result":1});'), {"result": 1})
        self.assertEqual(auth._parse_jsonp('{"result":1}'), {"result": 1})
        self.assertIsNone(auth._parse_jsonp("[1,2]"))
        self.assertIsNone(auth._parse_jsonp("garbage"))

    def test_success_variants(self):
        for body in (
            'dr1005({"result":1})',
            'dr1005({"result":"1"})',
            'dr1005({"error":"ok"})',
            '{"clientip":"10.1.2.3"}',
            '{"result":1}',
        ):
            with self.subTest(body=body):
                self.assertEqual(auth._parse_login_response(body)[0], "ok")

    def test_failure_variants(self):
        self.assertEqual(auth._parse_login_response("")[0], "fail")
        self.assertEqual(auth._parse_login_response("dr1005({\"result\":0,\"msg\":2})")[1], "账号或密码错误")
        self.assertEqual(auth._parse_login_response("dr1005({\"result\":0,\"msg\":\"inuse\"})")[1], "账号已在其他地方登录")
        self.assertEqual(auth._parse_login_response("dr1005({\"result\":0,\"msga\":\"欠费\"})")[1], "欠费")
        self.assertTrue(auth._parse_login_response("nonsense")[1])
        self.assertIn("网页", auth._parse_login_response("<!DOCTYPE html><html></html>")[1])

    def test_already_online_is_treated_as_success(self):
        # 网关在「本机 IP 已认证在线」时返回 clientip online，不能当失败，
        # 否则守护模式会反复登出重登、把在线会话踢掉。
        for body in (
            'dr1005({"result":0,"msga":"clientip online"})',
            'dr1005({"result":0,"msg":"clientip online"})',
            'dr1005({"result":0,"error":"online"})',
        ):
            with self.subTest(body=body):
                self.assertEqual(auth._parse_login_response(body)[0], "ok")

    def test_transient_failures_are_detected(self):
        for detail in (
            "inuse, login again",
            "userid error2",
            "Rad:Oppp error: 21;User(...) Checking LM, ... limit exc",
            "网关返回了网页而非认证结果，请确认登录方式是否兼容",
            "服务器返回空响应",
        ):
            with self.subTest(detail=detail):
                self.assertTrue(auth._is_transient_failure("fail", detail))
        self.assertTrue(auth._is_transient_failure("error", "无法连接认证服务器"))
        self.assertFalse(auth._is_transient_failure("fail", "账号或密码错误"))
        self.assertFalse(auth._is_transient_failure("ok", ""))


class RequestTest(unittest.TestCase):
    def setUp(self):
        self.session = mock.Mock()
        self.payload = {"upass": "secret", "DDDDD": "user"}

    def test_get_is_default_for_drcom_gateway(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            auth._send(self.session, "http://gw/drcom/login", self.payload)
        self.session.get.assert_called_once()
        self.assertEqual(self.session.get.call_args.kwargs["params"], self.payload)
        self.session.post.assert_not_called()

    def test_post_opt_in(self):
        with mock.patch.dict(os.environ, {"YIT_POST_LOGIN": "1"}, clear=True):
            auth._send(self.session, "http://gw/drcom/login", self.payload)
        self.session.post.assert_called_once()
        self.assertEqual(self.session.post.call_args.kwargs["data"], self.payload)

    def test_redaction(self):
        self.assertNotIn("secret", auth._redact("upass=secret&x=1", "secret"))
        self.assertNotIn("secret", auth._redact("reason secret leaked", "secret"))


class StorageAndApiTest(unittest.TestCase):
    def test_attempt_login_retries_transient_failure(self):
        sequence = iter(
            [
                ("fail", "inuse, login again"),
                ("fail", "inuse, login again"),
                ("ok", ""),
            ]
        )
        sleeps = []
        with mock.patch.object(auth, "_do_login", side_effect=lambda *a, **kw: next(sequence)) as attempt:
            status, detail = auth._attempt_login("u", "p", sleep=sleeps.append)
        self.assertEqual((status, detail), ("ok", ""))
        self.assertEqual(attempt.call_count, 3)
        self.assertEqual(sleeps, [auth.RETRY_DELAY, auth.RETRY_DELAY])

    def test_attempt_login_does_not_retry_permanent_failure(self):
        with mock.patch.object(
            auth, "_do_login", return_value=("fail", "账号或密码错误")
        ) as attempt:
            status, detail = auth._attempt_login("u", "p", sleep=mock.Mock())
        self.assertEqual((status, detail), ("fail", "账号或密码错误"))
        attempt.assert_called_once()

    def test_attempt_login_stops_after_max_attempts(self):
        with mock.patch.object(
            auth, "_do_login", return_value=("fail", "inuse, login again")
        ) as attempt, mock.patch.object(auth, "MAX_LOGIN_ATTEMPTS", 3):
            status, detail = auth._attempt_login("u", "p", sleep=mock.Mock())
        self.assertEqual((status, detail), ("fail", "inuse, login again"))
        self.assertEqual(attempt.call_count, 3)

    def test_attempt_login_logout_only_on_first_attempt(self):
        sequence = iter([("fail", "inuse, login again"), ("ok", "")])
        with mock.patch.object(
            auth, "_do_login", side_effect=lambda *a, **kw: next(sequence)
        ) as attempt:
            auth._attempt_login("u", "p", sleep=mock.Mock())
        self.assertEqual(
            [call.kwargs["logout"] for call in attempt.call_args_list], [True, False]
        )

    def test_seed_file_atomic_and_size_limited(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(auth, "SEED_DIR", Path(directory)), mock.patch.object(
                auth, "SEED_FILE", Path(directory) / "seed"
            ):
                path = auth._save_seed_file(b"seed-data")
                self.assertEqual(path.read_bytes(), b"seed-data")
                with self.assertRaises(ValueError):
                    auth._save_seed_file(b"")

    def test_login_api(self):
        with mock.patch.object(auth, "_do_login", return_value=("ok", "")):
            self.assertEqual(auth.login("u", "p"), (True, ""))
        with mock.patch.object(auth, "_do_login", return_value=("fail", "bad")):
            self.assertEqual(auth.login("u", "p"), (False, "bad"))
        self.assertEqual(auth.login("", "p"), (False, "账号和密码不能为空"))

    def test_log_never_contains_password(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(auth, "SEED_DIR", Path(directory)), mock.patch.object(
                auth, "LOG_FILE", Path(directory) / "login.log"
            ):
                auth._write_login_log("12345678", "10.0.0.2", "gw", False, "fail", "pwd=secret", 0.1, "secret")
                content = auth.LOG_FILE.read_text(encoding="utf-8")
                self.assertNotIn("secret", content)
                self.assertIn("12****78", content)


if __name__ == "__main__":
    unittest.main()
