"""认证模块：登录、令牌校验、改密后令牌失效。"""
import base64
import json

import allure
import pytest

from api.procurement import AuthApi
from common.assertions import assert_fail, assert_ok
from common.client import ApiClient
from common.config import load_data

LOGIN_CASES = load_data("login.yaml")


@allure.epic("采购审批系统")
@allure.feature("认证")
@pytest.mark.auth
class TestLogin:

    @allure.story("登录 - 等价类")
    @pytest.mark.parametrize("case", LOGIN_CASES, ids=[c["title"] for c in LOGIN_CASES])
    def test_login(self, case):
        allure.dynamic.title(case["title"])
        resp = AuthApi(ApiClient()).login(case["username"], case["password"])
        body = resp.json()
        assert body["success"] is case["expect_success"], body
        if case["expect_success"]:
            assert body["data"]["token"]
            assert "EMPLOYEE" in body["data"]["roles"]
        else:
            # 用户不存在与密码错误必须提示同一句话，防止用户名枚举
            assert body["message"] == "用户名或密码错误"
            assert body["data"] is None

    @allure.story("登录 - 必填校验")
    @pytest.mark.parametrize("username,password", [("", "admin123"), ("employee", ""), (None, None)],
                             ids=["用户名为空", "密码为空", "都缺失"])
    def test_login_required_fields(self, username, password):
        body = {k: v for k, v in {"username": username, "password": password}.items() if v is not None}
        resp = ApiClient().post("/api/auth/login", json=body)
        assert_fail(resp, 400, "VALIDATION_FAILED")

    @allure.story("登录 - 响应不泄露敏感信息")
    @pytest.mark.smoke
    def test_login_response_has_no_password(self):
        resp = AuthApi(ApiClient()).login("admin", "admin123")
        data = assert_ok(resp)
        assert "password" not in json.dumps(data).lower()

    @allure.story("登录 - 失败时的 HTTP 状态码")
    @pytest.mark.xfail(strict=True, reason="BUG-P01：登录失败返回 HTTP 200 + success=false，"
                                           "与接口约定『业务异常使用 4xx』不一致，网关/监控无法按状态码统计登录失败")
    def test_login_failure_should_return_4xx(self):
        resp = AuthApi(ApiClient()).login("employee", "wrong-password")
        assert 400 <= resp.status_code < 500


@allure.epic("采购审批系统")
@allure.feature("认证")
@pytest.mark.auth
class TestToken:

    @allure.story("令牌 - 未登录")
    @pytest.mark.smoke
    def test_no_token_returns_401(self):
        assert_fail(ApiClient().get("/api/auth/me"), 401, "AUTH_REQUIRED")

    @allure.story("令牌 - 非法格式")
    @pytest.mark.parametrize("token", ["abc", "Bearer", "a.b.c", ""], ids=["随机串", "关键字", "三段乱码", "空串"])
    def test_malformed_token_returns_401(self, token):
        client = ApiClient()
        client.session.headers["Authorization"] = f"Bearer {token}"
        assert_fail(client.get("/api/auth/me"), 401, "AUTH_REQUIRED")

    @allure.story("令牌 - 篡改载荷")
    def test_tampered_payload_returns_401(self, employee):
        """把 token 的 sub 从 employee 改成 admin，签名不变 → 必须被拒绝（越权提权）。"""
        token = employee.client.session.headers["Authorization"].split()[1]
        header, payload, sig = token.split(".")
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        claims["sub"] = "admin"
        forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        client = ApiClient(token=f"{header}.{forged}.{sig}")
        assert_fail(client.get("/api/auth/me"), 401, "AUTH_REQUIRED")

    @allure.story("令牌 - 篡改签名")
    def test_tampered_signature_returns_401(self, employee):
        token = employee.client.session.headers["Authorization"].split()[1]
        header, payload, sig = token.split(".")
        # 改签名中间的一个字符（只往末尾拼接字符可能被 base64 解码忽略）
        mid = len(sig) // 2
        flipped = sig[:mid] + ("A" if sig[mid] != "A" else "B") + sig[mid + 1:]
        client = ApiClient(token=f"{header}.{payload}.{flipped}")
        assert_fail(client.get("/api/auth/me"), 401, "AUTH_REQUIRED")

    @allure.story("当前用户信息")
    @pytest.mark.smoke
    def test_me_returns_current_user(self, manager):
        data = assert_ok(manager.auth.me())
        assert data["username"] == "manager"
        assert "MANAGER" in data["roles"]
        assert data["departmentId"] == 1


@allure.epic("采购审批系统")
@allure.feature("认证")
@pytest.mark.auth
class TestChangePassword:

    @allure.story("改密 - 旧令牌立即失效")
    def test_old_token_invalid_after_change(self, temp_user, actor_of):
        user = temp_user("employee")
        actor = actor_of(user)
        with allure.step("修改密码"):
            assert_ok(actor.auth.change_password(user["password"], "New@123456"))
        with allure.step("旧令牌访问 → 401"):
            assert_fail(actor.auth.me(), 401, "AUTH_REQUIRED")
        with allure.step("旧密码登录失败，新密码登录成功"):
            assert AuthApi(ApiClient()).login(user["username"], user["password"]).json()["success"] is False
            assert_ok(AuthApi(ApiClient()).login(user["username"], "New@123456"))

    @allure.story("改密 - 校验")
    @pytest.mark.parametrize("old,new,code", [
        ("wrong-old", "New@123456", "BAD_REQUEST"),
        ("Init@12345", "Init@12345", "BAD_REQUEST"),
        ("Init@12345", "1234567", "VALIDATION_FAILED"),
        ("Init@12345", "x" * 65, "VALIDATION_FAILED"),
    ], ids=["原密码错误", "新旧密码相同", "新密码 7 位（下边界-1）", "新密码 65 位（上边界+1）"])
    def test_change_password_validation(self, temp_user, actor_of, old, new, code):
        actor = actor_of(temp_user("employee"))
        assert_fail(actor.auth.change_password(old, new), 400, code)
