"""
Tạo MỚI hoặc CẬP NHẬT mật khẩu cho 1 tài khoản quản trị CMS — tự động băm mật khẩu
đúng chuẩn bcrypt, bạn không cần tự tay tạo hash.

Dùng khi nào:
  - Chưa có tài khoản admin nào (mới cài đặt lần đầu).
  - Đã chạy seed_data.sql và tài khoản 'admin' đang có password_hash giả
    'REPLACE_WITH_REAL_BCRYPT_HASH' (chạy script này để GHI ĐÈ bằng hash thật).
  - Quên mật khẩu / muốn đổi mật khẩu một tài khoản đã có.

Chạy SAU khi đã chạy DB.sql. Script này chỉ quản lý tài khoản, không tự tạo bảng.

Cách chạy (trong thư mục backend-thuyet-minh, đã kích hoạt venv nếu có):
  python create_admin.py
  python create_admin.py --username admin --update-existing
"""
import argparse
from getpass import getpass
import uuid

from core.database import SessionLocal
from core.security import hash_password
from domain.entities import User


def main():
    parser = argparse.ArgumentParser(description="Tạo hoặc cập nhật tài khoản quản trị CMS")
    parser.add_argument("--username", default="admin", help="Tên đăng nhập (mặc định: admin)")
    parser.add_argument("--password", help="Mật khẩu; nên bỏ trống để nhập ẩn và tránh lưu trong lịch sử lệnh")
    parser.add_argument("--update-existing", action="store_true", help="Cho phép cập nhật tài khoản đã tồn tại")
    parser.add_argument("--full-name", default="Quản trị viên", help="Họ tên hiển thị")
    parser.add_argument("--role", default="SUPER_ADMIN", choices=["SUPER_ADMIN", "STAFF"])
    args = parser.parse_args()

    if not 1 <= len(args.username.strip()) <= 50:
        parser.error("Tên đăng nhập phải có từ 1 đến 50 ký tự")
    password = args.password
    if password is None:
        password = getpass("Mật khẩu mới (ít nhất 12 ký tự): ")
        if password != getpass("Nhập lại mật khẩu: "):
            parser.error("Hai mật khẩu không khớp")
    if len(password) < 12 or len(password.encode("utf-8")) > 72:
        parser.error("Mật khẩu cần ít nhất 12 ký tự và tối đa 72 byte UTF-8")

    # Schema is provisioned explicitly through DB.sql; this account-management
    # utility must not silently create or migrate tables.
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == args.username).first()

        if user:
            if not args.update_existing:
                parser.error("Tài khoản đã tồn tại. Chỉ thêm --update-existing nếu bạn muốn cập nhật tài khoản này")
            user.password_hash = hash_password(password)
            user.full_name = args.full_name
            user.role = args.role
            db.commit()
            print(f"Đã CẬP NHẬT mật khẩu cho tài khoản đã có: '{args.username}'.")
        else:
            user = User(
                id=str(uuid.uuid4()),
                username=args.username,
                password_hash=hash_password(password),
                full_name=args.full_name,
                role=args.role,
            )
            db.add(user)
            db.commit()
            print(f"Đã TẠO MỚI tài khoản: '{args.username}'.")

        print()
        print("Đăng nhập thử:")
        print(f"  username: {args.username}")
        print("  Mật khẩu đã được băm; không hiển thị ra console.")
        print(f"  POST http://localhost:8000/api/admin/login")
    finally:
        db.close()


if __name__ == "__main__":
    main()
