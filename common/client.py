"""HTTP 客户端封装。

- 统一 base_url、超时、Authorization 头
- 每次请求/响应自动挂到 Allure 报告，失败时可以直接看到现场
- 不在这里做断言：断言属于用例，客户端只负责"发请求、记日志"
"""
import json
import logging

import allure
import requests

from common.config import CONFIG

log = logging.getLogger("api")


class ApiClient:
    def __init__(self, token: str | None = None, name: str = "anonymous"):
        self.base_url = CONFIG["base_url"]
        self.timeout = CONFIG["timeout"]
        self.name = name
        self.session = requests.Session()
        self.session.headers["Content-Type"] = "application/json"
        if token:
            self.set_token(token)

    def set_token(self, token: str | None):
        if token is None:
            self.session.headers.pop("Authorization", None)
        else:
            self.session.headers["Authorization"] = f"Bearer {token}"

    def request(self, method: str, path: str, **kwargs) -> requests.Response:
        url = self.base_url + path
        kwargs.setdefault("timeout", self.timeout)
        resp = self.session.request(method, url, **kwargs)
        self._attach(method, url, kwargs, resp)
        return resp

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def put(self, path, **kw):
        return self.request("PUT", path, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)

    def _attach(self, method, url, kwargs, resp):
        body = kwargs.get("json")
        req_text = f"[{self.name}] {method} {url}\n"
        if kwargs.get("params"):
            req_text += f"params: {kwargs['params']}\n"
        if body is not None:
            req_text += json.dumps(body, ensure_ascii=False, indent=2)
        try:
            resp_text = json.dumps(resp.json(), ensure_ascii=False, indent=2)
        except ValueError:
            resp_text = resp.text
        log.info("%s %s -> %s", method, url, resp.status_code)
        allure.attach(req_text, f"请求 {method} {url.replace(self.base_url, '')}",
                      allure.attachment_type.TEXT)
        allure.attach(f"HTTP {resp.status_code}\n{resp_text}", "响应", allure.attachment_type.JSON
                      if resp_text.startswith("{") else allure.attachment_type.TEXT)
