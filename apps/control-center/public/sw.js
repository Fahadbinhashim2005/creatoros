self.addEventListener('fetch',event=>{
  if(event.request.mode==='navigate'){
    event.respondWith(fetch(event.request).catch(()=>new Response('<!doctype html><html lang="en"><meta name="viewport" content="width=device-width"><body style="background:#09090b;color:#eee;font:17px system-ui;padding:10%"><h1 style="color:#c5ff41">CreatorOS</h1><p>The local studio is offline. Start CreatorOS on this laptop and reload.</p><a style="color:#c5ff41" href="/">Try again</a></body></html>',{headers:{'Content-Type':'text/html','Cache-Control':'no-store'}})))
  }
})
