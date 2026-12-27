"""Code gốc A, C, D của mục 4.1, giữ nguyên để tái hiện vấn đề (B gọi địa chỉ ngoài nên không chạy)."""


def test_create_dish(api, staff_headers):                           # A
    r = api.post("/dishes", json={"name": "Chè đậu", "category": "SNACK", "price": 12000, "stock": 5},
                 headers=staff_headers)
    assert r.ok


order_id = None


def test_create_order(api, sv1_headers):                            # C
    global order_id
    order_id = api.post("/orders", json={"items": [{"dish_id": 1, "quantity": 1}]}, headers=sv1_headers).json()["id"]


def test_cancel_order(api, sv1_headers):                            # C
    assert api.post(f"/orders/{order_id}/cancel", headers=sv1_headers).status_code == 200


def test_order_total(api, sv1_headers):                             # D
    r = api.post("/orders", json={"items": [{"dish_id": 1, "quantity": 2}, {"dish_id": 6, "quantity": 1}]},
                 headers=sv1_headers)
    body = r.json()
    assert body["total"] == sum(line["line_total"] for line in body["items"])
