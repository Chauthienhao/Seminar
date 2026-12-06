# Demo Internet trên Windows bằng Tailscale Funnel

Chỉ máy chủ cài Tailscale. Điện thoại/laptop mở cùng URL HTTPS bằng trình duyệt, không cần VPN, không cần cùng Wi-Fi. Database MySQL và thư mục ảnh/audio vẫn nằm trên máy chủ. Thay đổi CRUD được ghi vào cùng database; thiết bị khác tải lại để nhận dữ liệu mới.

**Các script không tự công khai website.** Chỉ chạy `Start-Funnel.ps1 -Publish` sau khi chủ máy đồng ý công khai. Chuẩn bị local, cài Tailscale hoặc đăng nhập Tailscale chưa bật Funnel.

## Kiến trúc và cổng

```text
Trình duyệt bất kỳ
  -> https://<tên-thật-của-máy>.<tailnet>.ts.net:443
  -> Tailscale Funnel (HTTPS/reverse proxy)
  -> 127.0.0.1:8000 FastAPI
       /                 React build trong dist/
       /api/*            Backend và phân quyền CMS
       /uploads/*        Ảnh/audio trên máy chủ
       /api/tts/synthesize -> 127.0.0.1:8001 TTS
       -> MySQL dùng cấu hình backend-thuyet-minh/.env
```

Không chạy Vite dev server để demo Internet. Frontend gọi `/api` cùng origin; ảnh/audio nội bộ dùng đường dẫn cùng origin. Không đưa cổng 3306, 8001, mật khẩu, JWT secret, `.env`, mã nguồn hoặc connection string vào Funnel. Backend phục vụ duy nhất nội dung `dist/` và thư mục upload được cấu hình.

## 1. Chuẩn bị local

Mở **PowerShell bằng Run as administrator** tại thư mục gốc dự án. Quyền này cho phép script xác minh đúng tiến trình Windows trước khi quản lý; nếu không đọc được danh tính tiến trình, script dừng an toàn.

```powershell
Set-Location -LiteralPath 'C:\Users\User\Seminar-main\Seminar-main\Seminar'
```

Máy hiện tại đã có `node_modules`, môi trường Python `.venv` và MySQL. Nếu thiết lập lại máy:

```powershell
npm.cmd ci
py -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r .\backend-thuyet-minh\requirements.txt -r .\src\tts-service\requirements.txt
```

Giữ nguyên database hiện có, không chạy lại `DB.sql`/`seed_data.sql` trên database đang dùng. Kiểm tra dịch vụ máy này bằng `Get-Service MySQL94`; nếu dịch vụ đang dừng, chủ máy có thể chạy `Start-Service MySQL94`.

Nếu chưa có `backend-thuyet-minh/.env`, sao chép `.env.example` cùng thư mục và nhập đúng thông tin MySQL của máy. Mật khẩu trong `.env` là mật khẩu thực, không URL-encode. Không gửi nội dung file này vào chat hoặc đưa vào Git.

```powershell
.\scripts\Initialize-LocalDemo.ps1
.\scripts\Start-LocalDemo.ps1
```

Lệnh khởi động build React, kiểm tra kết nối database, chạy FastAPI tại `127.0.0.1:8000` và TTS tại `127.0.0.1:8001`, không dùng `--reload`. Hai tiến trình chạy nền ẩn; log riêng tại `.runtime/`. Sau khi build thành công có thể dùng `-SkipBuild` nếu source frontend chưa thay đổi.

Nếu chính sách chạy script chặn file, dùng phiên PowerShell riêng chỉ cho phiên làm việc này:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-LocalDemo.ps1
```

Nếu cổng đang bị chiếm, script từ chối và không dừng tiến trình khác. Dừng server cũ trong terminal đã khởi động nó, rồi chạy lại. Có thể kiểm tra PID bằng:

```powershell
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 8000,8001 } | Select-Object LocalAddress,LocalPort,OwningProcess
```

Mở `http://127.0.0.1:8000` và kiểm tra `http://127.0.0.1:8000/api/ready`. Endpoint readiness trả 200 khi database và bản build sẵn sàng; liveness `/api/health` không thay thế kiểm tra này.

## 2. Bảo vệ tài khoản trước khi công khai

Luồng tham quan công khai vẫn sử dụng được. Các thao tác quản trị yêu cầu JWT hợp lệ và role hiện tại được phép trong database. Dự án không có chức năng đăng ký hoặc API tạo tài khoản quản trị trên website. Tài khoản do chủ máy tạo bằng CLI local `create_admin.py`, độc lập với JWT. Không chia sẻ tài khoản quản trị cho khách.

Script Funnel chặn xuất bản nếu không có `SUPER_ADMIN`, có role không hợp lệ, hash placeholder, hoặc mật khẩu mẫu phổ biến. Script không tự thay tài khoản hay dữ liệu. Để chủ động đổi mật khẩu tài khoản hiện có, chạy:

```powershell
& .\.venv\Scripts\python.exe .\backend-thuyet-minh\create_admin.py --username admin --update-existing
```

Nhập mật khẩu riêng tối thiểu 12 ký tự tại lời nhắc ẩn; không đặt mật khẩu trong tham số dòng lệnh. Để tạo tài khoản mới, dùng tên mới và bỏ `--update-existing`. Không tự động chạy các lệnh thay tài khoản trong quy trình khởi động.

`Initialize-LocalDemo.ps1` chỉ sửa cấu hình triển khai, giữ nguyên các giá trị database, sinh JWT secret bằng bộ sinh ngẫu nhiên mật mã nếu secret đang yếu, không in secret. Nếu secret đổi, đăng nhập lại vì token cũ không còn hợp lệ. Cấu hình production:

```dotenv
ENV=production
SERVE_FRONTEND=true
CORS_ORIGINS=
TTS_SERVICE_URL=http://127.0.0.1:8001
TRUSTED_HOSTS=localhost,127.0.0.1,[::1]
# SECRET_KEY được sinh riêng; DB_* giữ nguyên trong file private
# PUBLIC_BASE_URL sẽ thêm hostname HTTPS thật sau khi đăng nhập Tailscale
```

## 3. Cài và đăng nhập Tailscale trên máy chủ

Nếu chưa cài:

```powershell
winget install --id Tailscale.Tailscale --exact --source winget
```

Hoàn tất giao diện cài đặt nếu xuất hiện; mở lại PowerShell Administrator sau khi cài để cập nhật PATH. Nếu lệnh `tailscale` chưa có trong PATH, gọi trực tiếp:

```powershell
& "$env:ProgramFiles\Tailscale\tailscale.exe" up
```

Đăng nhập tài khoản của bạn trong trình duyệt theo đường link lệnh cung cấp. Đây là thao tác thủ công của chủ máy; không dùng hoặc gửi auth key vào source. Lấy hostname thật, chưa bật công khai:

```powershell
$tsExecutable = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
$tsStatus = (& $tsExecutable status --json | ConvertFrom-Json)
if ($tsStatus.BackendState -ne 'Running' -or -not $tsStatus.Self.DNSName) { throw 'Hoàn tất đăng nhập Tailscale trước.' }
$demoPublicUrl = 'https://' + $tsStatus.Self.DNSName.TrimEnd('.')
$demoPublicUrl
.\scripts\Initialize-LocalDemo.ps1 -PublicUrl $demoPublicUrl
.\scripts\Stop-LocalDemo.ps1
.\scripts\Start-LocalDemo.ps1
```

Hostname được cho phép rõ ràng qua `PUBLIC_BASE_URL`; sau khi sửa `.env` luôn khởi động lại demo. Không có URL thực cho đến khi máy đăng nhập thành công; chuỗi `<tên-thật-của-máy>.<tailnet>.ts.net` trong tài liệu chỉ là minh họa.

## 4. Bật Funnel chỉ sau khi cho phép công khai

```powershell
.\scripts\Start-Funnel.ps1 -Publish
```

Lần đầu Tailscale có thể hiện URL yêu cầu chủ tài khoản bật HTTPS/Funnel. Mở đúng URL do Tailscale cung cấp, đăng nhập và duyệt yêu cầu; nếu chưa có quyền quản trị tailnet, nhờ chủ tailnet cấp quyền Funnel cho máy. Chạy lại script sau khi hoàn tất. Chỉ phê duyệt bước này khi đã đồng ý công khai website.

Script kiểm tra database, mật khẩu mẫu, hai dịch vụ đúng tiến trình production do script quản lý, cấu hình `.env` đã được nạp, hostname và mapping Tailscale hiện có trước khi chạy. Mỗi lần khởi động có mã instance ngẫu nhiên không phải secret; response header của cả hai dịch vụ phải khớp mã đã lưu và danh tính tiến trình. Script kiểm tra thêm PID của listener khi Windows cung cấp bảng TCP; cơ chế instance vẫn xác minh được dịch vụ trên môi trường ảo hóa không liệt kê socket loopback.

```powershell
tailscale funnel --bg --https=443 --set-path=/ http://127.0.0.1:8000
```

Không cần mở cổng router hoặc tạo rule inbound cho backend/MySQL. Nếu HTTPS 443 của Tailscale có route khác, script từ chối để tránh đưa route đó ra Internet. Xem và xử lý cấu hình cũ có chủ đích bằng `tailscale serve status --json`.

Sau khi thành công, script in URL HTTPS thật. Dùng **cùng URL đó** trên máy chủ và mọi thiết bị; mã QR tạo từ URL public sẽ dẫn đến đúng máy chủ. Funnel cần MagicDNS, HTTPS và quyền `funnel`; nó cung cấp TLS tự động và có giới hạn băng thông. Tài liệu chính thức: [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel), [lệnh Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel).

## 5. Xem trạng thái và tắt

```powershell
.\scripts\Get-DemoStatus.ps1
.\scripts\Stop-Funnel.ps1
.\scripts\Stop-LocalDemo.ps1
```

Tắt Funnel trước, rồi tắt website. `Stop-Funnel.ps1` chỉ gỡ mapping `/` trên HTTPS 443 nếu trỏ đúng `http://127.0.0.1:8000`; không dùng `funnel reset`, không xóa mapping dịch vụ khác. Nếu cấu hình bị thay đổi bên ngoài, script dừng để chủ máy xem xét. `Stop-LocalDemo.ps1` kiểm tra PID, thời điểm tạo, đường dẫn executable và command line trước khi dừng đúng các tiến trình đã lưu. Nó không dừng MySQL hoặc server do terminal khác tạo.

Funnel với `--bg` tiếp tục tồn tại và tự khôi phục sau khi máy/Tailscale khởi động lại cho đến khi tắt bằng lệnh `off`. Tắt website riêng không gỡ Funnel. Khi demo lại, bật máy, MySQL, demo local, rồi bật Funnel có chủ đích; giữ máy cắm nguồn, có Internet, không sleep trong buổi demo.

Lệnh tắt mapping trực tiếp tương đương, chỉ dùng khi chắc chắn đó là mapping demo:

```powershell
tailscale funnel --https=443 --set-path=/ http://127.0.0.1:8000 off
tailscale funnel status
```

## 6. Kiểm thử từ thiết bị thực

Không thể xác nhận đường truyền 4G/5G hoặc Wi-Fi bên ngoài chỉ bằng kiểm tra localhost. Chủ máy cần thực hiện danh sách này sau khi bật Funnel; ghi lại thiết bị, mạng và kết quả. Tài liệu này không khẳng định các bài kiểm thử thiết bị thật đã chạy.

| Kiểm tra | Thao tác | Kết quả cần đạt |
| --- | --- | --- |
| Máy chủ | Mở local trước; sau đó mở URL HTTPS thật | Trang và `/api/ready` hoạt động |
| Điện thoại 4G/5G | Tắt Wi-Fi, không bật VPN/Tailscale, mở URL HTTPS | Truy cập được bằng mạng di động |
| Laptop Wi-Fi khác | Dùng mạng khác máy chủ, mở cùng URL | Hiển thị cùng dữ liệu |
| Đăng nhập/đăng xuất | Đăng nhập CMS bằng tài khoản riêng rồi đăng xuất | Phiên hoạt động; giao diện bảo vệ không truy cập tiếp bằng phiên đã đăng xuất |
| Truy cập trái phép | Mở tab ẩn danh; gọi API quản trị không có token | API trả 401/403; không ghi được dữ liệu |
| Phân quyền | Xác minh tài khoản bị thu hồi hoặc role không hợp lệ không truy cập được CMS | Bị từ chối; đã có kiểm thử tự động cho role không hợp lệ |
| Tài khoản mới | Chủ máy tạo tài khoản thử bằng CLI local rồi đăng nhập | Chỉ tài khoản được cấp quyền sử dụng CMS |
| CRUD và dữ liệu chung | A thêm bản ghi thử; B tải lại; A sửa/xóa; B tải lại | B thấy đúng thay đổi; xóa dữ liệu thử sau kiểm tra |
| API qua Internet | Mở `<URL-HTTPS>/api/rooms` trên thiết bị ngoài | JSON từ cùng backend, không có lỗi CORS |
| Ảnh | Xem ảnh có sẵn và ảnh mới upload | Tải qua HTTPS cùng origin |
| Âm thanh | Phát audio có sẵn và nội dung dùng TTS | Phát được; không yêu cầu localhost từ điện thoại |
| Nhiều thiết bị | Mở đồng thời vài thiết bị; tìm kiếm/phát audio; tải lại sau CRUD | Không lệch database; API vẫn phản hồi |
| Đường dẫn SPA/QR | Mở trực tiếp trang con hoặc QR bằng URL HTTPS | Reload không 404; giữ cùng origin |
| Tắt Funnel | Chạy Stop-Funnel rồi thử lại ở thiết bị ngoài | Không còn truy cập public; local vẫn hoạt động |

Nếu ảnh/audio không phát, xem Network của trình duyệt: đường dẫn nội bộ phải bắt đầu bằng `/uploads` hoặc `/api`, không được là `http://localhost:...` hay `http://127.0.0.1:...`. Link HTTP bên ngoài cần nguồn HTTPS tương ứng. TTS dùng dịch vụ Google qua `gTTS`, nên máy chủ cần Internet và có thể chịu giới hạn dịch vụ; âm thanh file có sẵn vẫn phục vụ từ máy chủ.

Kiểm tra dữ liệu hiện có phát hiện một đường dẫn ảnh hiện vật `/uploads/artifacts/1d5eb83660a741e681078900873525bf.jpg` chưa có file tương ứng trong source/máy chủ. Cần chủ dữ liệu khôi phục file gốc hoặc tải ảnh lên lại trong CMS; thay đổi Funnel không thể phục hồi ảnh đã thiếu. Mười ảnh phòng PNG hiện có đã trả HTTP 200 khi kiểm tra local.

Ứng dụng hiện tại dùng tải lại/làm mới nội dung để nhận thay đổi từ thiết bị khác, không thêm cơ chế thời gian thực mới. Nhiều thiết bị dùng chung pool kết nối SQLAlchemy và một database MySQL; TTS giới hạn số yêu cầu đồng thời để bảo vệ máy demo. Không suy diễn kiểm thử vài thiết bị thành cam kết tải lớn.

## File hỗ trợ

| File | Vai trò |
| --- | --- |
| `scripts/Initialize-LocalDemo.ps1` | Chuẩn bị biến môi trường private, nhận `-PublicUrl` thật |
| `scripts/Start-LocalDemo.ps1` | Build, kiểm tra DB, chạy hai server loopback, lưu danh tính tiến trình |
| `scripts/Stop-LocalDemo.ps1` | Chỉ dừng đúng tiến trình do script khởi chạy |
| `scripts/Start-Funnel.ps1` | Cần `-Publish`, kiểm tra sẵn sàng và chỉ public cổng web |
| `scripts/Stop-Funnel.ps1` | Tắt đúng mapping demo, giữ cấu hình khác |
| `scripts/Get-DemoStatus.ps1` | Chỉ đọc trạng thái local/Tailscale |
| `scripts/Demo.Common.ps1` | Hàm dùng chung: kiểm tra cổng, danh tính tiến trình, mapping |
| `scripts/check_deployment.py` | Sinh cấu hình an toàn, kiểm tra DB và tài khoản mẫu, không in secret |

Để kiểm tra local song song với server cũ, có thể chạy `Start-LocalDemo.ps1 -Port 8002 -TtsPort 8003 -SkipBuild`; sau khi dừng test, chạy `Initialize-LocalDemo.ps1` để đưa TTS về 8001. Funnel cố định cặp production 8000/8001 và không public các cổng test.

## Thay đổi source liên quan

| File/nhóm file | Thay đổi phục vụ triển khai |
| --- | --- |
| `backend-thuyet-minh/main.py` | Phục vụ React build/SPA từ FastAPI, security headers và readiness database/frontend |
| `backend-thuyet-minh/core/config.py` và `.env.example` | Cấu hình production, private `.env`, URL database xử lý đúng ký tự đặc biệt, hostname HTTPS rõ ràng |
| `backend-thuyet-minh/api/routers/tts.py`, `services/audio_service.py` | Proxy TTS qua `/api/tts/synthesize`, trình duyệt không gọi cổng 8001 |
| Backend auth/dependencies/security/rate limit và `create_admin.py` | Xác thực CMS, kiểm tra role trong database, hạn chế thử đăng nhập, tạo/đổi mật khẩu CLI an toàn |
| `src/lib/deploymentUrls.mjs` và các trang media/QR | Chuẩn hóa URL API, ảnh/audio và QR theo cùng origin HTTPS, xử lý URL localhost cũ |
| `src/tts-service/app/` | Cache TTS an toàn khi có yêu cầu đồng thời; header instance phục vụ kiểm tra triển khai local |
| `.gitignore` | Bỏ qua dữ liệu `.runtime` và secret local |

Các thay đổi tập trung vào triển khai/kết nối/bảo vệ truy cập; không thiết kế lại giao diện hoặc thêm luồng nghiệp vụ mới.

## Kết quả đã kiểm tra và phần cần chủ máy thực hiện

Đã kiểm tra local: build frontend thành công; 16 kiểm thử frontend và 20 kiểm thử Python đạt; API dùng MySQL thật trả 200; 24 lượt đọc song song đạt; API quản trị không token trả 401; trang tài liệu API production trả 404. Audio TTS thật qua API trả 200, `audio/mpeg`, 13.248 byte. Mười ảnh phòng trả 200. Script đã chạy/dừng thành công trên cổng thử 8002/8003 rồi chạy production local 8000/8001; script từ chối cổng đang dùng, lệnh thiếu `-Publish` và mapping Tailscale có route khác.

**Chưa kiểm tra public HTTPS, điện thoại 4G/5G, laptop Wi-Fi khác và phiên đăng nhập/CRUD trên thiết bị thật.** Các bước này cần chủ máy đăng nhập Tailscale, thay mật khẩu admin mẫu, cho phép công khai rồi mở URL thật trên thiết bị. Tailscale đã cài nhưng chưa đăng nhập trong phiên triển khai; Funnel chưa bật. Không có URL HTTPS hoạt động trước khi hoàn tất các bước đó.
