# Bản đồ điểm tham quan (POI)

`src/pages/MuseumMap.jsx` dùng `ArtifactMapPage.jsx` và `ArtifactMap.jsx` trong thư mục này để hiển thị trang `/ban-do`.

- Dữ liệu từ `GET /api/map/pois?lang=vi`, đọc bảng `pois` kèm phòng và các hiện vật (cùng bản dịch) đặt tại mỗi POI.
- Mỗi POI có GPS hợp lệ trong khu vực bảo tàng có một marker. Bấm marker xem tên điểm, mã QR, phòng; POI có nhiều hiện vật thì chọn từng hiện vật trong popup (ảnh, mô tả, liên kết `/hien-vat/{id}`); POI không có hiện vật hiện mô tả của điểm và liên kết `/diem/{mã}`.
- Bản đồ rộng 100%, cao 85vh (tối thiểu 600 px); không có padding/margin riêng trên trang bản đồ. Có thể kéo và zoom tự do, zoom từ 3 đến 19; GPS cập nhật không tự đổi khung nhìn. Sau khi POI tải xong, bản đồ tự căn GPS/POI một lần với khoảng nhìn gần hơn một nấc zoom; GPS đến sau chỉ cập nhật marker. Nút “Xem tất cả GPS + POI” nằm dưới nút zoom ở góc trên bên trái và căn lại theo dữ liệu mới nhất khi người dùng yêu cầu. Bản đồ được đo lại khi khung thay đổi kích thước.
- POI vẫn được lọc theo khu vực bảo tàng hiện có. Không còn lớp che ngoài khu vực hay giới hạn kéo trên bản đồ khách tham quan; `LocationPicker` quản trị vẫn giữ giới hạn khu vực riêng.
- Nền OpenStreetMap hiển thị tới zoom 19.
- Chấm GPS có bán kính 12 px, viền trắng 3 px và chỉ được tạo một lần; các lần GPS tiếp theo cập nhật vị trí bằng `setLatLng`. POI gần nhau được tách ra trên màn hình nhưng không vẽ đường nối.
- Rê chuột hoặc chọn bằng bàn phím để xem tên; marker được chọn có màu nổi bật.
- Toạ độ GPS nằm ở POI, không ở hiện vật: hiện vật cùng một tủ trưng bày dùng chung một ghim.
- Vị trí hiện tại được hiển thị liên tục, không có vòng tròn sai số. Khi vào geofence của POI gần nhất có hiện vật, audio của hiện vật đầu tiên được phát tự động; nếu trình duyệt chặn autoplay, khách có thể chạm nút phát. Trình duyệt vẫn yêu cầu người dùng cấp quyền GPS.
- Tọa độ POI gần nhất được truy vấn qua `GET /api/map/nearby`; bán kính đọc từ `geofence_radius`. Giới hạn khu vực xem cũng áp dụng cho `LocationPicker` trong trang quản trị.
- Không có đường nối, OSRM, routing, quãng đường hay thời gian di chuyển. Không thêm dữ liệu mẫu.
- Trang admin (Thêm/Sửa điểm tham quan) dùng `LocationPicker.jsx`: bấm vào bản đồ để đặt ghim, kéo ghim để chỉnh, form tự điền `lat`/`lng`. Ghim các POI khác hiện mờ để canh vị trí. Phần Leaflet dùng chung (vùng che, giới hạn zoom, icon) nằm trong `museumMapLeaflet.js`.

Chạy frontend từ thư mục gốc `Seminar` bằng `npm run dev`, rồi mở `/ban-do`. Liên kết “Xem chi tiết” dùng `<Link>` của react-router nên chuyển trang không tải lại ứng dụng.

Backend cần chạy trong `backend-thuyet-minh`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Test dữ liệu bản đồ: `node --test src/components/map/artifactMapData.test.mjs`.

Cần Internet cho nền OpenStreetMap và ảnh từ URL trong database. Khi database chưa có POI có GPS hợp lệ, bản đồ thông báo chưa có dữ liệu và không tự sinh marker.
