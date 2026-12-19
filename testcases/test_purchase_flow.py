"""采购业务全流程、状态机约束、幂等键与异常冲突测试。"""
import uuid

import allure
import pytest

from common.assertions import assert_fail, assert_ok
from common.config import CONFIG
from conftest import request_body

SEED = CONFIG["seed"]


@allure.epic("采购审批系统")
@allure.feature("采购全流程")
@pytest.mark.flow
class TestProcurementEndToEnd:

    @allure.story("主流程：草稿 → 编辑 → 提交 → 撤回 → 重提 → 审批通过 → 下单 → 入库完成")
    @pytest.mark.smoke
    def test_full_happy_path_and_inventory_sync(self, employee, manager, purchaser, warehouse):
        qty = 3
        before_stock = warehouse.inventory.quantity_of(SEED["product_id"])

        with allure.step("1. 员工创建草稿并修改"):
            created = assert_ok(employee.requests.create(request_body(reason="初版事由", quantity=1)))
            rid = created["id"]
            assert created["status"] == "DRAFT"
            updated = assert_ok(employee.requests.update(rid, request_body(reason="更新事由-全流程", quantity=qty)))
            assert updated["reason"] == "更新事由-全流程"

        with allure.step("2. 提交 → 撤回 → 重新提交（验证提交幂等）"):
            submitted = assert_ok(employee.requests.submit(rid))
            assert submitted["status"] == "PENDING"
            withdrawn = assert_ok(employee.requests.withdraw(rid))
            assert withdrawn["status"] == "DRAFT"
            re_submitted = assert_ok(employee.requests.submit(rid))
            assert re_submitted["status"] == "PENDING"
            # 重复提交幂等返回 PENDING
            again = assert_ok(employee.requests.submit(rid))
            assert again["status"] == "PENDING"

        with allure.step("3. 部门负责人审批通过，验证审批留痕接口"):
            approved = assert_ok(manager.approvals.approve(rid, comment="同意采购"))
            assert approved["status"] == "APPROVED"
            history = assert_ok(employee.requests.approvals(rid))
            assert len(history) == 1
            assert history[0]["action"] == "APPROVE"
            assert history[0]["comment"] == "同意采购"

        with allure.step("4. 采购员查询可下单列表并生成采购订单"):
            orderable_ids = [r["id"] for r in assert_ok(purchaser.orders.orderable())]
            assert rid in orderable_ids
            order = assert_ok(purchaser.orders.create(rid, SEED["supplier_id"]))
            oid = order["id"]
            assert order["status"] == "CREATED"
            assert assert_ok(employee.requests.detail(rid))["status"] == "PURCHASING"

        with allure.step("5. 仓管确认入库 → 订单 DELIVERED、申请 COMPLETED、库存 +3 且有 IN 流水"):
            delivered = assert_ok(warehouse.orders.delivered(oid))
            assert delivered["status"] == "DELIVERED"
            assert assert_ok(employee.requests.detail(rid))["status"] == "COMPLETED"
            after_stock = warehouse.inventory.quantity_of(SEED["product_id"])
            assert after_stock == before_stock + qty

            tx_page = assert_ok(warehouse.inventory.transactions(productId=SEED["product_id"], type="IN"))
            assert any(tx.get("referenceNo") == order["orderNo"] for tx in tx_page["records"])

    @allure.story("驳回分支：驳回为终态，不可再审批或下单")
    def test_reject_is_terminal_state(self, pending, manager, purchaser):
        rid = pending["id"]
        rejected = assert_ok(manager.approvals.reject(rid, comment="超出季度预算"))
        assert rejected["status"] == "REJECTED"
        with allure.step("已驳回单据不能再次审批 → 409 STATE_CONFLICT"):
            assert_fail(manager.approvals.approve(rid, "反悔"), 409, "STATE_CONFLICT")
        with allure.step("已驳回单据不能下单 → 409 STATE_CONFLICT"):
            assert_fail(purchaser.orders.create(rid, SEED["supplier_id"]), 409, "STATE_CONFLICT")


@allure.epic("采购审批系统")
@allure.feature("异常与并发幂等")
@pytest.mark.flow
class TestStateConflictsAndIdempotency:

    @allure.story("非法状态操作：重复审批 / 重复下单 / 重复入库 → 409 语义化错误码")
    def test_duplicate_operations_return_409(self, approved, manager, purchaser, warehouse):
        with allure.step("已通过申请重复审批 → 409 STATE_CONFLICT"):
            assert_fail(manager.approvals.approve(approved["id"]), 409, "STATE_CONFLICT")
        with allure.step("正常下单后再次下单 → 409 REQUEST_ALREADY_ORDERED"):
            order = assert_ok(purchaser.orders.create(approved["id"], SEED["supplier_id"]))
            assert_fail(
                purchaser.orders.create(approved["id"], SEED["supplier_id"]),
                409,
                "REQUEST_ALREADY_ORDERED",
            )
        with allure.step("正常入库后重复入库 → 409 ORDER_ALREADY_DELIVERED"):
            assert_ok(warehouse.orders.delivered(order["id"]))
            assert_fail(warehouse.orders.delivered(order["id"]), 409, "ORDER_ALREADY_DELIVERED")

    @allure.story("库存边界：出库数量大于现有库存 → 409 STOCK_INSUFFICIENT")
    def test_stock_insufficient_rejected(self, warehouse):
        current = warehouse.inventory.quantity_of(SEED["product_id"])
        assert_fail(
            warehouse.inventory.adjust(SEED["product_id"], -(current + 100)),
            409,
            "STOCK_INSUFFICIENT",
        )

    @allure.story("幂等键：同键同内容回放同一单据，同键异内容返回 409")
    @pytest.mark.concurrency
    def test_idempotency_key_replay_and_conflict(self, employee):
        key = f"idem-{uuid.uuid4().hex[:16]}"
        body = request_body(reason=f"幂等测试-{key}")
        with allure.step("首次携带 Idempotency-Key 创建"):
            first = assert_ok(employee.requests.create(body, idem_key=key))
        with allure.step("相同 Key + 相同内容重试 → 返回同一 id，不重复建单"):
            replay = assert_ok(employee.requests.create(body, idem_key=key))
            assert replay["id"] == first["id"]
        with allure.step("相同 Key + 不同内容 → 409 拒绝"):
            diff = request_body(reason=f"不同内容-{key}")
            resp = employee.requests.create(diff, idem_key=key)
            assert resp.status_code == 409
            assert resp.json()["success"] is False

    @allure.story("幂等键格式校验：过短或含非法字符 → 400 BAD_REQUEST")
    @pytest.mark.concurrency
    @pytest.mark.parametrize("bad_key", ["short", "bad key!@#"], ids=["不足8位", "非法字符"])
    def test_invalid_idempotency_key_rejected(self, employee, bad_key):
        assert_fail(employee.requests.create(request_body(), idem_key=bad_key), 400, "BAD_REQUEST")
