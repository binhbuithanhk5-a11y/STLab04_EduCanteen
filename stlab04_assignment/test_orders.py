"""API test REQ-08 đến REQ-12: đặt món, tồn kho, quyền sở hữu đơn, trạng thái và hợp đồng chung."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from jsonschema import validate

from conftest import ApiClient, stock_of
from schemas import ERROR, ORDER


def line(dish_id, quantity=1):
    return {"dish_id": dish_id, "quantity": quantity}


class TestReq08CreateOrder:
    def test_positive_order_returns_201_with_correct_total(self, api, sv1_headers, create_dish, order):
        a, b = create_dish(price=35_000).json(), create_dish(price=15_000).json()
        r = order(sv1_headers, [line(a["id"], 2), line(b["id"], 3)])
        assert r.status_code == 201
        body = r.json()
        validate(body, ORDER)
        assert r.headers["Location"] == f"/orders/{body['id']}"
        assert (body["status"], body["student_id"]) == ("PENDING", 1)
        assert body["items"] == [
            {"dish_id": a["id"], "quantity": 2, "unit_price": 35_000, "line_total": 70_000},
            {"dish_id": b["id"], "quantity": 3, "unit_price": 15_000, "line_total": 45_000},
        ]
        assert body["total"] == 115_000                       # tính tay: 2 × 35.000 + 3 × 15.000
        assert datetime.fromisoformat(body["created_at"]).tzinfo is not None
        assert api.get(r.headers["Location"], headers=sv1_headers).json() == body      # đã lưu thật

    @pytest.mark.parametrize("quantity, total", [(1, 10_000), (10, 100_000)])
    def test_edge_quantity_bounds_are_accepted(self, sv1_headers, new_dish, order, quantity, total):
        r = order(sv1_headers, [line(new_dish["id"], quantity)])
        assert r.status_code == 201
        assert r.json()["total"] == total

    def test_edge_five_lines_are_accepted(self, sv1_headers, create_dish, order):
        dishes = [create_dish(price=p * 1_000).json()["id"] for p in (1, 2, 3, 4, 5)]
        r = order(sv1_headers, [line(d) for d in dishes])
        assert r.status_code == 201
        assert (len(r.json()["items"]), r.json()["total"]) == (5, 15_000)

    @pytest.mark.parametrize("items", [
        [], [line(i) for i in (1, 2, 3, 4, 5, 6)], [line(1), line(1)],
        [line(1, 0)], [line(1, 11)], [line(1, "2")], [line(1, 1.5)], [line(1, True)],
        [{"dish_id": 1}], [line("1")], "1x2", [None],
    ], ids=["empty", "six-lines", "duplicate-dish", "qty-0", "qty-11", "qty-text", "qty-decimal", "qty-bool",
            "no-qty", "dish-id-text", "items-text", "line-null"])
    def test_negative_invalid_items_returns_422(self, api, sv1_headers, order, items):
        before = stock_of(api, 1)
        r = order(sv1_headers, items)
        assert r.status_code == 422
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("VALIDATION_ERROR", "items")
        assert stock_of(api, 1) == before                     # không trừ kho

    def test_negative_no_token_returns_401(self, api, new_dish, order):
        r = order(None)
        assert (r.status_code, r.json()["error"]["code"]) == (401, "UNAUTHORIZED")
        assert stock_of(api, new_dish["id"]) == 10

    def test_negative_staff_cannot_order_returns_403(self, api, staff_headers, new_dish, order):
        r = order(staff_headers)
        assert (r.status_code, r.json()["error"]["code"]) == (403, "FORBIDDEN")
        assert stock_of(api, new_dish["id"]) == 10


class TestReq09Stock:
    def test_positive_order_reduces_stock_exactly(self, api, sv1_headers, create_dish, order):
        a, b = create_dish(stock=10).json()["id"], create_dish(stock=7).json()["id"]
        assert order(sv1_headers, [line(a, 3), line(b, 2)]).status_code == 201
        assert (stock_of(api, a), stock_of(api, b)) == (7, 5)

    def test_edge_order_all_remaining_stock(self, api, sv1_headers, create_dish, order):
        dish = create_dish(stock=4).json()["id"]
        assert order(sv1_headers, [line(dish, 4)]).status_code == 201
        assert stock_of(api, dish) == 0

    @pytest.mark.parametrize("stock, quantity", [(4, 5), (0, 1)])
    def test_negative_over_stock_returns_409(self, api, sv1_headers, create_dish, order, stock, quantity):
        dish = create_dish(stock=stock).json()["id"]
        r = order(sv1_headers, [line(dish, quantity)])
        assert r.status_code == 409
        assert (r.json()["error"]["code"], r.json()["error"]["dish_id"]) == ("OUT_OF_STOCK", dish)
        assert stock_of(api, dish) == stock

    def test_negative_one_line_over_stock_keeps_all_stock(self, api, sv1_headers, create_dish, order):
        enough, short = create_dish(stock=10).json()["id"], create_dish(stock=1).json()["id"]   # Arrange
        r = order(sv1_headers, [line(enough, 3), line(short, 2)])                               # Act
        assert r.status_code == 409                                                             # Assert
        assert (r.json()["error"]["code"], r.json()["error"]["dish_id"]) == ("OUT_OF_STOCK", short)
        assert (stock_of(api, enough), stock_of(api, short)) == (10, 1)   # KHÔNG trừ kho món nào

    def test_negative_unknown_dish_keeps_all_stock(self, api, sv1_headers, new_dish, order):
        r = order(sv1_headers, [line(new_dish["id"], 3), line(999_999)])
        assert (r.status_code, r.json()["error"]["code"]) == (404, "DISH_NOT_FOUND")
        assert stock_of(api, new_dish["id"]) == 10

    def test_edge_unknown_dish_is_checked_before_stock(self, api, sv1_headers, create_dish, order):
        sold_out = create_dish(stock=0).json()["id"]
        r = order(sv1_headers, [line(sold_out), line(999_999)])           # đề bài: 404 kiểm tra trước 409
        assert (r.status_code, r.json()["error"]["code"]) == (404, "DISH_NOT_FOUND")

    def test_edge_two_students_race_for_last_item(self, api, sv1_headers, sv2_headers, create_dish, staff_headers):
        dish = create_dish(stock=1).json()["id"]

        def buy(headers):
            with ApiClient() as client:                                   # mỗi luồng một kết nối riêng
                return client.post("/orders", json={"items": [line(dish)]}, headers=headers)

        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(buy, [sv1_headers, sv2_headers]))
        left = stock_of(api, dish)
        for r in responses:                                               # dọn đơn trước khi assert
            if r.status_code == 201:
                api.post(f"/orders/{r.json()['id']}/cancel", headers=staff_headers)
        assert sorted(r.status_code for r in responses) == [201, 409]
        assert left == 0


class TestReq10OrderOwnership:
    @pytest.mark.parametrize("viewer", ["sv1_headers", "staff_headers"], ids=["owner", "staff"])
    def test_positive_owner_and_staff_can_view(self, api, request, sv1_headers, order, viewer):
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=request.getfixturevalue(viewer))
        assert r.status_code == 200
        validate(r.json(), ORDER)
        assert r.json() == created

    def test_negative_other_student_returns_403(self, api, sv1_headers, sv2_headers, order):
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=sv2_headers)      # SV2 đổi id trên URL
        assert r.status_code == 403
        assert set(r.json()) == {"error"}                                 # không lộ dữ liệu đơn

    @pytest.mark.parametrize("headers", [None, {"Authorization": "Bearer abc123"}], ids=["no-token", "bad-token"])
    def test_negative_without_valid_token_returns_401(self, api, sv1_headers, order, headers):
        created = order(sv1_headers).json()
        r = api.get(f"/orders/{created['id']}", headers=headers)
        assert (r.status_code, r.json()["error"]["code"]) == (401, "UNAUTHORIZED")

    def test_negative_unknown_order_returns_404(self, api, sv1_headers):
        r = api.get("/orders/999999", headers=sv1_headers)
        assert (r.status_code, r.json()["error"]["code"]) == (404, "ORDER_NOT_FOUND")


class TestReq11Cancel:
    @pytest.mark.parametrize("actor", ["sv1_headers", "staff_headers"], ids=["owner", "staff"])
    def test_positive_cancel_returns_stock(self, api, request, sv1_headers, create_dish, order, actor):
        a, b = create_dish(stock=10).json()["id"], create_dish(stock=5).json()["id"]
        created = order(sv1_headers, [line(a, 4), line(b, 5)]).json()
        assert (stock_of(api, a), stock_of(api, b)) == (6, 0)
        r = api.post(f"/orders/{created['id']}/cancel", headers=request.getfixturevalue(actor))
        assert (r.status_code, r.json()["status"]) == (200, "CANCELLED")
        assert (stock_of(api, a), stock_of(api, b)) == (10, 5)            # state: kho được trả lại
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "CANCELLED"

    def test_negative_other_student_cannot_cancel(self, api, sv1_headers, sv2_headers, new_dish, order):
        created = order(sv1_headers).json()
        r = api.post(f"/orders/{created['id']}/cancel", headers=sv2_headers)
        assert r.status_code == 403, f"SV2 hủy đơn của SV1 -> {r.status_code}"
        assert api.get(f"/orders/{created['id']}", headers=sv1_headers).json()["status"] == "PENDING"
        assert stock_of(api, new_dish["id"]) == 9                         # kho không bị trả lại

    def test_edge_cancel_twice_returns_stock_only_once(self, api, sv1_headers, new_dish, order):
        path = f"/orders/{order(sv1_headers).json()['id']}/cancel"
        assert api.post(path, headers=sv1_headers).status_code == 200
        r = api.post(path, headers=sv1_headers)
        assert (r.status_code, r.json()["error"]["code"]) == (409, "INVALID_STATUS")
        assert stock_of(api, new_dish["id"]) == 10                        # không cộng kho lần hai

    @pytest.mark.parametrize("steps", [["PREPARING"], ["PREPARING", "DONE"]], ids=["PREPARING", "DONE"])
    def test_negative_cancel_after_pending_returns_409(self, api, sv1_headers, new_dish, order, set_status, steps):
        created = order(sv1_headers).json()
        set_status(created["id"], *steps)
        r = api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers)
        assert (r.status_code, r.json()["error"]["code"]) == (409, "INVALID_STATUS")
        assert stock_of(api, new_dish["id"]) == 9

    def test_negative_no_token_returns_401(self, api, sv1_headers, new_dish, order):
        created = order(sv1_headers).json()
        r = api.post(f"/orders/{created['id']}/cancel")
        assert (r.status_code, r.json()["error"]["code"]) == (401, "UNAUTHORIZED")
        assert stock_of(api, new_dish["id"]) == 9

    def test_negative_unknown_order_returns_404(self, api, sv1_headers):
        r = api.post("/orders/999999/cancel", headers=sv1_headers)
        assert (r.status_code, r.json()["error"]["code"]) == (404, "ORDER_NOT_FOUND")


BAD_REQUESTS = {      # tên -> (method, path, body): client gửi sai thì phải 4xx, không bao giờ 5xx
    "limit-text": ("GET", "/dishes?limit=abc", None),
    "limit-empty": ("GET", "/dishes?limit=", None),
    "page-text": ("GET", "/dishes?page=abc", None),
    "page-superscript": ("GET", "/dishes?page=%C2%B2", None),              # ký tự ²
    "id-superscript": ("GET", "/dishes/%C2%B2", None),
    "id-20-digits": ("GET", "/dishes/" + "9" * 20, None),
    "id-5000-digits": ("GET", "/dishes/" + "9" * 5000, None),
    "login-list": ("POST", "/auth/login", []),
    "login-null": ("POST", "/auth/login", {"email": None, "password": None}),
    "order-no-token": ("POST", "/orders", {"items": None}),
}


class TestReq12StatusAndContract:
    def test_positive_pending_preparing_done(self, api, sv1_headers, staff_headers, order):
        path = f"/orders/{order(sv1_headers).json()['id']}"
        for status in ("PREPARING", "DONE"):
            r = api.patch(f"{path}/status", json={"status": status}, headers=staff_headers)
            assert r.status_code == 200
            assert api.get(path, headers=sv1_headers).json()["status"] == status

    @pytest.mark.parametrize("steps, body", [
        ([], {"status": "DONE"}),
        ([], {"status": "CANCELLED"}),
        (["PREPARING"], {"status": "PENDING"}),
        (["PREPARING", "DONE"], {"status": "PREPARING"}),
        (["PREPARING", "DONE"], {"status": None}),
        (["PREPARING", "DONE"], {}),
    ], ids=["PENDING-DONE", "PENDING-CANCELLED", "PREPARING-PENDING", "DONE-PREPARING", "DONE-null", "DONE-missing"])
    def test_negative_wrong_transition_returns_409(self, api, sv1_headers, staff_headers, order, set_status, steps, body):
        path = f"/orders/{order(sv1_headers).json()['id']}"
        set_status(path.split("/")[-1], *steps)
        r = api.patch(f"{path}/status", json=body, headers=staff_headers)
        assert r.status_code == 409, r.text
        assert r.json()["error"]["code"] == "INVALID_TRANSITION"
        assert api.get(path, headers=sv1_headers).json()["status"] == (["PENDING"] + steps)[-1]   # không đổi

    @pytest.mark.parametrize("who, status", [(None, 401), ("sv1_headers", 403)], ids=["no-token", "student"])
    def test_negative_only_staff_changes_status(self, api, request, sv1_headers, order, who, status):
        path = f"/orders/{order(sv1_headers).json()['id']}"
        headers = request.getfixturevalue(who) if who else None
        r = api.patch(f"{path}/status", json={"status": "PREPARING"}, headers=headers)
        assert r.status_code == status
        assert api.get(path, headers=sv1_headers).json()["status"] == "PENDING"

    @pytest.mark.parametrize("path", ["/dishes", "/dishes/1", "/dishes/9999", "/dishes?limit=999", "/orders/1"])
    def test_positive_responses_are_json(self, api, path):
        r = api.get(path)
        assert r.headers["Content-Type"].startswith("application/json")   # 2. header
        assert isinstance(r.json(), dict)

    @pytest.mark.parametrize("path", ["/dishes", "/dishes/1", "/dishes?category=RICE&available=true"])
    def test_edge_response_time_under_500ms(self, api, path):
        r = api.get(path)
        assert r.status_code == 200
        assert r.elapsed.total_seconds() < 0.5                             # 5. thời gian: ngưỡng của REQ-12

    @pytest.mark.parametrize("path", ["/dishes/9999", "/dishes/abc", "/dishes?page=0", "/dishes?limit=abc", "/orders/1"])
    def test_negative_error_body_is_safe(self, api, path):
        r = api.get(path)
        validate(r.json(), ERROR)
        assert "Traceback" not in r.text and 'File "' not in r.text        # không lộ thông tin nội bộ

    @pytest.mark.parametrize("name", BAD_REQUESTS)
    def test_negative_bad_request_never_returns_5xx(self, api, name):
        method, path, body = BAD_REQUESTS[name]
        r = api.request(method, path, json=body)
        assert 400 <= r.status_code < 500, f"{name} -> {r.status_code}"
        validate(r.json(), ERROR)

    def test_negative_deeply_nested_json_returns_4xx(self, api):
        r = api.post("/auth/login", data="[" * 100_000, headers={"Content-Type": "application/json"})
        assert r.status_code == 400, r.text                                # JSON hỏng -> 400
        assert r.json()["error"]["code"] == "INVALID_JSON"

    def test_negative_invalid_unicode_name_does_not_break_menu(self, api, staff_headers, new_dish):
        r = api.patch(f"/dishes/{new_dish['id']}", json={"name": "\ud800\ud800"}, headers=staff_headers)
        menu = api.get("/dishes", params={"limit": 20})                    # state: thực đơn vẫn đọc được
        assert (r.status_code, menu.status_code) == (422, 200)
        assert r.json()["error"]["field"] == "name"
