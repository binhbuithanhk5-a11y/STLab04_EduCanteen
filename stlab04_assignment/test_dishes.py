"""API test REQ-01 đến REQ-03. Quy ước: lớp TestReqNN..., hàm test_positive_/negative_/edge_..."""
import pytest
from jsonschema import validate

from conftest import get_dish
from schemas import DISH, DISH_PAGE, ERROR


def ids(response):
    return [d["id"] for d in response.json()["items"]]


class TestReq01Pagination:
    def test_positive_default_page_has_5_items(self, api):
        r = api.get("/dishes")                                          # Act
        assert r.status_code == 200                                     # 1. status
        body = r.json()
        validate(body, DISH_PAGE)                                       # 4. schema
        assert (body["page"], body["limit"], len(body["items"])) == (1, 5, 5)
        assert (body["total"], body["total_pages"]) == (10, 2)          # 3. giá trị: dữ liệu gốc có 10 món

    def test_positive_second_page_continues_first(self, api):
        first = api.get("/dishes", params={"page": 1, "limit": 4})
        second = api.get("/dishes", params={"page": 2, "limit": 4})
        assert ids(first) == [1, 2, 3, 4]
        assert ids(second) == [5, 6, 7, 8]

    @pytest.mark.parametrize("page, limit, count, total_pages", [
        (1, 1, 1, 10),       # mép dưới của limit
        (1, 20, 10, 1),      # mép trên của limit
        (2, 5, 5, 2),        # trang cuối vừa đủ
        (4, 3, 1, 4),        # trang cuối thiếu: 10 = 3 + 3 + 3 + 1
    ])
    def test_edge_limit_bounds_and_last_page(self, api, page, limit, count, total_pages):
        r = api.get("/dishes", params={"page": page, "limit": limit})
        assert r.status_code == 200
        assert (len(r.json()["items"]), r.json()["total_pages"]) == (count, total_pages)

    def test_edge_page_after_last_is_empty(self, api):
        r = api.get("/dishes", params={"page": 99})
        assert r.status_code == 200
        assert (r.json()["items"], r.json()["total"]) == ([], 10)

    @pytest.mark.parametrize("params, field", [
        ({"limit": 0}, "limit"),
        ({"limit": 21}, "limit"),
        ({"limit": -1}, "limit"),
        ({"page": 0}, "page"),
        ({"page": -1}, "page"),
        ({"page": "abc"}, "page"),
    ])
    def test_negative_param_out_of_range_returns_422(self, api, params, field):
        r = api.get("/dishes", params=params)
        assert r.status_code == 422
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("INVALID_PARAM", field)

    @pytest.mark.parametrize("limit", ["abc", "", "1.5"], ids=["text", "empty", "decimal"])
    def test_negative_limit_not_integer_returns_422(self, api, limit):
        r = api.get("/dishes", params={"limit": limit})
        assert r.status_code == 422
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("INVALID_PARAM", "limit")


class TestReq02Filter:
    @pytest.mark.parametrize("category, expected", [
        ("RICE", [1, 2]), ("NOODLE", [3, 4, 5]), ("DRINK", [6, 7, 8]), ("SNACK", [9, 10]),
    ])
    def test_positive_filter_by_category(self, api, category, expected):
        r = api.get("/dishes", params={"category": category})
        assert r.status_code == 200
        assert (ids(r), r.json()["total"]) == (expected, len(expected))

    @pytest.mark.parametrize("category", ["rice", "Rice", "rIcE"])
    def test_edge_category_ignores_case(self, api, category):
        r = api.get("/dishes", params={"category": category})
        assert r.status_code == 200
        assert ids(r) == [1, 2]

    def test_positive_available_true_hides_sold_out_dish(self, api):
        r = api.get("/dishes", params={"available": "true", "limit": 20})
        assert r.status_code == 200
        assert ids(r) == [1, 2, 3, 4, 5, 6, 7, 9, 10]                    # món 8 (Nước cam) có stock 0
        assert all(d["stock"] > 0 for d in r.json()["items"])

    def test_positive_category_combined_with_available(self, api):
        r = api.get("/dishes", params={"category": "DRINK", "available": "true"})
        assert (ids(r), r.json()["total"]) == ([6, 7], 2)

    def test_edge_stock_0_and_1_around_available_boundary(self, api, create_dish):
        sold_out, last_one = create_dish(stock=0).json()["id"], create_dish(stock=1).json()["id"]
        found = ids(api.get("/dishes", params={"available": "true", "limit": 20}))
        assert sold_out not in found
        assert last_one in found

    @pytest.mark.parametrize("category", ["PIZZA", "RICE,DRINK"])
    def test_negative_unknown_category_returns_422(self, api, category):
        r = api.get("/dishes", params={"category": category})
        assert r.status_code == 422
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == ("INVALID_PARAM", "category")


class TestReq03DishDetail:
    def test_positive_detail_matches_schema_and_seed(self, api):
        r = api.get("/dishes/1")
        assert r.status_code == 200
        assert r.headers["Content-Type"].startswith("application/json")
        validate(r.json(), DISH)
        assert r.json() == {"id": 1, "name": "Cơm gà xối mỡ", "category": "RICE", "price": 35_000,
                            "stock": 20, "available": True}

    @pytest.mark.parametrize("stock, available", [(0, False), (1, True)])
    def test_edge_available_follows_stock(self, api, create_dish, stock, available):
        dish_id = create_dish(stock=stock).json()["id"]                  # Arrange
        body = get_dish(api, dish_id)                                    # Act
        assert (body["stock"], body["available"]) == (stock, available)  # Assert: available = (stock > 0)

    def test_negative_sold_out_seed_dish_is_not_available(self, api):
        body = get_dish(api, 8)                                          # Nước cam, stock 0
        assert (body["stock"], body["available"]) == (0, False)

    @pytest.mark.parametrize("dish_id", [0, 9999])
    def test_negative_unknown_id_returns_404(self, api, dish_id):
        r = api.get(f"/dishes/{dish_id}")
        assert r.status_code == 404
        validate(r.json(), ERROR)
        assert r.json()["error"]["code"] == "DISH_NOT_FOUND"

    @pytest.mark.parametrize("raw_id", ["abc", "-1", "1.5"])
    def test_negative_id_not_a_number_returns_422(self, api, raw_id):
        r = api.get(f"/dishes/{raw_id}")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "INVALID_PARAM"
