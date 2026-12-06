/** Normalize database coordinates without inventing locations. */
export function parseCoordinate(value, limit) {
  if (typeof value !== 'number' && typeof value !== 'string') return null;
  if (typeof value === 'string') {
    value = value.trim();
    if (!value || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value)) return null;
  }
  const number = Number(value);
  return Number.isFinite(number) && Math.abs(number) <= limit ? number : null;
}

const text = value => typeof value === 'string' ? value.trim() : '';
const isObject = value => Boolean(value) && typeof value === 'object' && !Array.isArray(value);
const validId = id => (typeof id === 'string' || (typeof id === 'number' && Number.isFinite(id))) && String(id).trim();

function normalizeArtifact(item, lang) {
  const id = isObject(item) && validId(item.id);
  if (!id) return null;
  return {
    id: String(item.id).trim(),
    code: text(item.code),
    title: text(item.title) || (lang === 'en' ? 'Artifact' : 'Hiện vật'),
    image_url: text(item.image_url) || null,
    description: text(item.description) || null,
  };
}

/**
 * Mỗi POI (điểm tham quan) có GPS hợp lệ là một ghim. Hiện vật đặt tại POI nằm trong
 * `artifacts`; POI không có hiện vật (lối vào, quầy thông tin) vẫn được giữ lại.
 * `title` = tên POI, dùng cho tooltip và ghim mờ trong LocationPicker.
 * `lang` ('vi' | 'en') chọn name_/description_ tương ứng, thiếu bản EN thì lùi về bản VI.
 */
export function normalizePois(input, lang = 'vi') {
  if (!Array.isArray(input)) return [];
  const seen = new Set();
  const pois = [];
  for (const item of input) {
    if (!isObject(item) || !validId(item.id)) continue;
    const id = String(item.id).trim();
    const lat = parseCoordinate(item.lat, 90);
    const lng = parseCoordinate(item.lng, 180);
    // A later valid entry may replace an earlier invalid entry for the same ID.
    if (lat === null || lng === null || seen.has(id)) continue;
    seen.add(id);
    const room = isObject(item.room)
      ? { id: item.room.id, code: text(item.room.code), name_vi: text(item.room.name_vi), name_en: text(item.room.name_en) }
      : null;
    const localized = field => (lang === 'en' && text(item[field + '_en'])) || text(item[field + '_vi']);
    pois.push({
      id,
      code: text(item.code),
      title: localized('name') || text(item.code) || (lang === 'en' ? 'Point of interest' : 'Điểm tham quan'),
      poi_type: text(item.poi_type) || 'EXHIBIT',
      description: localized('description') || null,
      room,
      artifacts: Array.isArray(item.artifacts) ? item.artifacts.map(a => normalizeArtifact(a, lang)).filter(Boolean) : [],
      lat,
      lng,
    });
  }
  return pois;
}

export const coordinateKey = point => `${point.lat},${point.lng}`;

/** Spread POIs that would overlap on screen; original x/y remain available for connector lines. */
export function spreadOverlappingPoints(points, minDistance = 52, minRadius = 44) {
  const parents = points.map((_, index) => index);
  const find = index => {
    while (parents[index] !== index) {
      parents[index] = parents[parents[index]];
      index = parents[index];
    }
    return index;
  };
  const unite = (left, right) => {
    const leftRoot = find(left);
    const rightRoot = find(right);
    if (leftRoot !== rightRoot) parents[rightRoot] = leftRoot;
  };
  const thresholdSquared = minDistance * minDistance;

  for (let left = 0; left < points.length; left += 1) {
    for (let right = left + 1; right < points.length; right += 1) {
      const dx = points[left].x - points[right].x;
      const dy = points[left].y - points[right].y;
      if (dx * dx + dy * dy < thresholdSquared) unite(left, right);
    }
  }

  const groups = new Map();
  points.forEach((point, index) => {
    const root = find(index);
    if (!groups.has(root)) groups.set(root, []);
    groups.get(root).push(index);
  });

  const result = points.map(point => ({
    ...point,
    displayX: point.x,
    displayY: point.y,
    displaced: false,
  }));
  for (const indexes of groups.values()) {
    if (indexes.length < 2) continue;
    const center = indexes.reduce((sum, index) => ({
      x: sum.x + points[index].x / indexes.length,
      y: sum.y + points[index].y / indexes.length,
    }), { x: 0, y: 0 });
    const radius = Math.max(minRadius, indexes.length * minDistance / (2 * Math.PI));

    indexes.forEach((index, order) => {
      const angle = -Math.PI / 2 + order * 2 * Math.PI / indexes.length;
      const displayX = center.x + Math.cos(angle) * radius;
      const displayY = center.y + Math.sin(angle) * radius;
      result[index] = {
        ...result[index],
        displayX,
        displayY,
        displaced: Math.hypot(displayX - points[index].x, displayY - points[index].y) > 1,
      };
    });
  }
  return result;
}

/** Selection, descriptions, and response ordering do not affect the viewport. */
export function coordinateSignature(points) {
  return [...new Set(points.map(coordinateKey))].sort().join('|');
}

export function shortDescription(value, limit = 220) {
  const plain = text(value)
    .replace(/<[^>]*>/g, ' ')
    .replace(/&nbsp;|&#160;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/\s+/g, ' ')
    .trim();
  return plain.length > limit ? plain.slice(0, limit).trimEnd() + '…' : plain;
}
