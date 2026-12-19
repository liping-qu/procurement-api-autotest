"""五角色 RBAC 权限矩阵与数据可见范围（越权）测试。"""
import allure
import pytest

from common.assertions import assert_fail, assert_ok
from common.config import CONFIG
from conftest import request_body

SEED = CONFIG["seed"]

# 角色 × 关键接口准入矩阵：(角色, HTTP 方法, 路径, 期望状态码)
ROLE_MATRIX = [
    # 审批待办：仅 ADMIN / MANAGER
    ("admin", "GET", "/api/approvals/pending", 200),
    ("manager", "GET", "/api/approvals/pending", 200),
    ("employee", "GET", "/api/approvals/pending", 403),
    ("purchaser", "GET", "/api/approvals/pending", 403),
    ("warehouse", "GET", "/api/approvals/pending", 403),
    # 可下单申请：仅 ADMIN / PURCHASER
    ("admin", "GET", "/api/purchase-orders/orderable", 200),
    ("purchaser", "GET", "/api/purchase-orders/orderable", 200),
    ("employee", "GET", "/api/purchase-orders/orderable", 403),
    ("manager", "GET", "/api/purchase-orders/orderable", 403),
    ("warehouse", "GET", "/api/purchase-orders/orderable", 403),
    # 用户管理：仅 ADMIN（含 user:manage 权限）
    ("admin", "GET", "/api/admin/users", 200),
    ("employee", "GET", "/api/admin/users", 403),
    ("manager", "GET", "/api/admin/users", 403),
    ("purchaser", "GET", "/api/admin/users", 403),
    ("warehouse", "GET", "/api/admin/users", 403),
    # 停用供应商列表：仅 ADMIN
    ("admin", "GET", "/api/suppliers/inactive", 200),
    ("purchaser", "GET", "/api/suppliers/inactive", 403),
    ("employee", "GET", "/api/suppliers/inactive", 403),
]


@allure.epic("采购审批系统")
@allure.feature("权限与越权")
@pytest.mark.permission
class TestRolePermissionMatrix:

    @allure.story("五角色 × 核心接口准入矩阵")
    @pytest.mark.smoke
    @pytest.mark.parametrize(
        "role,method,path,expected",
        ROLE_MATRIX,
        ids=[f"{r}:{m} {p}->{s}" for r, m, p, s in ROLE_MATRIX],
    )
    def test_role_endpoint_matrix(self, actors, role, method, path, expected):
        resp = actors[role].client.request(method, path)
        if expected == 200:
            assert_ok(resp)
        else:
            assert_fail(resp, 403, "FORBIDDEN")

    @allure.story("下单 / 入库 / 调库存写接口越权拦截")
    def test_write_endpoints_forbidden_for_wrong_roles(self, actors, approved, order):
        with allure.step("普通员工不能下单 → 403"):
            assert_fail(actors["employee"].orders.create(approved["id"], SEED["supplier_id"]), 403, "FORBIDDEN")
        with allure.step("采购员不能确认入库 → 403"):
            assert_fail(actors["purchaser"].orders.delivered(order["id"]), 403, "FORBIDDEN")
        with allure.step("普通员工不能手工调整库存 → 403"):
            assert_fail(actors["employee"].inventory.adjust(SEED["product_id"], 1), 403, "FORBIDDEN")


@allure.epic("采购审批系统")
@allure.feature("权限与越权")
@pytest.mark.permission
class TestDataScopeAndHorizontalPrivilege:

    @allure.story("横向越权：不可见单据统一返回 404（防 ID 枚举）")
    def test_invisible_request_returns_404(self, draft, actors):
        rid = draft["id"]
        with allure.step("本人、同部门负责人、管理员可见"):
            assert_ok(actors["employee"].requests.detail(rid))
            assert_ok(actors["manager"].requests.detail(rid))
            assert_ok(actors["admin"].requests.detail(rid))
        with allure.step("仓库管理员、采购员（草稿态）不可见 → 404"):
            assert_fail(actors["warehouse"].requests.detail(rid), 404, "NOT_FOUND")
            assert_fail(actors["purchaser"].requests.detail(rid), 404, "NOT_FOUND")

    @allure.story("横向越权：他人不能修改 / 删除 / 提交 / 撤回申请")
    def test_cannot_mutate_others_request(self, draft, pending, manager, admin):
        with allure.step("负责人不能编辑或删除员工草稿 → 403"):
            assert_fail(manager.requests.update(draft["id"], request_body(reason="篡改")), 403, "FORBIDDEN")
            assert_fail(manager.requests.delete(draft["id"]), 403, "FORBIDDEN")
            assert_fail(manager.requests.submit(draft["id"]), 403, "FORBIDDEN")
        with allure.step("管理员不能代替本人撤回待审申请 → 403"):
            assert_fail(admin.requests.withdraw(pending["id"]), 403, "FORBIDDEN")

    @allure.story("审批隔离：不能自审自己提交的申请")
    def test_manager_cannot_self_approve(self, manager):
        mine = assert_ok(manager.requests.create(request_body(reason="负责人自提申请", submit=True)))
        assert_fail(manager.approvals.approve(mine["id"], "自审"), 403, "FORBIDDEN")

    @allure.story("审批隔离：跨部门负责人不能审批他部门申请")
    def test_cross_department_manager_forbidden(self, pending, temp_user, actor_of):
        other_mgr = actor_of(temp_user(role="manager", department_id=SEED["other_department_id"]))
        assert_fail(other_mgr.approvals.approve(pending["id"], "越部门审批"), 403, "FORBIDDEN")
