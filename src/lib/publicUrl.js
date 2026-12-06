/**
 * Địa chỉ công khai của website — dùng để tạo link in trong mã QR.
 * Đặt VITE_PUBLIC_URL trong file .env ở thư mục gốc khi deploy (VD: https://baotang.example).
 * Bỏ trống thì dùng địa chỉ đang mở trình duyệt (khi chạy thử là http://localhost:5173).
 */
import { isLoopbackUrl, resolvePublicUrl } from './deploymentUrls.mjs'

export const PUBLIC_URL = resolvePublicUrl(import.meta.env.VITE_PUBLIC_URL, window.location.origin)

// QR in với địa chỉ localhost chỉ mở được trên chính máy này, điện thoại của khách sẽ không vào được
export const PUBLIC_URL_IS_LOCAL = isLoopbackUrl(PUBLIC_URL)
