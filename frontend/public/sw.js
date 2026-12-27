const CACHE_NAME = 'breastcare-shell-v2'
const SHELL_URLS = ['/', '/login', '/manifest.webmanifest', '/favicon.svg', '/icons/icon-192.png', '/icons/icon-512.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_URLS)).catch(() => undefined)
  )
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  )
})

async function networkFirst(request, options) {
  const controller = new AbortController()
  let timer
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      controller.abort()
      reject(new Error('Network timeout'))
    }, 4000)
  })
  try {
    return await Promise.race([fetch(request, { ...options, signal: controller.signal }), timeout])
  } finally {
    clearTimeout(timer)
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return

  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return

  // Never cache medical/authenticated API responses.
  if (url.pathname.startsWith('/v1/') || url.pathname.startsWith('/api/') || url.pathname === '/health') {
    return
  }

  if (url.pathname.startsWith('/assets/') &&
      (request.destination === 'image' || /\.(png|jpe?g|svg|webp|avif|gif|ico)$/i.test(url.pathname))) {
    event.respondWith(networkFirst(request, { cache: 'no-cache' }).then(async response => {
      if (response.ok && (response.headers.get('content-type') || '').startsWith('image/')) {
        const copy = response.clone()
        await caches.open(CACHE_NAME).then(cache => cache.put(request, copy)).catch(() => undefined)
      }
      return response
    }, () => caches.match(request)))
    return
  }

  if (request.mode === 'navigate') {
    event.respondWith(
      networkFirst(request).catch(async () => (await caches.match(request)) || caches.match('/'))
    )
    return
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached
      return fetch(request).then((response) => {
        if (response.ok && (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/'))) {
          const copy = response.clone()
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy))
        }
        return response
      })
    })
  )
})
