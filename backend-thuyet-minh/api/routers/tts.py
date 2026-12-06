"""Expose only audio bytes through the same HTTPS origin as the website."""
import asyncio

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from core.config import settings
from core.rate_limit import RequestLimiter

router = APIRouter(prefix="/tts", tags=["tts"])
_slots = asyncio.Semaphore(settings.TTS_MAX_CONCURRENT_REQUESTS)
_limiter = RequestLimiter(max_requests=60, window_seconds=60)
MAX_AUDIO_BYTES = 8 * 1024 * 1024


@router.get("/synthesize")
async def synthesize_speech(
    request: Request,
    text: str = Query(..., min_length=1, max_length=2000),
    lang: str = Query("vi", pattern="^(vi|en)$"),
):
    _limiter.check(request.client.host if request.client else "unknown")
    try:
        await asyncio.wait_for(_slots.acquire(), timeout=2)
    except asyncio.TimeoutError:
        raise HTTPException(503, detail="Dịch vụ âm thanh đang bận, vui lòng thử lại.", headers={"Retry-After": "3"})

    try:
        # Only a configured loopback service is called. Client URLs and request
        # headers are never used to select an upstream (no open proxy/SSRF).
        async with httpx.AsyncClient(timeout=settings.TTS_TIMEOUT_SECONDS, trust_env=False) as client:
            async with client.stream(
                "GET", f"{settings.TTS_SERVICE_URL}/synthesize", params={"text": text, "lang": lang},
            ) as upstream:
                if upstream.status_code != 200:
                    raise HTTPException(502, detail="Không thể tổng hợp giọng nói lúc này.")
                if not upstream.headers.get("content-type", "").lower().startswith("audio/mpeg"):
                    raise HTTPException(502, detail="Dịch vụ âm thanh trả về định dạng không hợp lệ.")
                data = bytearray()
                async for chunk in upstream.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_AUDIO_BYTES:
                        raise HTTPException(502, detail="Tệp âm thanh vượt quá giới hạn cho phép.")
        return Response(bytes(data), media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})
    except httpx.HTTPError:
        # Never return internal URLs, connection errors or upstream internals.
        raise HTTPException(502, detail="Dịch vụ âm thanh chưa sẵn sàng. Vui lòng thử lại.")
    finally:
        _slots.release()
