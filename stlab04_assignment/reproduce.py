"""Gửi lại bằng tay request của từng FAIL (không dùng pytest) và in expected / actual."""
import os

import requests

from conftest import account


def reproduce(base):
    def call(method, path, headers=None, **kwargs):
        return requests.request(method, base + path, headers=headers, timeout=5, **kwargs)

    def login(role):
        return {"Authorization": "Bearer " + call("POST", "/auth/login", json=account(role)).json()["access_token"]}

    def dish(name, stock):
        body = {"name": f"{name} {os.urandom(3).hex()}", "category": "SNACK", "price": 10_000, "stock": stock}
        return call("POST", "/dishes", staff, json=body).json()["id"]

    def stock(dish_id):
        return call("GET", f"/dishes/{dish_id}").json()["stock"]

    def brief(r):
        return f"{r.status_code} {r.json()['error']['code']}" if r.status_code >= 400 else str(r.status_code)

    staff, sv1, sv2 = login("STAFF"), login("SV1"), login("SV2")
    rows = []

    def add(defect, request, expected, actual):
        rows.append({"defect": defect, "request": request, "expected": expected, "actual": actual,
                     "đúng requirement": "ĐÚNG" if expected == actual else "SAI"})

    d = call("GET", "/dishes/8").json()
    add("DEF-01", "GET /dishes/8", "stock 0, available False", f"stock {d['stock']}, available {d['available']}")

    for limit in ("abc", ""):
        add("DEF-02", f"GET /dishes?limit={limit}", "422 INVALID_PARAM", brief(call("GET", f"/dishes?limit={limit}")))

    x = dish("Xóa thử", 5)
    r = call("DELETE", f"/dishes/{x}", sv1)
    add("DEF-03", "SV1: DELETE /dishes/{id}, rồi GET lại", "403 FORBIDDEN; GET 200",
        f"{brief(r)}; GET {call('GET', f'/dishes/{x}').status_code}")

    a, b = dish("Đủ hàng", 10), dish("Thiếu hàng", 1)
    r = call("POST", "/orders", sv1, json={"items": [{"dish_id": a, "quantity": 3}, {"dish_id": b, "quantity": 2}]})
    add("DEF-04", "SV1: POST /orders [A × 3 (kho 10), B × 2 (kho 1)]", "409 OUT_OF_STOCK; kho A 10, B 1",
        f"{brief(r)}; kho A {stock(a)}, B {stock(b)}")

    c = dish("Của SV1", 10)
    items = {"items": [{"dish_id": c, "quantity": 2}]}
    oid = call("POST", "/orders", sv1, json=items).json()["id"]
    r = call("POST", f"/orders/{oid}/cancel", sv2)
    add("DEF-05", "SV2: POST /orders/{đơn của SV1}/cancel, rồi SV1 GET lại", "403 FORBIDDEN; đơn PENDING",
        f"{brief(r)}; đơn {call('GET', f'/orders/{oid}', sv1).json()['status']}")

    for body in ({"status": None}, {}):
        oid = call("POST", "/orders", sv1, json=items).json()["id"]
        for status in ("PREPARING", "DONE"):
            call("PATCH", f"/orders/{oid}/status", staff, json={"status": status})
        r = call("PATCH", f"/orders/{oid}/status", staff, json=body)
        add("DEF-06", f"STAFF: PATCH /orders/{{đơn DONE}}/status {body}", "409 INVALID_TRANSITION; đơn DONE",
            f"{brief(r)}; đơn {call('GET', f'/orders/{oid}', sv1).json()['status']}")

    add("DEF-07", "GET /dishes/² (%C2%B2)", "422 INVALID_PARAM", brief(call("GET", "/dishes/%C2%B2")))
    add("DEF-07", "GET /dishes/999...9 (5000 chữ số)", "422 INVALID_PARAM", brief(call("GET", "/dishes/" + "9" * 5000)))

    s = dish("Surrogate", 5)
    r = call("PATCH", f"/dishes/{s}", staff, json={"name": "\ud800\ud800"})
    add("DEF-08", 'STAFF: PATCH /dishes/{id} {"name": "\\ud800\\ud800"}, rồi GET /dishes?limit=20',
        "422 VALIDATION_ERROR; GET 200", f"{brief(r)}; GET {call('GET', '/dishes?limit=20').status_code}")
    call("DELETE", f"/dishes/{s}", staff)

    r = call("POST", "/auth/login", {"Content-Type": "application/json"}, data="[" * 100_000)
    add("DEF-09", "POST /auth/login, body = '[' × 100.000", "400 INVALID_JSON", brief(r))
    return rows
