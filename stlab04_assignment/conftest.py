"""Cấu hình chung cho test EduCanteen API: base URL, client có timeout, token, dữ liệu tự tạo và tự dọn."""
import itertools
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("API_BASE", "http://127.0.0.1:8000")   # đổi môi trường chỉ bằng biến
TIMEOUT = 5                                                       # giây: request không bao giờ treo mãi


class ApiClient(requests.Session):
    """requests.Session gắn sẵn base URL và timeout."""

    def request(self, method, path, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return super().request(method, BASE_URL + path, **kwargs)


@pytest.fixture(scope="session")
def api():
    with ApiClient() as client:
        yield client


# ---------- tài khoản và token ----------
def account(role):
    """Đọc tài khoản test từ biến môi trường, không viết mật khẩu vào code test."""
    email, password = os.environ.get(f"{role}_EMAIL"), os.environ.get(f"{role}_PASSWORD")
    if not email or not password:
        pytest.exit(f"Chưa đặt biến môi trường {role}_EMAIL / {role}_PASSWORD")
    return {"email": email, "password": password}


def bearer(api, role):
    r = api.post("/auth/login", json=account(role))
    assert r.status_code == 200, f"Không đăng nhập được {role}: {r.text}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def staff_headers(api):
    return bearer(api, "STAFF")


@pytest.fixture(scope="session")
def sv1_headers(api):
    return bearer(api, "SV1")


@pytest.fixture(scope="session")
def sv2_headers(api):
    return bearer(api, "SV2")


# ---------- dữ liệu test: món ăn ----------
_run = uuid.uuid4().hex[:6]          # mỗi lượt chạy một mã riêng: không trùng tên với lượt trước
_numbers = itertools.count(1)


def dish_payload(**changes):
    """Body hợp lệ cho POST /dishes; mỗi lần gọi một tên món mới."""
    return {"name": f"Món test {_run}-{next(_numbers)}", "category": "SNACK", "price": 10_000, "stock": 10, **changes}


def get_dish(api, dish_id):
    """Đọc lại món trên server: dùng để kiểm tra state sau request."""
    r = api.get(f"/dishes/{dish_id}")
    assert r.status_code == 200, r.text
    return r.json()


def stock_of(api, dish_id):
    return get_dish(api, dish_id)["stock"]


@pytest.fixture
def create_dish(api, staff_headers):
    """Factory: tạo món bằng API, ghi lại id, xóa hết sau test (kể cả khi test FAIL)."""
    created = []

    def _create(**changes):
        r = api.post("/dishes", json=dish_payload(**changes), headers=staff_headers)
        if r.status_code == 201:
            created.append(r.json()["id"])
        return r

    yield _create
    for dish_id in created:
        api.delete(f"/dishes/{dish_id}", headers=staff_headers)


@pytest.fixture
def new_dish(create_dish):
    """Một món mới: giá 10.000, tồn kho 10."""
    r = create_dish()
    assert r.status_code == 201, r.text
    return r.json()


# ---------- dữ liệu test: đơn hàng ----------
@pytest.fixture
def order(api, staff_headers, new_dish):
    """Factory: đặt món (mặc định 1 suất new_dish); sau test STAFF hủy các đơn còn PENDING.

    Phụ thuộc new_dish -> create_dish nên đơn được hủy TRƯỚC, món được xóa SAU (không vướng DISH_IN_USE).
    """
    created = []

    def _order(headers, items=None):
        body = {"items": [{"dish_id": new_dish["id"], "quantity": 1}] if items is None else items}
        r = api.post("/orders", json=body, headers=headers)
        if r.status_code == 201:
            created.append(r.json()["id"])
        return r

    yield _order
    for order_id in created:
        api.post(f"/orders/{order_id}/cancel", headers=staff_headers)   # đơn không còn PENDING -> 409, bỏ qua


@pytest.fixture
def set_status(api, staff_headers):
    """STAFF chuyển đơn lần lượt qua các trạng thái, bước nào hỏng thì dừng ngay."""

    def _set(order_id, *statuses):
        for status in statuses:
            r = api.patch(f"/orders/{order_id}/status", json={"status": status}, headers=staff_headers)
            assert r.status_code == 200, r.text

    return _set
