"""Bộ test 'chỉ kiểm tra mã trạng thái': nhìn xanh nhưng bỏ sót lỗi. Chỉ dùng để so sánh, không tính vào bài."""


class TestStatusOnly:
    def test_list(self, api):
        assert api.get("/dishes").status_code == 200

    def test_detail(self, api):
        assert api.get("/dishes/1").status_code == 200

    def test_create(self, create_dish):
        assert create_dish().status_code == 201

    def test_order(self, order, sv1_headers):
        assert order(sv1_headers).status_code == 201

    def test_cancel(self, api, order, sv1_headers):
        created = order(sv1_headers).json()
        assert api.post(f"/orders/{created['id']}/cancel", headers=sv1_headers).status_code == 200

    def test_delete(self, api, new_dish, staff_headers):
        assert api.delete(f"/dishes/{new_dish['id']}", headers=staff_headers).status_code == 204
