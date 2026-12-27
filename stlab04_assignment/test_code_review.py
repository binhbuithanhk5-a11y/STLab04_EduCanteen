"""Bản viết lại của bốn đoạn code ở mục 4.1."""
from jsonschema import validate

from conftest import get_dish, stock_of
from schemas import DISH


def test_a_create_dish(api, create_dish):
    """A: status chính xác, tên không trùng, fixture tự dọn, kiểm tra body và state."""
    r = create_dish(category="SNACK", price=12_000, stock=5)
    assert r.status_code == 201
    validate(r.json(), DISH)
    assert (r.json()["price"], r.json()["stock"]) == (12_000, 5)
    assert get_dish(api, r.json()["id"]) == r.json()


def test_b_staff_can_patch(api, staff_headers, new_dish):
    """B: base URL, timeout, token đều từ fixture; sửa món riêng của test, không đụng món 1."""
    r = api.patch(f"/dishes/{new_dish['id']}", json={"stock": 0}, headers=staff_headers)
    assert r.status_code == 200
    saved = get_dish(api, new_dish["id"])
    assert (saved["stock"], saved["available"], saved["price"]) == (0, False, new_dish["price"])


def test_c_cancel_order(api, sv1_headers, new_dish, order):
    """C: test tự tạo đơn bằng fixture nên chạy riêng hay đảo thứ tự đều được."""
    created = order(sv1_headers).json()
    r = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
    assert (r.status_code, r.json()["status"]) == (200, "CANCELLED")
    assert stock_of(api, new_dish["id"]) == new_dish["stock"]


def test_d_order_total(sv1_headers, order):
    """D: expected tính từ dữ liệu gốc, không lấy từ response. 2 × 35.000 + 1 × 15.000 = 85.000."""
    r = order(sv1_headers, [{"dish_id": 1, "quantity": 2}, {"dish_id": 6, "quantity": 1}])
    assert r.status_code == 201
    assert [(x["unit_price"], x["line_total"]) for x in r.json()["items"]] == [(35_000, 70_000), (15_000, 15_000)]
    assert r.json()["total"] == 85_000
