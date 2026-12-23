'use strict';
const status=document.querySelector('#status');
function select(view){document.querySelectorAll('main>section').forEach(s=>s.hidden=s.id!==view);document.querySelectorAll('[data-show]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.show===view)));}
document.querySelectorAll('[data-show]').forEach(b=>b.onclick=()=>select(b.dataset.show));
select('dashboard');
window.initFeedbackKit({
 namespace:'feedback-first-demo',
 transcriptionMode:location.pathname==='/browser-asr'?'browser':'server',
 transcriptionFallback:location.pathname==='/browser-asr'?'server':location.pathname==='/browser-asr-fallback'?'browser':'off',
 getViewId:()=>document.querySelector('main>section:not([hidden])')?.id||'dashboard',
 onSent:()=>{status.textContent='Feedback saved to local SQLite.';},
 onError:()=>{status.textContent='Could not start feedback. Try again.';}
}).catch(()=>{status.textContent='Could not load the widget.';});

