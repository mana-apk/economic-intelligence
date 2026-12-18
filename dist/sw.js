self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith('eip-'))await caches.delete(key);await self.clients.claim();await self.registration.unregister()})()));
// No fetch interception or offline cache.
