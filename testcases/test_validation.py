"""参数校验测试（等价类 + 边界值），由 YAML 数据驱动。"""
import allure
import pytest

from common.assertions import assert_fail, assert_ok
from common.config import CONFIG, load_data
from conftest import request_body

DATA = load_data("purchase_request_validation.yaml")
SEED = CONFIG["seed"]


def _expand(value):
    if isinstance(value, str) and value.startswith("@repeat:"):
        _, ch, count = value.split(":")
        return ch * int(count)
    if isinstance(value, str) and value.startswith("@rows:"):
        count = int(value.split(":")[1])
        return [{"productId": SEED["product_id"], "quantity": 1, "unitPrice": 10.00} for _ in range(count)]
    return value


def _build_body(override: dict) -> dict:
    body = request_body()
    for k, v in override.items():
        if k == "item":
            body["items"][0].update({ik: _expand(iv) for ik, iv in v.items()})
        else:
            body[k] = _expand(v)
    return body


@allure.epic("采购审批系统")
@allure.feature("参数校验")
@pytest.mark.validation
class TestPurchaseRequestValidation:

    @allure.story("无效等价类与越界值 → 400 VALIDATION_FAILED")
    @pytest.mark.parametrize("case", DATA["invalid"], ids=[c["title"] for c in DATA["invalid"]])
    def test_invalid_inputs_rejected(self, employee, case):
        allure.dynamic.title(case["title"])
        body = _build_body(case["override"])
        resp = employee.requests.create(body)
        res = assert_fail(resp, 400, "VALIDATION_FAILED")
        assert case["field"] in (res.get("data") or {}), f"期望错误字段 {case['field']}，实际 {res}"

    @allure.story("有效边界值 → 200 创建成功并清理")
    @pytest.mark.parametrize("case", DATA["valid_boundary"], ids=[c["title"] for c in DATA["valid_boundary"]])
    def test_valid_boundaries_accepted(self, employee, case):
        allure.dynamic.title(case["title"])
        body = _build_body(case["override"])
        created = assert_ok(employee.requests.create(body))
        assert created["status"] == "DRAFT"
        # 清理草稿，避免污染列表
        assert_ok(employee.requests.delete(created["id"]))

    @allure.story("业务参数校验 - 不存在的商品 id")
    def test_nonexistent_product_rejected(self, employee):
        resp = employee.requests.create(request_body(productId=999999))
        assert_fail(resp, 400, "BAD_REQUEST")

    @allure.story("审批参数校验 - 非法 action")
    def test_invalid_approval_action_rejected(self, manager, pending):
        resp = manager.approvals.act(pending["id"], {"action": "PASS", "comment": "ok"})
        assert_fail(resp, 400, "VALIDATION_FAILED")

    @allure.story("库存调整校验 - 数量为 0 被拒绝")
    def test_inventory_adjust_zero_rejected(self, warehouse):
        resp = warehouse.inventory.adjust(SEED["product_id"], 0)
        assert_fail(resp, 400, "BAD_REQUEST")
