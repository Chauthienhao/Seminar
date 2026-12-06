/**
 * Lớp giao tiếp DUY NHẤT giữa frontend và backend-thuyet-minh.
 * Mọi trang (Home, ArtifactLookup, ArtifactDetail, ToursCollections...) đều gọi qua
 * đây thay vì tự viết fetch() rải rác — nếu sau này đổi base URL hay thêm header
 * (ví dụ token đăng nhập CMS) thì chỉ cần sửa một chỗ.
 *
 * '/api' luôn cùng origin: Vite proxy khi dev, FastAPI phục vụ frontend đã build khi demo.
 * Trình duyệt không cần biết cổng nội bộ, địa chỉ database hay địa chỉ dịch vụ TTS.
 */

const BASE_URL = '/api'

class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    cache: 'no-store',
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })

  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body.detail || detail
    } catch {
      // response không phải JSON hợp lệ -> giữ nguyên statusText
    }
    throw new ApiError(detail, res.status)
  }

  if (res.status === 204) return null
  return res.json()
}

function withQuery(path, params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, value)
  })
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export const api = {
  // ---------- Hiện vật ----------
  searchArtifacts: (q, lang = 'vi') => request(withQuery('/artifacts', { q, lang })),
  // Nhập mã hiện vật thủ công (trang Tra cứu)
  lookupArtifactByCode: (code, lang = 'vi') =>
    request(withQuery(`/artifacts/lookup/${encodeURIComponent(code)}`, { lang })),
  getArtifact: (id, lang = 'vi') => request(withQuery(`/artifacts/${id}`, { lang })),

  // ---------- Điểm tham quan (POI) — mã trong QR là mã POI ----------
  lookupPoiByCode: (code, lang = 'vi') =>
    request(withQuery(`/pois/lookup/${encodeURIComponent(code)}`, { lang })),

  // ---------- Phòng & bản đồ ----------
  listMapPois: (lang = 'vi', options = {}) =>
    request(withQuery('/map/pois', { lang }), options),
  findNearbyPoi: (lat, lng, lang = 'vi') =>
    request(withQuery('/map/nearby', { lat, lng, lang })),
  listRooms: () => request('/rooms'),

  // ---------- Tuyến tham quan ----------
  listTours: (lang = 'vi') => request(withQuery('/tours', { lang })),
  getTour: (id, lang = 'vi') => request(withQuery(`/tours/${id}`, { lang })),

  // ---------- Ghi log lượt phát (Analytics) ----------
  logPlay: (payload) => request('/play-logs', { method: 'POST', body: JSON.stringify(payload) }),

  // ---------- Thiết bị đang truy cập (xem lib/presence.js) ----------
  sendHeartbeat: (deviceId) =>
    request('/presence/heartbeat', { method: 'POST', body: JSON.stringify({ device_id: deviceId }) }),
}

export { ApiError }
