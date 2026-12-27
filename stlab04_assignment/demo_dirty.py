"""Ví dụ SAI cho 3.7: test để lại đơn PENDING và làm khóa SV1. Chỉ dùng để tái hiện."""
import pytest

from conftest import account


def test_a_order_dish_9(api, sv1_headers):                          # tạo đơn trên món gốc, không dọn
    r = api.post("/orders", json={"items": [{"dish_id": 9, "quantity": 1}]}, headers=sv1_headers)
    assert r.status_code == 201


def test_b_delete_dish_9(api, staff_headers):                       # đỏ nếu test_a chạy trước: DISH_IN_USE
    assert api.delete("/dishes/9", headers=staff_headers).status_code == 204


@pytest.mark.parametrize("attempt", [1, 2, 3])
def test_c_wrong_password(api, attempt):                            # sai 3 lần liên tiếp bằng SV1: khóa SV1
    assert api.post("/auth/login", json={**account("SV1"), "password": "sai"}).status_code == 401
