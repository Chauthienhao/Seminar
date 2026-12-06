import test from 'node:test'
import assert from 'node:assert/strict'
import { isLoopbackUrl, mediaUrl, resolvePublicUrl } from './deploymentUrls.mjs'

const PUBLIC_ORIGIN = 'https://museum.demo-tailnet.ts.net'

test('uploaded media and legacy loopback media use the public HTTPS origin', () => {
  for (const origin of [PUBLIC_ORIGIN, 'http://localhost:5173']) {
    assert.equal(mediaUrl('/uploads/artifacts/example.jpg', origin), '/uploads/artifacts/example.jpg')
    assert.equal(mediaUrl('http://localhost:8000/uploads/artifacts/example.jpg?size=2', origin),
      '/uploads/artifacts/example.jpg?size=2')
    assert.equal(mediaUrl('http://127.0.0.1:8000/api/tts/synthesize?text=Hello&lang=en', origin),
      '/api/tts/synthesize?text=Hello&lang=en')
    assert.equal(mediaUrl('http://[::1]:8001/synthesize?text=Xin%20ch%C3%A0o&lang=vi', origin),
      '/api/tts/synthesize?text=Xin%20ch%C3%A0o&lang=vi')
  }
})

test('external HTTPS sources are preserved and HTTP sources avoid mixed content', () => {
  const secureAudio = 'https://cdn.example.org/audio.mp3?version=1'
  assert.equal(mediaUrl(secureAudio, PUBLIC_ORIGIN), secureAudio)
  assert.equal(mediaUrl('//cdn.example.org/image.jpg', PUBLIC_ORIGIN), 'https://cdn.example.org/image.jpg')
  assert.equal(mediaUrl('http://cdn.example.org/audio.mp3', PUBLIC_ORIGIN), 'https://cdn.example.org/audio.mp3')
  assert.equal(mediaUrl('http://cdn.example.org/audio.mp3', 'http://localhost:5173'), 'http://cdn.example.org/audio.mp3')
})

test('same-origin static media works on localhost and HTTPS while cross-port TTS uses the API', () => {
  for (const origin of ['http://localhost:5173', 'http://127.0.0.1:8000', PUBLIC_ORIGIN]) {
    assert.equal(mediaUrl('/assets/example.jpg?version=2', origin), '/assets/example.jpg?version=2')
    assert.equal(mediaUrl(`${origin}/assets/example.jpg`, origin), '/assets/example.jpg')
    assert.equal(mediaUrl('http://localhost:8001/synthesize?text=Hello&lang=en', origin),
      '/api/tts/synthesize?text=Hello&lang=en')
    assert.equal(mediaUrl('http://127.0.0.1:3306/private', origin), undefined)
  }
})

test('media cannot navigate to unsupported local services or unsafe protocols', () => {
  for (const value of [null, '', '  ', 'javascript:alert(1)', 'file:///C:/private.txt',
    'http://localhost:3306/database', 'http://127.0.0.1:8001/health', 'https://user:password@cdn.example.org/a.mp3']) {
    assert.equal(mediaUrl(value, PUBLIC_ORIGIN), undefined, String(value))
  }
})

test('QR links use the public browsing origin despite stale local configuration', () => {
  assert.equal(resolvePublicUrl('', PUBLIC_ORIGIN), PUBLIC_ORIGIN)
  assert.equal(resolvePublicUrl('http://localhost:5173', PUBLIC_ORIGIN), PUBLIC_ORIGIN)
  assert.equal(resolvePublicUrl('https://127.0.0.1', PUBLIC_ORIGIN), PUBLIC_ORIGIN)
  assert.equal(resolvePublicUrl('http://old.example.org', PUBLIC_ORIGIN), PUBLIC_ORIGIN)
  assert.equal(resolvePublicUrl(PUBLIC_ORIGIN + '/', 'http://localhost:8000'), PUBLIC_ORIGIN)
  assert.equal(resolvePublicUrl('https://canonical.example.org', PUBLIC_ORIGIN), 'https://canonical.example.org')
})

test('invalid QR origins fall back to the actual website without exposing credentials', () => {
  for (const value of ['invalid', 'javascript:alert(1)', 'https://user:password@example.org',
    'https://example.org/unserved/path', 'https://example.org/?secret=x', 'https://example.org/#x']) {
    assert.equal(resolvePublicUrl(value, PUBLIC_ORIGIN), PUBLIC_ORIGIN)
  }
  for (const value of ['http://localhost:8000', 'http://127.0.0.2', 'https://[::1]']) {
    assert.equal(isLoopbackUrl(value), true)
  }
  assert.equal(isLoopbackUrl(PUBLIC_ORIGIN), false)
})
