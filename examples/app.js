const id=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
const status=document.querySelector('#status');
function select(view){document.querySelectorAll('main>section').forEach(s=>s.hidden=s.id!==view);document.querySelectorAll('[data-show]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.show===view)));}
document.querySelectorAll('[data-show]').forEach(b=>b.onclick=()=>select(b.dataset.show));
const to64=async blob=>{if(!blob)return null;return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(blob);});};
async function open(context,recovered=null){
 await window.openFeedbackReport({context,recovered,sendText:async(text,{signal,attachment})=>{
 const r=await fetch('/api/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...context,text,image:await to64(attachment)}),signal});
 if(!r.ok)throw Error('Could not send. Your feedback was preserved.');
 },onSent:()=>{status.textContent='Feedback saved to local SQLite.';}});
}
document.querySelectorAll('[data-target]').forEach(b=>b.onclick=()=>open({componentId:b.dataset.target,reportId:id()}));
select('dashboard');
const draft=window.getFeedbackDraft();
if(draft){const target=draft.context.componentId;if(document.querySelector('[data-target="'+CSS.escape(target)+'"]')){select(target.startsWith('music.')?'music':target.split('.')[0]);open(draft.context,draft).catch(()=>{status.textContent='Could not recover the draft.';});}}
