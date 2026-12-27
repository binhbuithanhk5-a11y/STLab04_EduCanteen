"""Test cho hai đề xuất ở Phần 3: Idempotency-Key (3.1) và giảm giá 10% (3.8). Chạy trên canteen_api_proposal."""
import uuid

import pytest

from conftest import stock_of


@pytest.fixture
def place(api, sv1_headers, sv2_headers, staff_headers, new_dish):
    """Đặt new_dish kèm Idempotency-Key; sau test hủy mọi đơn đã tạo."""
    created = set()

    def _place(quantity, key=None, headers=sv1_headers):
        headers = {**headers, "Idempotency-Key": key} if key else headers
        r = api.post("/orders", json={"items": [{"dish_id": new_dish["id"], "quantity": quantity}]}, headers=headers)
        if r.status_code == 201:
            created.add(r.json()["id"])
        return r

    yield _place
    for order_id in created:
        api.post(f"/orders/{order_id}/cancel", headers=staff_headers)


class TestIdempotencyKey:
    def test_same_key_same_body_creates_one_order(self, api, new_dish, place):
        key = uuid.uuid4().hex
        first, second = place(2, key), place(2, key)
        assert (first.status_code, second.status_code) == (201, 201)
        assert first.json() == second.json()                      # cùng một đơn
        assert stock_of(api, new_dish["id"]) == 8                 # kho chỉ trừ một lần

    def test_same_key_different_body_returns_422(self, api, new_dish, place):
        key = uuid.uuid4().hex
        place(2, key)
        r = place(3, key)
        assert (r.status_code, r.json()["error"]["code"]) == (422, "IDEMPOTENCY_KEY_REUSED")
        assert stock_of(api, new_dish["id"]) == 8

    def test_different_keys_create_two_orders(self, api, new_dish, place):
        first, second = place(2, uuid.uuid4().hex), place(2, uuid.uuid4().hex)
        assert first.json()["id"] != second.json()["id"]
        assert stock_of(api, new_dish["id"]) == 6

    def test_key_is_scoped_to_student(self, sv2_headers, place):
        key = uuid.uuid4().hex
        first, second = place(1, key), place(1, key, sv2_headers)
        assert (first.json()["student_id"], second.json()["student_id"]) == (1, 2)


@pytest.mark.parametrize("price, subtotal, discount, total", [
    (99_000, 99_000, 0, 99_000),             # ngay dưới mép
    (100_000, 100_000, 10_000, 90_000),      # đúng mép: "từ 100.000đ"
    (101_000, 101_000, 10_100, 90_900),      # ngay trên mép
])
def test_discount_boundary(api, sv1_headers, staff_headers, create_dish, price, subtotal, discount, total):
    dish = create_dish(price=price).json()["id"]
    body = api.post("/orders", json={"items": [{"dish_id": dish, "quantity": 1}]}, headers=sv1_headers).json()
    api.post(f"/orders/{body['id']}/cancel", headers=staff_headers)
    assert (body["subtotal"], body["discount"], body["total"]) == (subtotal, discount, total)


def test_cancel_discounted_order_returns_all_stock(api, sv1_headers, new_dish, place):
    r = place(10)                                                 # 10 × 10.000 = 100.000: được giảm giá
    assert (r.json()["discount"], stock_of(api, new_dish["id"])) == (10_000, 0)
    cancelled = api.post(f"/orders/{r.json()['id']}/cancel", headers=sv1_headers)
    assert (cancelled.status_code, cancelled.json()["status"]) == (200, "CANCELLED")
    assert stock_of(api, new_dish["id"]) == 10                    # giảm giá không ảnh hưởng tồn kho
