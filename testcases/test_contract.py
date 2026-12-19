"""接口契约测试：统一响应信封、traceId 串联、分页结构。"""
import allure
import pytest

from common.assertions import assert_envelope, assert_ok


@allure.epic("采购审批系统")
@allure.feature("接口契约")
@pytest.mark.contract
class TestApiContract:

    @allure.story("成功与失败响应均符合统一信封且携带 traceId")
    @pytest.mark.smoke
    def test_envelope_and_trace_id_present(self, employee, anonymous):
        ok_resp = employee.auth.me()
        assert_envelope(ok_resp)
        assert ok_resp.json()["traceId"]

        err_resp = anonymous.auth.me()
        assert_envelope(err_resp)
        assert err_resp.status_code == 401
        assert err_resp.json()["traceId"]

    @allure.story("分页接口统一返回 {records, total, page, size}")
    def test_pagination_shape(self, admin):
        for resp in [admin.orders.page(page=1, size=5), admin.inventory.transactions(page=1, size=5)]:
            assert_envelope(resp)
            data = assert_ok(resp)
            for key in ("records", "total", "page", "size"):
                assert key in data, f"分页响应缺少字段 {key}: {data}"
            assert isinstance(data["records"], list)
            assert data["page"] == 1
            assert data["size"] == 5
