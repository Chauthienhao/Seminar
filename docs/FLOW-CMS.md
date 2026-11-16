# Flow đăng nhập CMS và quản lý hiện vật

Tài liệu này mô tả các luồng hiện có trong giao diện React và API FastAPI.

## Đăng nhập CMS

1. Nhân viên mở `/admin`. `AdminDashboard` đọc token `museum_admin_token` từ `sessionStorage`. Nếu chưa có token, giao diện hiển thị form đăng nhập.
2. Nhân viên nhập tên đăng nhập và mật khẩu. Trình duyệt gửi `POST /api/admin/login` với JSON `{ username, password }`; request đăng nhập không cần token.
3. Backend giới hạn số lần thử theo IP, tìm tài khoản trong bảng `admins`, kiểm tra mật khẩu bcrypt và vai trò. Chỉ `SUPER_ADMIN` hoặc `STAFF` được vào CMS. Sai thông tin hoặc không đủ quyền thì API trả `401`.
4. Nếu hợp lệ, backend cập nhật `last_login`, tạo JWT có `sub`, `role` và thời hạn theo cấu hình (mặc định 120 phút), rồi trả `access_token`.
5. Frontend lưu JWT trong `sessionStorage`, sau đó hiển thị khung quản trị. `GET /api/admin/me` xác nhận tài khoản hiện tại; các request CMS tiếp theo tự gửi `Authorization: Bearer <token>`.
6. Nếu token hết hạn hoặc không hợp lệ, API trả `401`; `adminApi` xoá token và phát sự kiện để giao diện quay lại form đăng nhập. Khi người dùng chọn Đăng xuất, frontend cũng xoá token khỏi session.

## Danh sách hiện vật

1. Khi mở `/admin/hien-vat`, giao diện tải danh sách hiện vật và danh sách POI. Danh sách hiện vật có phân trang ở API, bản dịch và thông tin POI được trả kèm.
2. Từ khoá tìm kiếm được chờ 300 ms sau lần nhập cuối, rồi gửi tới `GET /api/admin/artifacts?q=...&limit=200`. Backend tìm theo mã hiện vật hoặc tiêu đề ở các ngôn ngữ.
3. Mỗi dòng có thể mở sửa hoặc xoá. Mọi endpoint danh sách/chi tiết/ghi dữ liệu đều yêu cầu JWT.

## Thêm hiện vật

1. Nhấn **Thêm hiện vật** để mở form. Cần nhập mã, chọn POI, và nhập tên tiếng Việt; mã phải duy nhất. Thời kỳ, ảnh, nội dung thuyết minh và link audio thu sẵn là tuỳ chọn.
2. Nếu tải ảnh, giao diện gửi `POST /api/admin/uploads/image` dạng multipart. Backend chỉ nhận JPG, PNG, WEBP tối đa 5 MB, lưu file với tên ngẫu nhiên và trả về đường dẫn `/uploads/artifacts/...` để form gắn vào `image_url`.
3. Khi lưu, frontend gửi `POST /api/admin/artifacts` gồm mã, POI, thông tin chung và bản dịch `vi`. Backend kiểm tra mã trùng và POI tồn tại, sau đó ghi hiện vật cùng các bản dịch được gửi.
4. Sau khi tạo, danh sách được tải lại và form chỉnh sửa mở ra để có thể thêm bản dịch tiếng Anh.

## Sửa hiện vật và bản dịch

1. Chọn **Sửa** để tải chi tiết qua `GET /api/admin/artifacts/{id}`. Mã hiện vật bị khoá; có thể đổi POI, thời kỳ hoặc ảnh. POI được kiểm tra còn tồn tại.
2. Lưu thông tin chung gửi `PUT /api/admin/artifacts/{id}`. Nếu thay hoặc bỏ ảnh upload nội bộ, backend cập nhật DB rồi xoá file cũ. Ảnh ngoài hệ thống không bị xoá.
3. Phần **Bản dịch & audio** có tab tiếng Việt và tiếng Anh. Mỗi ngôn ngữ chứa tiêu đề bắt buộc, nội dung thuyết minh, URL audio thu sẵn và thời lượng.
4. Nếu ngôn ngữ đã có bản dịch, nút lưu gọi `PUT /api/admin/artifacts/{id}/translations/{language_code}`. Nếu chưa có, gọi `POST /api/admin/artifacts/{id}/translations` và backend chỉ chấp nhận `vi` hoặc `en`; một hiện vật không thể có hai bản dịch cùng ngôn ngữ.
5. Nút nghe thử lấy chi tiết hiện vật theo ngôn ngữ. Khi có audio thu sẵn thì dùng audio đó; nếu không, API phân giải nguồn sang TTS từ nội dung thuyết minh (hoặc tiêu đề).
6. Có thể xoá bản dịch nếu hiện vật vẫn còn ít nhất một bản. API từ chối xoá bản dịch cuối để hiện vật không mất toàn bộ nội dung tra cứu.

## Xoá hiện vật

1. Nhấn **Xoá** và xác nhận hộp thoại. Nếu huỷ, không gửi request.
2. Nếu xác nhận, frontend gọi `DELETE /api/admin/artifacts/{id}`. Backend xoá hiện vật và các bản dịch phụ thuộc; file ảnh upload nội bộ cũng bị xoá.
3. Lịch sử lượt nghe được giữ lại theo quan hệ dữ liệu của hệ thống. Giao diện hiện thông báo kết quả và tải lại danh sách.

## Endpoint chính

| Tác vụ | Endpoint |
|---|---|
| Đăng nhập / thông tin tài khoản | `POST /api/admin/login`, `GET /api/admin/me` |
| Danh sách / chi tiết hiện vật | `GET /api/admin/artifacts`, `GET /api/admin/artifacts/{id}` |
| Tạo / sửa / xoá hiện vật | `POST`, `PUT`, `DELETE /api/admin/artifacts/{id}` |
| Upload ảnh | `POST /api/admin/uploads/image` |
| Thêm / sửa / xoá bản dịch | `/api/admin/artifacts/{id}/translations` |
