/**
 * Service worker for the Sensory Platform runner SPA.
 *
 * Caching strategy:
 *   /run/assets/*   → cache-first  (content-hashed, safe to cache forever)
 *   /run/* navigate → network-first, fallback to cached app shell or offline.html
 *   everything else → network-only
 *
 * Background Sync:
 *   Tag "outbox-sync" drains the IndexedDB outbox even when the tab is closed.
 *
 * Updates:
 *   skipWaiting() is called on install so new versions activate immediately.
 *   The app shell also responds to a "skip-waiting" postMessage (belt-and-braces).
 *   Bump CACHE_NAME whenever the app shell content changes.
 */

const CACHE_NAME = "sensory-runner-v3";
const APP_SHELL  = ["/run/", "/run/index.html", "/run/offline.html"];
const API_BASE   = self.location.origin + "/api/v1";

// ── Install ───────────────────────────────────────────────────────────────────

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(APP_SHELL))
      .then(() => self.skipWaiting()),
  );
});

// ── Activate ──────────────────────────────────────────────────────────────────

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))),
      )
      .then(() => self.clients.claim()),
  );
});

// ── Message (skip-waiting from update banner) ─────────────────────────────────

self.addEventListener("message", (event) => {
  if (event.data?.type === "skip-waiting") {
    self.skipWaiting();
  }
});

// ── Fetch ─────────────────────────────────────────────────────────────────────

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  if (url.origin !== self.location.origin || !url.pathname.startsWith("/run")) return;

  // Cache-first for hashed assets (safe to cache indefinitely)
  if (url.pathname.includes("/assets/")) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((response) => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((c) => c.put(request, clone));
          }
          return response;
        });
      }),
    );
    return;
  }

  // Network-first for navigation; fall back to app shell, then offline page
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((c) => c.put(request, clone));
          }
          return response;
        })
        .catch(() =>
          caches
            .match(request)
            .then(
              (hit) =>
                hit ||
                caches.match("/run/") ||
                caches.match("/run/index.html") ||
                caches.match("/run/offline.html"),
            ),
        ),
    );
    return;
  }

  // Network-first for everything else within /run (manifest, icons, etc.)
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((c) => c.put(request, clone));
        }
        return response;
      })
      .catch(() => caches.match(request)),
  );
});

// ── Background Sync ───────────────────────────────────────────────────────────
// Fires when connectivity is restored, even if the runner tab is closed.

self.addEventListener("sync", (event) => {
  if (event.tag === "outbox-sync") {
    event.waitUntil(drainOutboxFromSW());
  }
});

// IndexedDB helpers — inline copy for SW context (cannot import TS modules)
const IDB_NAME  = "sensory-outbox";
const IDB_STORE = "entries";

function swOpenDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(IDB_NAME, 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore(IDB_STORE, { autoIncrement: true, keyPath: "id" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror  = () => reject(req.error);
  });
}

function swGetAll(db) {
  return new Promise((resolve, reject) => {
    const tx  = db.transaction(IDB_STORE, "readonly");
    const req = tx.objectStore(IDB_STORE).getAll();
    req.onsuccess = () => resolve(req.result);
    req.onerror   = () => reject(req.error);
  });
}

function swDelete(db, id) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(IDB_STORE, "readwrite");
    tx.objectStore(IDB_STORE).delete(id);
    tx.oncomplete = () => resolve();
    tx.onerror    = () => reject(tx.error);
  });
}

async function drainOutboxFromSW() {
  const db      = await swOpenDb();
  const entries = await swGetAll(db);
  let drained   = 0;

  for (const entry of entries) {
    try {
      const url = entry.type === "response"
        ? `${API_BASE}/run/sessions/${entry.sessionId}/responses`
        : `${API_BASE}/run/sessions/${entry.sessionId}/timeseries`;

      const res = await fetch(url, {
        method:  "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Session-Token": entry.sessionToken,
        },
        body: JSON.stringify(entry.payload),
      });

      // 2xx or 409 Conflict (already submitted) = success
      if (res.ok || res.status === 409) {
        await swDelete(db, entry.id);
        drained++;
      }
    } catch {
      // Still offline — leave entry for next sync attempt
    }
  }

  db.close();

  if (drained > 0) {
    // Tell all open clients to refresh their outbox count
    const clients = await self.clients.matchAll({ includeUncontrolled: true });
    clients.forEach((c) => c.postMessage({ type: "outbox-drained" }));
  }
}
