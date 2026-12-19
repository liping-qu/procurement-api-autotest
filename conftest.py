"""全局 fixture。

设计要点：
1. 每个角色只登录一次（session 级），避免几百条用例反复调登录接口；
2. 测试数据由 fixture 现造现用：每条用例拿到的是自己新建的申请单，用例之间互不依赖，
   可以单独运行、乱序运行；
3. 需要新账号的场景（跨部门负责人、改密）由管理员接口临时创建，用完删除，不污染种子账号。
"""
import uuid

import allure
import pytest

from api.procurement import (AdminApi, ApprovalApi, AuthApi, InventoryApi, OrderApi,
                             PurchaseRequestApi)
from common.assertions import assert_ok
from common.client import ApiClient
from common.config import CONFIG

ROLES = ["admin", "employee", "manager", "purchaser", "warehouse"]
SEED = CONFIG["seed"]


def login_client(username: str, password: str | None = None) -> ApiClient:
    password = password or CONFIG["default_password"]
    client = ApiClient(name=username)
    data = assert_ok(AuthApi(client).login(username, password))
    client.set_token(data["token"])
    return client


class Actor:
    """一个已登录的角色，聚合它能调用的所有接口。"""

    def __init__(self, client: ApiClient):
        self.client = client
        self.auth = AuthApi(client)
        self.requests = PurchaseRequestApi(client)
        self.approvals = ApprovalApi(client)
        self.orders = OrderApi(client)
        self.inventory = InventoryApi(client)
        self.admin = AdminApi(client)


@pytest.fixture(scope="session")
def actors() -> dict[str, Actor]:
    with allure.step("所有演示角色登录"):
        return {role: Actor(login_client(CONFIG["accounts"][role])) for role in ROLES}


@pytest.fixture(scope="session")
def admin(actors):
    return actors["admin"]


@pytest.fixture(scope="session")
def employee(actors):
    return actors["employee"]


@pytest.fixture(scope="session")
def manager(actors):
    return actors["manager"]


@pytest.fixture(scope="session")
def purchaser(actors):
    return actors["purchaser"]


@pytest.fixture(scope="session")
def warehouse(actors):
    return actors["warehouse"]


@pytest.fixture
def anonymous():
    return Actor(ApiClient(name="anonymous"))


# ---------------------------------------------------------------- 数据构造


def request_body(reason: str | None = None, quantity: int = 1, submit: bool | None = None, **item):
    body = {
        "reason": reason or f"自动化测试-{uuid.uuid4().hex[:8]}",
        "items": [{
            "productId": item.get("productId", SEED["product_id"]),
            "quantity": quantity,
            "unitPrice": item.get("unitPrice", SEED["product_price"]),
        }],
    }
    if submit is not None:
        body["submit"] = submit
    return body


@pytest.fixture
def draft(employee):
    """员工新建的一张草稿。"""
    with allure.step("前置：员工创建草稿"):
        return assert_ok(employee.requests.create(request_body()))


@pytest.fixture
def pending(employee):
    """员工已提交、待审批的申请。"""
    with allure.step("前置：员工创建并提交申请"):
        return assert_ok(employee.requests.create(request_body(submit=True)))


@pytest.fixture
def approved(pending, manager):
    with allure.step("前置：部门负责人审批通过"):
        return assert_ok(manager.approvals.approve(pending["id"]))


@pytest.fixture
def order(approved, purchaser):
    with allure.step("前置：采购员下单"):
        return assert_ok(purchaser.orders.create(approved["id"], SEED["supplier_id"]))


@pytest.fixture
def temp_user(admin):
    """工厂 fixture：由管理员临时创建账号，用例结束后删除。"""
    created = []

    def _make(role: str = "employee", department_id: int = 1, password: str = "Init@12345"):
        username = f"at_{role}_{uuid.uuid4().hex[:6]}"
        with allure.step(f"前置：创建临时账号 {username}（部门 {department_id}）"):
            user = assert_ok(admin.admin.create_user({
                "username": username,
                "password": password,
                "nickname": username,
                "departmentId": department_id,
                "roleIds": [SEED["role_ids"][role]],
            }))
        created.append(user["id"])
        return {"id": user["id"], "username": username, "password": password}

    yield _make
    for uid in created:
        admin.admin.delete_user(uid)


@pytest.fixture
def actor_of():
    """把账号登录成 Actor。"""
    def _login(user: dict) -> Actor:
        return Actor(login_client(user["username"], user["password"]))
    return _login
