// The website no longer installs as an app. Browsers that saved the old worker get this one,
// which clears its cache and unregisters itself.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.map(k => caches.delete(k))))
    .then(() => self.registration.unregister()));
});
