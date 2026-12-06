// Giữ các đường dẫn nội bộ trên cùng máy chủ HTTPS mà thiết bị đang truy cập.
const LOOPBACK_HOST = /^(?:localhost|.+\.localhost|127(?:\.\d{1,3}){3}|\[::1\])$/i

export function isLoopbackUrl(value) {
  try {
    return LOOPBACK_HOST.test(new URL(value).hostname)
  } catch {
    return false
  }
}

/** Link QR có thể cấu hình từ máy chủ; cấu hình localhost cũ không được ghi đè URL HTTPS. */
export function resolvePublicUrl(configuredUrl, currentOrigin) {
  if (!configuredUrl?.trim()) return currentOrigin
  try {
    const url = new URL(configuredUrl.trim())
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
        url.pathname !== '/' || url.search || url.hash) return currentOrigin
    if (new URL(currentOrigin).protocol === 'https:' &&
        (url.protocol !== 'https:' || isLoopbackUrl(url.href))) return currentOrigin
    return url.origin
  } catch {
    return currentOrigin
  }
}

/**
 * Ảnh/audio cũ có thể lưu localhost trong DB: chỉ chuyển những route ứng dụng đã biết.
 * Nguồn ngoài dùng HTTPS khi trang là HTTPS; máy chủ nguồn cần hỗ trợ HTTPS.
 */
export function mediaUrl(value, currentOrigin = window.location.origin) {
  if (typeof value !== 'string' || !value.trim()) return undefined
  let url
  try {
    url = new URL(value.trim(), `${currentOrigin}/`)
  } catch {
    return undefined
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return undefined

  if (url.origin === new URL(currentOrigin).origin) {
    return `${url.pathname}${url.search}${url.hash}`
  }

  if (isLoopbackUrl(url.href)) {
    if (url.port === '8001' && url.pathname === '/synthesize') {
      return `/api/tts/synthesize${url.search}`
    }
    if (url.pathname.startsWith('/uploads/') || url.pathname.startsWith('/api/')) {
      return `${url.pathname}${url.search}${url.hash}`
    }
    return undefined
  }

  if (new URL(currentOrigin).protocol === 'https:' && url.protocol === 'http:') {
    url.protocol = 'https:'
  }
  return url.href
}
