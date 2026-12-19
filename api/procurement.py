"""接口层：每个业务模块一个类，用例只调用方法，不拼 URL。
接口地址变了只改这里，用例不用动。"""
from common.client import ApiClient


class AuthApi:
    def __init__(self, client: ApiClient):
        self.c = client

    def login(self, username, password):
        return self.c.post("/api/auth/login", json={"username": username, "password": password})

    def me(self):
        return self.c.get("/api/auth/me")

    def change_password(self, old, new):
        return self.c.post("/api/auth/change-password", json={"oldPassword": old, "newPassword": new})


class PurchaseRequestApi:
    BASE = "/api/purchase-requests"

    def __init__(self, client: ApiClient):
        self.c = client

    def create(self, body: dict, idem_key: str | None = None):
        headers = {"Idempotency-Key": idem_key} if idem_key else None
        return self.c.post(self.BASE, json=body, headers=headers)

    def update(self, rid, body: dict):
        return self.c.put(f"{self.BASE}/{rid}", json=body)

    def delete(self, rid):
        return self.c.delete(f"{self.BASE}/{rid}")

    def detail(self, rid):
        return self.c.get(f"{self.BASE}/{rid}")

    def items(self, rid):
        return self.c.get(f"{self.BASE}/{rid}/items")

    def approvals(self, rid):
        return self.c.get(f"{self.BASE}/{rid}/approvals")

    def list(self, keyword=None, status=None):
        params = {k: v for k, v in {"keyword": keyword, "status": status}.items() if v}
        return self.c.get(self.BASE, params=params)

    def submit(self, rid):
        return self.c.post(f"{self.BASE}/{rid}/submit")

    def withdraw(self, rid):
        return self.c.post(f"{self.BASE}/{rid}/withdraw")


class ApprovalApi:
    def __init__(self, client: ApiClient):
        self.c = client

    def pending(self, keyword=None):
        return self.c.get("/api/approvals/pending", params={"keyword": keyword} if keyword else None)

    def approve(self, rid, comment="同意"):
        return self.c.post(f"/api/approvals/{rid}", json={"action": "APPROVE", "comment": comment})

    def reject(self, rid, comment="预算不足"):
        return self.c.post(f"/api/approvals/{rid}", json={"action": "REJECT", "comment": comment})

    def act(self, rid, body: dict):
        return self.c.post(f"/api/approvals/{rid}", json=body)


class OrderApi:
    BASE = "/api/purchase-orders"

    def __init__(self, client: ApiClient):
        self.c = client

    def create(self, request_id, supplier_id):
        return self.c.post(self.BASE, json={"requestId": request_id, "supplierId": supplier_id})

    def orderable(self):
        return self.c.get(f"{self.BASE}/orderable")

    def page(self, page=1, size=20, **filters):
        return self.c.get(self.BASE, params={"page": page, "size": size, **filters})

    def detail(self, oid):
        return self.c.get(f"{self.BASE}/{oid}")

    def delivered(self, oid):
        return self.c.post(f"{self.BASE}/{oid}/delivered")


class InventoryApi:
    def __init__(self, client: ApiClient):
        self.c = client

    def stock(self):
        return self.c.get("/api/inventory/stock")

    def quantity_of(self, product_id) -> int:
        """库存快照里没有这一行时视为 0。"""
        rows = self.stock().json()["data"] or []
        for row in rows:
            if row["productId"] == product_id:
                return row["quantity"] or 0
        return 0

    def transactions(self, page=1, size=20, **filters):
        return self.c.get("/api/inventory/transactions", params={"page": page, "size": size, **filters})

    def adjust(self, product_id, quantity, idem_key=None):
        headers = {"Idempotency-Key": idem_key} if idem_key else None
        return self.c.post(f"/api/inventory/{product_id}/adjust", json={"quantity": quantity}, headers=headers)


class AdminApi:
    def __init__(self, client: ApiClient):
        self.c = client

    def create_user(self, body: dict):
        return self.c.post("/api/admin/users", json=body)

    def update_user(self, uid, body: dict):
        return self.c.put(f"/api/admin/users/{uid}", json=body)

    def delete_user(self, uid):
        return self.c.delete(f"/api/admin/users/{uid}")

    def users(self):
        return self.c.get("/api/admin/users")
