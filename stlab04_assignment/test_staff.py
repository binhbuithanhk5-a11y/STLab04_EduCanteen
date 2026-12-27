"""API test REQ-04 đến REQ-07: đăng nhập, phân quyền STAFF, tạo/sửa/xóa món."""
import uuid

import pytest
from jsonschema import validate

from conftest import account, dish_payload, get_dish
from schemas import DISH, ERROR, LOGIN

FIELDS = ("name", "category", "price", "stock")


def total_dishes(api):
    return api.get("/dishes").json()["total"]


class TestReq04Login:
    @pytest.mark.parametrize("role, expected", [("STAFF", "STAFF"), ("SV1", "STUDENT")])
    def test_positive_login_returns_token(self, api, role, expected):
        r = api.post("/auth/login", json=account(role))
        assert r.status_code == 200
        validate(r.json(), LOGIN)
        assert r.json()["role"] == expected

    def test_negative_wrong_password_returns_401(self, api):
        r = api.post("/auth/login", json={**account("SV1"), "password": "sai"})
        api.post("/auth/login", json=account("SV1"))        # dọn: đăng nhập đúng để bộ đếm lần sai về 0
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"
        assert "access_token" not in r.json()

    def test_negative_unknown_email_returns_401(self, api):
        r = api.post("/auth/login", json={"email": f"{uuid.uuid4().hex}@test.local", "password": "sai"})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"

    @pytest.mark.parametrize("body, field", [
        ({"email": "a@test.local"}, "password"),
        ({"password": "x"}, "email"),
        ({}, "email"),
        ({"email": 123, "password": "x"}, "email"),
        ({"email": "a@test.local", "password": None}, "password"),
    ], ids=["no-password", "no-email", "empty", "email-number", "password-null"])
    def test_negative_missing_or_wrong_type_returns_422(self, api, body, field):
        r = api.post("/auth/login", json=body)
        assert r.status_code == 422
        assert r.json()["error"]["field"] == field

    def test_edge_two_wrong_then_correct_resets_counter(self, api):
        sv2 = account("SV2")
        attempts = ["sai", "sai", sv2["password"]] * 2       # 4 lần sai nhưng không có 3 lần LIÊN TIẾP
        codes = [api.post("/auth/login", json={**sv2, "password": p}).status_code for p in attempts]
        assert codes == [401, 401, 200] * 2

    def test_edge_fourth_attempt_after_three_wrong_is_blocked(self, api):
        sv3 = account("SV3")                                 # tài khoản riêng: test này khóa tài khoản
        codes = [api.post("/auth/login", json={**sv3, "password": "sai"}).status_code for _ in range(3)]
        r = api.post("/auth/login", json=sv3)                # lần 4: mật khẩu đúng vẫn bị chặn
        assert codes == [401] * 3
        assert r.status_code == 429
        assert "access_token" not in r.json()


class TestReq05StaffOnly:
    """Mỗi test gửi request bị từ chối rồi GET lại để chắc chắn dữ liệu KHÔNG đổi."""

    @staticmethod
    def send(api, method, dish, headers=None):
        path = "/dishes" if method == "POST" else f"/dishes/{dish['id']}"
        body = {"POST": dish_payload(), "PATCH": {"price": 99_000}, "DELETE": None}[method]
        return api.request(method, path, json=body, headers=headers)

    @staticmethod
    def assert_nothing_changed(api, dish, total):
        r = api.get(f"/dishes/{dish['id']}")
        assert r.status_code == 200, "Món đã bị xóa dù request bị từ chối"
        assert {k: r.json()[k] for k in FIELDS} == {k: dish[k] for k in FIELDS}
        assert total_dishes(api) == total

    @pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
    def test_negative_no_token_returns_401(self, api, new_dish, method):
        total = total_dishes(api)
        r = self.send(api, method, new_dish)
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "UNAUTHORIZED"
        self.assert_nothing_changed(api, new_dish, total)

    @pytest.mark.parametrize("value", ["Bearer abc123", "abc123", "Bearer "], ids=["unknown", "no-scheme", "empty"])
    def test_negative_bad_token_returns_401(self, api, new_dish, value):
        total = total_dishes(api)
        r = self.send(api, "DELETE", new_dish, {"Authorization": value})
        assert r.status_code == 401
        self.assert_nothing_changed(api, new_dish, total)

    @pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
    def test_negative_student_token_returns_403(self, api, new_dish, sv1_headers, method):
        total = total_dishes(api)
        r = self.send(api, method, new_dish, sv1_headers)
        assert r.status_code == 403, f"STUDENT {method} -> {r.status_code}"
        assert r.json()["error"]["code"] == "FORBIDDEN"
        self.assert_nothing_changed(api, new_dish, total)

    def test_positive_staff_token_is_accepted(self, api, new_dish, staff_headers):
        r = self.send(api, "PATCH", new_dish, staff_headers)
        assert r.status_code == 200
        assert get_dish(api, new_dish["id"])["price"] == 99_000


class TestReq06CreateDish:
    def test_positive_create_returns_201_and_location(self, api, staff_headers, create_dish):
        body = dish_payload(category="DRINK", price=25_000, stock=7)     # Arrange
        r = create_dish(**body)                                          # Act
        assert r.status_code == 201                                      # 1. status
        created = r.json()
        assert r.headers["Location"] == f"/dishes/{created['id']}"       # 2. header
        assert {k: created[k] for k in FIELDS} == body                   # 3. giá trị
        validate(created, DISH)                                          # 4. schema
        assert r.elapsed.total_seconds() < 0.5                           # 5. thời gian
        assert api.get(r.headers["Location"]).json() == created          # state: đã lưu thật trên server

    @pytest.mark.parametrize("changes", [
        {"price": 1_000}, {"price": 200_000}, {"stock": 0}, {"stock": 500}, {"name": 2}, {"name": 60},
    ], ids=lambda c: "-".join(f"{k}-{v}" for k, v in c.items()))
    def test_edge_boundary_values_are_accepted(self, api, create_dish, changes):
        if "name" in changes:                                            # số = độ dài tên cần thử
            changes = {"name": uuid.uuid4().hex.ljust(60, "x")[:changes["name"]]}
        r = create_dish(**changes)
        assert r.status_code == 201, r.text
        field, value = next(iter(changes.items()))
        assert get_dish(api, r.json()["id"])[field] == value

    @pytest.mark.parametrize("changes, field", [
        ({"name": "a"}, "name"), ({"name": "x" * 61}, "name"), ({"name": "   "}, "name"), ({"name": 123}, "name"),
        ({"category": "PIZZA"}, "category"), ({"category": ["RICE"]}, "category"),
        ({"price": 999}, "price"), ({"price": 201_000}, "price"), ({"price": 1_500}, "price"),
        ({"price": 0}, "price"), ({"price": "25000"}, "price"), ({"price": 25_000.0}, "price"),
        ({"stock": -1}, "stock"), ({"stock": 501}, "stock"), ({"stock": 2.5}, "stock"), ({"stock": True}, "stock"),
    ], ids=["name-1", "name-61", "name-blank", "name-number", "category-unknown", "category-list",
            "price-999", "price-201000", "price-1500", "price-0", "price-text", "price-float",
            "stock-minus1", "stock-501", "stock-decimal", "stock-bool"])
    def test_negative_invalid_field_returns_422(self, api, create_dish, changes, field):
        total = total_dishes(api)
        r = create_dish(**changes)
        assert r.status_code == 422
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("VALIDATION_ERROR", field)
        assert total_dishes(api) == total                                # không tạo món

    @pytest.mark.parametrize("field", FIELDS)
    def test_negative_missing_field_returns_422(self, api, staff_headers, field):
        body = dish_payload()
        del body[field]
        r = api.post("/dishes", json=body, headers=staff_headers)
        assert (r.status_code, r.json()["error"]["field"]) == (422, field)

    @pytest.mark.parametrize("name", ["Cơm gà xối mỡ", "cơm gà xối mỡ", "CƠM GÀ XỐI MỠ"], ids=["same", "lower", "upper"])
    def test_negative_duplicate_name_returns_409(self, api, create_dish, name):
        total = total_dishes(api)
        r = create_dish(name=name)
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "DUPLICATE_NAME"
        assert total_dishes(api) == total

    @pytest.mark.parametrize("content_type, data, status, code", [
        ("application/json", '{"name": "Chè", ', 400, "INVALID_JSON"),
        ("text/plain", "name=Che", 415, "UNSUPPORTED_MEDIA_TYPE"),
    ], ids=["broken-json", "not-json"])
    def test_negative_unreadable_body_is_rejected(self, api, staff_headers, content_type, data, status, code):
        r = api.post("/dishes", data=data.encode(), headers={**staff_headers, "Content-Type": content_type})
        assert r.status_code == status
        assert r.json()["error"]["code"] == code


class TestReq07UpdateDeleteDish:
    @pytest.mark.parametrize("changes", [{"price": 45_000}, {"stock": 0}, {"category": "RICE"}],
                             ids=["price", "stock", "category"])
    def test_positive_patch_changes_only_given_field(self, api, staff_headers, new_dish, changes):
        r = api.patch(f"/dishes/{new_dish['id']}", json=changes, headers=staff_headers)
        assert r.status_code == 200
        expected = {k: changes.get(k, new_dish[k]) for k in FIELDS}
        saved = get_dish(api, new_dish["id"])
        assert {k: saved[k] for k in FIELDS} == expected

    @pytest.mark.parametrize("changes, field", [({"price": 1_500}, "price"), ({"stock": -1}, "stock")],
                             ids=["price", "stock"])
    def test_negative_patch_invalid_value_returns_422(self, api, staff_headers, new_dish, changes, field):
        r = api.patch(f"/dishes/{new_dish['id']}", json=changes, headers=staff_headers)
        assert (r.status_code, r.json()["error"]["field"]) == (422, field)
        assert get_dish(api, new_dish["id"]) == new_dish                 # không đổi

    def test_positive_delete_returns_204_then_404(self, api, staff_headers, new_dish):
        r = api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers)
        assert r.status_code == 204
        assert r.content == b""                                          # 204: không có body
        assert api.get(f"/dishes/{new_dish['id']}").status_code == 404   # state: món đã mất

    @pytest.mark.parametrize("method", ["PATCH", "DELETE"])
    def test_negative_unknown_dish_returns_404(self, api, staff_headers, method):
        r = api.request(method, "/dishes/9999", json={"price": 10_000}, headers=staff_headers)
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"

    def test_negative_dish_in_pending_order_returns_409(self, api, staff_headers, sv1_headers, new_dish, order):
        assert order(sv1_headers).status_code == 201
        r = api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers)
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "DISH_IN_USE"
        assert api.get(f"/dishes/{new_dish['id']}").status_code == 200   # state: món vẫn còn

    def test_edge_dish_can_be_deleted_after_order_leaves_pending(self, api, staff_headers, sv1_headers,
                                                                 new_dish, order, set_status):
        set_status(order(sv1_headers).json()["id"], "PREPARING")
        r = api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers)
        assert r.status_code == 204
        assert api.get(f"/dishes/{new_dish['id']}").status_code == 404
