"""基于标准库 urllib 的轻量 HTTP 会话。

只实现认证流程需要的接口：Cookie 保持、GET/POST、超时、响应文本与二进制内容。
公开形状与 requests.Session 的最小子集一致，便于测试替换，但不引入第三方依赖。
"""

from __future__ import annotations

import http.cookiejar
import urllib.parse
import urllib.request
from typing import Any


class Response:
    """认证流程使用的最小响应对象。"""

    def __init__(self, raw: Any, encoding: str = "utf-8") -> None:
        self.headers = raw.headers
        self.content: bytes = raw.read()
        self.encoding = encoding

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding or "utf-8", errors="replace")


class Session:
    """保持 Cookie 与默认请求头的 urllib 会话。"""

    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self._opener = urllib.request.build_opener(
            # 校园网认证请求必须直连网关：系统代理/Clash/VPN 会拦截到
            # 10.10.10.5 的流量，导致登录卡住或失败。显式禁用全部代理。
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15,
    ) -> Response:
        request_headers = dict(self.headers)
        if headers:
            request_headers.update(headers)

        target = url
        if params:
            separator = "&" if "?" in target else "?"
            target = f"{target}{separator}{urllib.parse.urlencode(params)}"

        body: bytes | None = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
            request_headers.setdefault(
                "Content-Type", "application/x-www-form-urlencoded"
            )

        request = urllib.request.Request(
            target, data=body, headers=request_headers, method=method
        )
        with self._opener.open(request, timeout=timeout) as response:
            return Response(response)

    def get(
        self,
        url: str,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15,
    ) -> Response:
        return self._request(
            "GET", url, params=params, headers=headers, timeout=timeout
        )

    def post(
        self,
        url: str,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15,
    ) -> Response:
        return self._request(
            "POST", url, data=data, headers=headers, timeout=timeout
        )

    def close(self) -> None:
        self._opener = None
