'use strict';
(() => {
  const hex=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
  const TOKEN=/^[A-Za-z0-9_.:-]{1,100}$/;
  const sameOrigin=(value)=>{const u=new URL(value,location.href);if(u.origin!==location.origin||u.search||u.hash)throw Error('The endpoint must use the same origin.');return u.pathname;};
  const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),v=>v.toString(16).padStart(2,'0')).join('').slice(0,32);
  const to64=blob=>blob?new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(blob);}):null;
  function selector(el){
    if(el===document.body)return 'body:nth-of-type(1)';
    const path=[];
    for(let n=el;n&&n!==document.documentElement&&n!==document.body;n=n.parentElement){
      const tag=n.localName.toLowerCase();
      if(!/^[a-z][a-z0-9-]{0,49}$/.test(tag))throw Error('Unsupported element.');
      let i=1;for(let prev=n.previousElementSibling;prev;prev=prev.previousElementSibling)if(prev.localName===n.localName)i++;
      path.unshift(tag+':nth-of-type('+i+')');
    }
    const result='body:nth-of-type(1) > '+path.join(' > ');
    if(path.length===0||path.length>=32||result.length>800)throw Error('Unsupported element.');
    return result;
  }
  const entry=document.currentScript;
  const defaultAssets=entry?.src?new URL('.',entry.src).pathname:'/src/';
  let current=null,pendingInit=null;
  function loadScript(src){
    return new Promise((resolve,reject)=>{const script=document.createElement('script');script.src=src;
      script.onload=resolve;script.onerror=()=>{script.remove();reject(Error('Could not load '+src));};document.head.append(script);});
  }
  async function init({
    endpoint='/api/feedback',assistEndpoint='/api/report-assist',assets=defaultAssets,
    namespace='default',getViewId=null,selection=true,flags=true,
    showLauncher=true,onSent=null,onError=null,transcriptionMode='server',transcriptionFallback='off',locale='auto'
  }={}){
    if(current)return current;
    endpoint=sameOrigin(endpoint);assistEndpoint=sameOrigin(assistEndpoint);
    assets=sameOrigin(assets).replace(/\/$/,'')+'/';
    if(!window.isSecureContext)throw Error('Use HTTPS or localhost.');
    if(!window.FeedbackKitI18n)await loadScript(assets+'feedback-i18n.js');
    locale=window.FeedbackKitI18n.resolve(locale);
    const t=message=>window.FeedbackKitI18n.text(locale,message);
    if(!customElements.get('report-composer'))await loadScript(assets+'report-composer.js');
    if(!window.configureFeedbackClient)await loadScript(assets+'feedback-client.js');
    window.configureFeedbackClient({assistEndpoint,namespace,transcriptionMode,transcriptionFallback,locale});
    const features=await window.getFeedbackFeatures();selection=selection&&features.visualSelection===true;
    let composer=document.querySelector('report-composer');const ownsComposer=!composer;
    if(!composer){composer=document.createElement('report-composer');composer.setAttribute('isolated','');composer.setAttribute('sheet',assets+'report-composer-shadow.css');document.body.append(composer);}
    await composer.stylesReady;
    const host=document.createElement('div');host.setAttribute('data-feedback-ignore','true');host.lang=locale;document.body.append(host);
    const root=host.attachShadow({mode:'open'});
    const link=document.createElement('link');link.rel='stylesheet';link.href=assets+'feedback-widget.css';
    const ready=new Promise((resolve,reject)=>{link.onload=resolve;link.onerror=reject;});root.append(link);
    const launcher=document.createElement('button');launcher.type='button';launcher.className='launcher';launcher.setAttribute('aria-pressed','false');launcher.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 21V4c5-4 10 4 15 0v11c-5 4-10-4-15 0"/></svg><span></span>';launcher.querySelector('span').textContent=t('Feedback');
    const guide=document.createElement('div');guide.className='guide';guide.role='status';guide.hidden=true;guide.textContent=t('Tap an element or drag a region. Press Esc to cancel.');
    const halo=document.createElement('div');halo.className='highlight';halo.hidden=true;
    const surface=document.createElement('div');surface.className='selection-surface';surface.hidden=true;surface.setAttribute('aria-hidden','true');
    root.append(surface,launcher,guide,halo);await ready;
    launcher.hidden=!showLauncher||!selection;
    let active=false,hovered=null,opening=false,disposed=false,gesture=null,suppressedClick=null,cancelledPointer=null,choiceTimer=null;
    const controller=new AbortController(),opts={capture:true,signal:controller.signal};
    const error=e=>{if(onError)onError(e);else console.error('Feedback First:',e);};
    function targetOf(el){
      if(!(el instanceof Element)||el===document.body||el===document.documentElement||el.closest('[data-feedback-ignore],report-composer'))return null;
      const anchored=el.closest('[data-feedback-anchor]');
      if(anchored)return anchored;
      return el.closest('button,a,input,textarea,select,label,img,svg,canvas,video,iframe,article,section,figure,li,td,th,header,footer,nav')||el;
    }
    function show(el){
      hovered=targetOf(el);halo.classList.remove('region');halo.hidden=!active||!hovered;
      if(halo.hidden)return;
      const r=hovered.getBoundingClientRect();if(r.width<=0||r.height<=0){halo.hidden=true;return;}
      Object.assign(halo.style,{left:r.left+'px',top:r.top+'px',width:r.width+'px',height:r.height+'px'});
    }
    function setActive(value){
      active=Boolean(value)&&selection&&!disposed;launcher.setAttribute('aria-pressed',String(active));
      launcher.querySelector('span').textContent=t(active?'Cancel selection':'Feedback');
      guide.hidden=!active;surface.hidden=!active;
      if(!active){clearTimeout(choiceTimer);choiceTimer=null;if(gesture)cancelledPointer=gesture.id;clearGesture();hovered=null;halo.classList.remove('region');halo.hidden=true;}
    }
    async function sendContext(context,recovered=null,label=''){
      if(disposed||opening||composer.dialog?.open)return;opening=true;
      try{
        await window.openFeedbackReport({context,recovered,targetLabel:label,sendText:async(text,{signal,attachment})=>{
          const res=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({...context,text,image:await to64(attachment)}),signal});
          if(!res.ok)throw Error('Could not send. Your feedback was preserved.');
        },onSent:kind=>{onSent?.(context,kind);}});
      }catch(e){error(e);}finally{opening=false;}
    }
    async function choose(el,region=null){
      const chosen=region&&el===document.body?el:targetOf(el);if(!chosen)return;
      setActive(false);
      try{
        const path=selector(chosen);
        const raw=chosen.getAttribute('data-feedback-anchor'),anchor=raw&&TOKEN.test(raw)?raw:null;
        const view=getViewId?getViewId():('page:'+await hash(location.pathname));
        if(typeof view!=='string'||!TOKEN.test(view))throw Error('Invalid view ID.');
        const componentId=anchor||('visual:'+await hash(view+'\n'+path));
        await sendContext(Object.freeze({componentId,reportId:hex(),selection:Object.freeze({viewId:view,selector:path,anchor,...(region?{region:Object.freeze(region)}:{})})}),null,'');
      }catch(e){error(e);}
    }
    const threshold=10;
    function clearGesture(){
      const g=gesture;gesture=null;
      if(g&&surface.hasPointerCapture(g.id))surface.releasePointerCapture(g.id);
    }
    function hit(x,y){
      // Only the temporary selection surface is transparent for this hit-test.
      surface.style.pointerEvents='none';
      try{return document.elementFromPoint(x,y);}finally{surface.style.pointerEvents='';}
    }
    function point(e){
      return {x:Math.max(0,Math.min(innerWidth,Math.round(e.clientX))),
        y:Math.max(0,Math.min(innerHeight,Math.round(e.clientY)))};
    }
    function bounds(g,p){
      return {x:Math.min(g.x,p.x),y:Math.min(g.y,p.y),width:Math.abs(g.x-p.x),height:Math.abs(g.y-p.y)};
    }
    function regionAnchor(start,end){
      if(!start)return end;
      if(!end)return start;
      for(let n=start;n&&n!==document.body&&n!==document.documentElement;n=n.parentElement){
        if(n.contains(end)&&targetOf(n))return targetOf(n);
      }
      return document.body;
    }
    function paintRegion(r){
      halo.hidden=false;halo.classList.add('region');
      Object.assign(halo.style,{left:r.x+'px',top:r.y+'px',width:r.width+'px',height:r.height+'px'});
    }
    const swallow=e=>{e.preventDefault();e.stopImmediatePropagation();};
    const onSurface=e=>e.composedPath().includes(surface);
    function completeChoice(target,region=null){
      // Let the browser finish the touch sequence before a modal changes hit-testing.
      clearTimeout(choiceTimer);
      choiceTimer=setTimeout(()=>{choiceTimer=null;if(active)void choose(target,region);},60);
    }
    launcher.onclick=()=>setActive(!active);
    // The overlay exists only while selecting, so the page remains normally scrollable.
    document.addEventListener('pointerdown',e=>{
      suppressedClick=null;cancelledPointer=null;
      if(!active||!onSurface(e))return;
      e.stopImmediatePropagation();if(!e.isPrimary||e.button!==0||gesture||choiceTimer!==null)return;
      const p=point(e),raw=hit(e.clientX,e.clientY),start=targetOf(raw);
      if(!start&&raw!==document.body&&raw!==document.documentElement)return;
      gesture={...p,id:e.pointerId,start};
      surface.setPointerCapture(e.pointerId);
    },opts);
    document.addEventListener('pointermove',e=>{
      if(!active||!onSurface(e))return;
      e.stopImmediatePropagation();
      if(gesture&&gesture.id===e.pointerId){
        const r=bounds(gesture,point(e));
        if(r.width>=threshold||r.height>=threshold)paintRegion(r);
      }else if(!gesture)show(hit(e.clientX,e.clientY));
    },opts);
    document.addEventListener('pointerup',e=>{
      if(cancelledPointer===e.pointerId){cancelledPointer=null;swallow(e);suppressedClick={id:e.pointerId,x:e.clientX,y:e.clientY,at:performance.now()};return;}
      if(!active||!onSurface(e))return;
      e.stopImmediatePropagation();if(!gesture||gesture.id!==e.pointerId)return;
      const g=gesture,p=point(e),r=bounds(g,p),raw=hit(e.clientX,e.clientY),end=targetOf(raw);
      // A pointerup may still synthesize click after the surface is hidden.
      suppressedClick={id:e.pointerId,x:e.clientX,y:e.clientY,at:performance.now()};
      clearGesture();halo.classList.remove('region');halo.hidden=true;
      if(r.width>=threshold&&r.height>=threshold){
        const target=regionAnchor(g.start,end)||((raw===document.body||raw===document.documentElement)?document.body:null);
        const region={...r,viewportWidth:innerWidth,viewportHeight:innerHeight,scrollX:Math.round(scrollX),scrollY:Math.round(scrollY)};
        if(target)completeChoice(target,region);
      }else if(r.width<threshold&&r.height<threshold&&g.start)completeChoice(g.start);
    },opts);
    function cancelGesture(e){
      if(gesture&&e.pointerId===gesture.id){clearGesture();halo.classList.remove('region');halo.hidden=true;}
    }
    document.addEventListener('pointercancel',cancelGesture,opts);
    document.addEventListener('contextmenu',e=>{if(active&&onSurface(e))swallow(e);},opts);
    for(const type of ['mousedown','mouseup','touchstart','touchmove','touchend'])document.addEventListener(type,e=>{if(active&&onSurface(e))e.stopImmediatePropagation();},opts);
    surface.addEventListener('lostpointercapture',cancelGesture);
    document.addEventListener('focusin',e=>{if(active&&!gesture)show(e.target);},opts);
    document.addEventListener('scroll',()=>{if(active&&hovered&&!gesture)show(hovered);},opts);
    window.addEventListener('resize',()=>{if(gesture){clearGesture();halo.classList.remove('region');halo.hidden=true;}else if(active&&hovered)show(hovered);},opts);
    document.addEventListener('click',e=>{
      const s=suppressedClick;
      if(s&&performance.now()-s.at<1000&&e.detail>0&&((typeof e.pointerId==='number'&&e.pointerId===s.id)||(Math.abs(e.clientX-s.x)<=3&&Math.abs(e.clientY-s.y)<=3))){
        suppressedClick=null;swallow(e);return;
      }
      if(e.target===host){if(onSurface(e))swallow(e);return;}
      if(active){const selected=targetOf(e.target);if(!selected)return;swallow(e);void choose(selected);return;}
      if(flags){const button=e.target.closest?.('[data-feedback-target]');
        if(!button||button.closest('[data-feedback-ignore]'))return;
        const componentId=button.getAttribute('data-feedback-target');
        if(!TOKEN.test(componentId))return;e.preventDefault();e.stopImmediatePropagation();
        void sendContext(Object.freeze({componentId,reportId:hex()}),null,'');
      }
    },opts);
    document.addEventListener('keydown',e=>{
      suppressedClick=null;if(!active)return;
      if(e.key==='Escape'){e.preventDefault();setActive(false);launcher.focus();}
      else if((e.key==='Enter'||e.key===' ')&&e.target!==host&&targetOf(e.target)){e.preventDefault();e.stopImmediatePropagation();void choose(e.target);}
    },opts);
    current=Object.freeze({activate:()=>setActive(true),cancel:()=>setActive(false),
      open:(id)=>{if(!TOKEN.test(id))throw Error('Invalid ID.');return sendContext({componentId:id,reportId:hex()},null,'');},
      destroy:()=>{if(composer.dialog?.open)throw Error('Close the report before removing the widget.');setActive(false);disposed=true;controller.abort();host.remove();if(ownsComposer)composer.remove();current=null;}
    });
    const draft=window.getFeedbackDraft();
    if(draft)void sendContext(draft.context,draft,'');
    return current;
  }
  window.initFeedbackKit=(opts={})=>current?Promise.resolve(current):pendingInit||(pendingInit=init(opts).finally(()=>{pendingInit=null;}));
  if(entry?.hasAttribute('data-feedback-init')){
    const d=entry.dataset;
    const auto=()=>window.initFeedbackKit({
      endpoint:d.feedbackEndpoint||'/api/feedback',assistEndpoint:d.feedbackAssist||'/api/report-assist',namespace:d.feedbackNamespace||'default',
      selection:d.feedbackSelection!=='false',flags:d.feedbackFlags!=='false',showLauncher:d.feedbackLauncher!=='false',
      transcriptionMode:d.feedbackTranscription||'server',transcriptionFallback:d.feedbackTranscriptionFallback||'off',locale:d.feedbackLocale||'auto'
    }).catch(e=>console.error('Feedback First:',e));
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',auto,{once:true});else void auto();
  }
})();

