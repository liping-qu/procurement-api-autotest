"""通用断言。

被测系统所有接口都返回统一信封：
    {"success": bool, "code": str, "message": str, "data": any, "traceId": str}
把"HTTP 状态码 + 业务码"成对断言封装起来，用例里一行就能写清预期。
"""
import allure
from jsonschema import validate

ENVELOPE_SCHEMA = {
    "type": "object",
    "required": ["success", "code", "message", "data", "traceId"],
    "properties": {
        "success": {"type": "boolean"},
        "code": {"type": "string"},
        "message": {"type": ["string", "null"]},
        "traceId": {"type": ["string", "null"]},
    },
}


def assert_ok(resp, http_status: int = 200):
    """断言成功，返回 data。"""
    with allure.step(f"断言成功：HTTP {http_status} / success=true / code=OK"):
        body = resp.json()
        assert resp.status_code == http_status, f"HTTP {resp.status_code}: {body}"
        assert body["success"] is True, body
        assert body["code"] == "OK", body
        return body["data"]


def assert_fail(resp, http_status: int, code: str | None = None):
    """断言失败：HTTP 状态码与业务错误码同时匹配，返回完整响应体。"""
    with allure.step(f"断言失败：HTTP {http_status} / code={code}"):
        body = resp.json()
        assert resp.status_code == http_status, f"期望 HTTP {http_status}，实际 {resp.status_code}: {body}"
        assert body["success"] is False, body
        if code is not None:
            assert body["code"] == code, f"期望 code={code}，实际 {body['code']}: {body}"
        return body


def assert_envelope(resp):
    """断言响应符合统一信封契约。"""
    validate(instance=resp.json(), schema=ENVELOPE_SCHEMA)
