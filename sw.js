// Appen har flyttet til finnreinmerke.no. Denne fjerner den lagrede kopien av den gamle appen og avregistrerer seg selv. Det brukeren har lagret (localStorage), røres ikke.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const k of await caches.keys())if(k.startsWith('reinmerker-'))await caches.delete(k);await self.clients.claim();const v=await self.clients.matchAll({type:'window'});await self.registration.unregister();for(const c of v)c.navigate(c.url).catch(()=>{})})()));
