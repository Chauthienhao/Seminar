"""
Lớp tổng hợp giọng nói (TTS). Dùng gTTS làm bản triển khai mặc định vì nhẹ, hỗ trợ
đa ngôn ngữ và không cần huấn luyện mô hình — đúng tinh thần "linh hoạt, đa ngôn ngữ,
dung lượng nhẹ" trong đề tài. Có thể thay bằng engine khác (Google Cloud TTS, Amazon
Polly, edge-tts...) chỉ bằng cách viết lại hàm `synthesize()` bên dưới — phần còn lại
của service (cache, API) không cần đổi.

Lưu ý: gTTS gọi ra ngoài (Google Translate) ở thời điểm chạy, nên cần máy chủ có
Internet. Nếu triển khai trong mạng nội bộ không có Internet, hãy thay bằng engine
chạy offline.
"""
import hashlib
import io
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock

from gtts import gTTS

from app.config import settings

# Cache rất đơn giản (LRU thủ công bằng OrderedDict) để không tổng hợp lại cùng một
# câu nói nhiều lần — giảm tải cho service và tránh phát sinh yêu cầu trùng lặp.
_cache: "OrderedDict[str, bytes]" = OrderedDict()
_cache_bytes = 0
_cache_lock = Lock()
_inflight: dict[str, Future] = {}


def _cache_key(text: str, lang: str) -> str:
    raw = f"{lang}:{text}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def synthesize(text: str, lang: str = "vi") -> bytes:
    """Trả về nội dung audio MP3 (bytes) cho đoạn văn bản + ngôn ngữ cho trước."""
    global _cache_bytes
    key = _cache_key(text, lang)

    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        future = _inflight.get(key)
        producer = future is None
        if producer:
            future = Future()
            _inflight[key] = future

    # Concurrent visitors requesting the same artifact share one synthesis.
    if not producer:
        return future.result(timeout=45)

    try:
        buffer = io.BytesIO()
        gTTS(text=text, lang=lang, timeout=(5, settings.NETWORK_TIMEOUT_SECONDS)).write_to_fp(buffer)
        audio_bytes = buffer.getvalue()
        with _cache_lock:
            _cache[key] = audio_bytes
            _cache_bytes += len(audio_bytes)
            while _cache and (len(_cache) > settings.CACHE_MAX_ITEMS or _cache_bytes > settings.CACHE_MAX_BYTES):
                _, removed = _cache.popitem(last=False)
                _cache_bytes -= len(removed)
        future.set_result(audio_bytes)
        return audio_bytes
    except Exception as exc:
        future.set_exception(exc)
        raise
    finally:
        with _cache_lock:
            _inflight.pop(key, None)
