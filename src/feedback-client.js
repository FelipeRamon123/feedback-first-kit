'use strict';
(() => {
  let url='/api/report-assist';
  const entry=document.currentScript;
  const browserModule=new URL('./browser-transcriber.mjs',entry?.src||new URL('/src/feedback-client.js',location.href));
  let transcriptionMode='server',transcriptionFallback='off',locale='auto';
  async function req(path, init){
    const r=await fetch(path,{credentials:'same-origin',...init});
    const audio=path.endsWith('/transcribe');
    if(r.status===429)throw Error(audio?'Transcription is busy or has reached its limit. Wait a moment and try again.':'AI has reached a limit. You can still send the original.');
    if(audio&&r.status===415)throw Error('The recording format could not be read. Record again or type your feedback.');
    if(audio&&r.status===401)throw Error('Your session expired. Sign in again before recording.');
    if(audio&&(r.status===504||r.status===408))throw Error('Transcription timed out. Retry with the saved audio or type your feedback.');
    if(path.endsWith('/rewrite')&&(r.status===504||r.status===408))throw Error('The rewrite timed out (up to 30 seconds). Your original text was kept. You can send or try again.');
    if(r.status===409){
      const {code}=await r.json().catch(()=>({}));
      if(code==='rewrite_used')throw Object.assign(Error('AI has already responded to this report. Your text was kept and can still be sent.'),{code});
      if(code==='rewrite_pending')throw Error('A suggestion is already being prepared for this report.');
      throw Error('The page was updated. Reopen the page to send.');
    }
    if(r.status===413)throw Error(path.endsWith('/transcribe')?'The recording exceeded two minutes or the file size limit.':'The report exceeded the limit.');
    if(r.status===422)throw Error('No speech was detected. Record again or type your feedback.');
    if(!r.ok&&path.startsWith(url)){
      const info=await r.json().catch(()=>({}));
      if(info.code==='output')throw Error('No usable text was returned. Retry or type your feedback.');
    }
    if(!r.ok)throw Error(audio?'The transcription service did not respond. Retry or type your feedback.':path.startsWith(url)?'AI is unavailable. Your original is intact.':'Could not send. Your feedback was preserved.');
    const x=await r.json();if(x.ok===false)throw Error('The request could not be completed.');return x;
  }
  let settings=null,key='feedback-first.draft.v1';
  const ttl=15*60*1000;
  function options(){return settings||(settings=req(url,{signal:AbortSignal.timeout(4500)}).catch(()=>({})));}
  window.getFeedbackFeatures=async()=>{const f=await options();return (transcriptionMode==='browser'||transcriptionFallback==='browser')?{...f,transcribe:true}:f;};
  window.configureFeedbackClient=({assistEndpoint='/api/report-assist',namespace='default',transcriptionMode:mode='server',transcriptionFallback:fallback='off',locale:requestedLocale='auto'}={})=>{
    if(document.querySelector('report-composer')?.dialog?.open)throw Error('Close the report before configuring.');
    const parsed=new URL(assistEndpoint,location.href);
    if(parsed.origin!==location.origin||parsed.search||parsed.hash)throw Error('The API must use the same origin.');
    if(!/^[a-zA-Z0-9._-]{1,80}$/.test(namespace))throw Error('Invalid namespace.');
    if(!['server','browser'].includes(mode)||!['off','server','browser'].includes(fallback)||mode===fallback)throw Error('Invalid transcription configuration.');
    transcriptionMode=mode;transcriptionFallback=fallback;locale=requestedLocale;
    url=parsed.pathname.replace(/\/$/,'');key='feedback-first.draft.v2.'+namespace;settings=null;
  };
  const hex=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
  const valid=/^[a-f0-9]{32}$/;
  function access(storage,value=null,owner=null){
    try{
      const area=window[storage];
      if(value){area.setItem(key,JSON.stringify(value));return value;}
      const found=JSON.parse(area.getItem(key)||'null');
      if(!found)return null;
      if((owner&&found.owner===owner)||!Number.isFinite(found.savedAt)||Date.now()-found.savedAt>=ttl||!valid.test(found.owner)||!valid.test(found.context?.reportId)){
        area.removeItem(key);return null;
      }
      return found;
    }catch{return null;}
  }
  window.getFeedbackDraft=()=>access('sessionStorage')||access('localStorage');
  let warned=false;
  function warn(e){e.preventDefault();e.returnValue=true;}
  function guard(flag){
    if(flag===warned)return;
    warned=flag;
    if(flag)addEventListener('beforeunload',warn);else removeEventListener('beforeunload',warn);
  }
  function waitVisible(ms,signal){
    return new Promise((resolve,reject)=>{
      let timer;
      const clean=()=>{clearTimeout(timer);removeEventListener('pageshow',wake);
        document.removeEventListener('visibilitychange',wake);signal.removeEventListener('abort',abort);};
      const done=()=>{clean();resolve();};
      const abort=()=>{clean();reject(signal.reason||new DOMException('Aborted','AbortError'));};
      const wake=()=>{if(!document.hidden)done();else clearTimeout(timer);};
      if(signal.aborted){abort();return;}
      signal.addEventListener('abort',abort,{once:true});
      addEventListener('pageshow',wake);
      document.addEventListener('visibilitychange',wake);
      if(!document.hidden)timer=setTimeout(done,ms);
    });
  }
  const rewriteFailure={
    rewrite_used:'AI has already responded to this report. Your original text was kept.',
    timeout:'The rewrite timed out (up to 30 seconds). Your original text was kept. You can send or try again.',
    quota:'Free routes are temporarily unavailable. Your original text was kept.',
    cancelled:'The rewrite was canceled. Your original text was kept.',
  };
  const explain={
    timeout:'Transcription timed out. Your audio was preserved; retry or type your feedback.',
    audio:'No speech was detected. Record again or type your feedback.',
    duration:'The recording exceeded two minutes or the file size limit.',
    too_large:'The recording exceeded the file size limit.',
    format:'Could not read the audio format. Record again or type your feedback.',
    interrupted:'The server restarted during transcription. Record again or type your feedback.',
    busy:'Transcription is busy. Wait a moment and try again.',
    quota:'Transcription has reached its limit. Try again later or type your feedback.',
    output:'Transcription returned no usable text. Record again or type your feedback.',
    unavailable:'Transcription did not respond. Record again or type your feedback.',
  };
  window.openFeedbackReport=async ({sendText,onSent,context={},recovered=null,targetLabel=''})=>{
    const composer=document.querySelector('report-composer');
    const selectedLocale=window.FeedbackKitI18n?.resolve(locale)||'en';
    const t=message=>window.FeedbackKitI18n?.text(selectedLocale,message)||message;
    if(composer.dialog?.open)return;
    await composer.stylesReady;
    const available=await options();
    if(composer.dialog?.open)return;
    const resumable=available.resumable===true;
    if(recovered?.job&&!resumable)throw Error('Could not access transcription yet. Reopen this page.');
    const state={context,owner:recovered?.owner||hex(),job:recovered?.job||null,
      accepted:!!recovered?.accepted,kind:recovered?.kind||'transcribe',snapshot:recovered?.snapshot||{}};
    function clearDraft(){
      access('sessionStorage',null,state.owner);access('localStorage',null,state.owner);
    }
    function save(){
      const {snapshot,owner,job,accepted,kind}=state;
      if(snapshot.dirty||job){
        const item={context,owner,job,accepted,kind,snapshot,savedAt:Date.now()};
        access('sessionStorage',item);
        access('localStorage',item);
      }else clearDraft();
    }
    const clear=()=>{clearDraft();guard(false);};
    const headers=()=>({'X-Report-Resume':state.owner});
    const base=url+'/jobs';
    async function poll(job,{signal,onProgress},kind){
      const voice=kind!=='rewrite';
      const deadline=Date.now()+ttl;
      let absent=0;
      while(!signal.aborted&&Date.now()<deadline){
        if(document.hidden)await waitVisible(0,signal);
        let r;
        try{r=await fetch(base+'/'+job,{credentials:'same-origin',headers:headers(),cache:'no-store',
          signal:AbortSignal.any([signal,AbortSignal.timeout(6500)])});}
        catch(e){if(signal.aborted)throw e;await waitVisible(2400,signal);continue;}
        if(r.status===401||r.status===403)throw Object.assign(Error('Your session expired. Sign in again to recover the text.'),{keepJob:true});
        if(r.status===404){
          if(!state.accepted&&++absent<4){await waitVisible(1500,signal);continue;}
          throw Error(voice?(state.accepted?'Transcription is no longer available. Record again or type your feedback.':'Audio upload was not confirmed. Record again or type your feedback.'):'Could not recover the suggestion. Your original text was kept.');
        }
        if(!r.ok){await waitVisible(2400,signal);continue;}
        const data=await r.json().catch(()=>null);
        if(!data){await waitVisible(2400,signal);continue;}
        state.accepted=true;save();
        if(data.state==='ready'&&typeof data.text==='string'&&data.text.trim())return voice?data.text:data;
        if(data.state!=='working')throw Object.assign(Error(voice?(explain[data.code]||explain.unavailable):(rewriteFailure[data.code]||'No suggestion was returned. Your original text was kept.')),{code:data.code});
        if(Number.isInteger(data.percent))onProgress?.(data.percent);
        await waitVisible(2200,signal);
      }
      if(signal.aborted)throw signal.reason;
      throw Error(voice?'Transcription expired. Record again or type your feedback.':'The suggestion expired. Your original text was kept.');
    }
    async function finish(job,opts,kind=state.kind){
      try{
        return await poll(job,opts,kind);
      }catch(e){
        if(e?.keepJob||opts.signal.aborted)throw e;
        state.job=null;state.accepted=false;save();throw e;
      }
    }
    async function start(input,opts,kind='transcribe'){
      const voice=kind==='transcribe';
      const {job,signal}=opts;
      state.job=job;state.kind=kind;state.accepted=false;save();
      let response;
      try{
        response=await fetch(voice?base:base+'/rewrite',{method:'POST',credentials:'same-origin',body:voice?input:JSON.stringify({text:input,...context}),
          headers:{...headers(),'Content-Type':voice?input.type:'application/json','X-Report-Job':job},
          signal:AbortSignal.any([signal,AbortSignal.timeout(40000)])});
      }catch(e){if(signal.aborted)throw e;}
      if(response?.status===202){state.accepted=true;save();}
      else if(response&&response.status<500){
        state.job=null;save();
        const code=(await response.json().catch(()=>({}))).code;
        throw Error(response.status===401?'Your session expired. Sign in again.':voice?(explain[code]||explain.unavailable):'Could not start the rewrite. Your text was kept.');
      }
      return finish(job,opts,kind);
    }
    const assist=(kind,input,signal,job)=>req(url+'/'+kind,{method:'POST',signal,
      headers:kind==='rewrite'?{'Content-Type':'application/json'}:{'Content-Type':input.type,'X-Report-Job':job},
      body:kind==='rewrite'?JSON.stringify({text:input,...context}):input}).then(r=>kind==='rewrite'?r:r.text);
    const local=transcriptionMode==='browser';
    const localJobs=new Set();
    const browserTranscribe=async(blob,opts)=>{localJobs.add(opts.job);try{
      if(state.job){state.job=null;state.accepted=false;save();}
      const provider=await import(browserModule.href);return await provider.transcribeBrowser(blob,opts);
    }finally{localJobs.delete(opts.job);}};
    const serverTranscribe=available.transcribe?(resumable?start:(blob,{signal,job})=>assist('transcribe',blob,signal,job)):null;
    const browserFallback=transcriptionMode==='server'&&transcriptionFallback==='browser';
    const primaryServer=browserFallback?async(blob,opts)=>{
      try{if(!serverTranscribe)throw Error('Transcription server unavailable.');
        return await serverTranscribe(blob,opts);
      }catch(e){if(opts.signal.aborted)throw e;throw Error(t(e?.message||'Server failure.')+t(' You can transcribe on your device; the first use may download about 260 MiB.'));}
    }:serverTranscribe;
    composer.open({
      locale:selectedLocale,targetLabel,
      restore:recovered?{...recovered.snapshot,job:state.job,kind:state.kind}:null,
      transcriptionProgress:local||resumable?null:(job,{signal})=>req(url+'/progress/'+job,{signal,cache:'no-store'}).then(r=>r.percent),
      rewrite:available.rewrite?(resumable?(value,opts)=>start(value,opts,'rewrite'):(text,{signal})=>assist('rewrite',text,signal)):null,
      transcribe:local?browserTranscribe:primaryServer,
      browserTranscription:local,
      browserFallback,
      transcribeFallback:local&&transcriptionFallback==='server'?serverTranscribe:browserFallback?browserTranscribe:null,
      fallbackLabel:browserFallback?'Transcribe on device':'Transcribe on server',
      fallbackTitle:browserFallback?'The first use may download about 260 MiB.':'Audio will be sent to the server for transcription.',
      resumeTranscription:resumable?finish:null,
      resumeRewrite:resumable&&available.rewrite?(job,opts)=>finish(job,opts,'rewrite'):null,
      onJobResult:()=>{state.job=null;state.accepted=false;},
      cancelTranscription:job=>{
        if(localJobs.has(job))return;
        state.job=null;state.accepted=false;save();
        return req(resumable?base+'/'+job+'/cancel':url+'/cancel/'+job,
          {method:'POST',headers:resumable?headers():{},keepalive:true});
      },
      onDraftState:snapshot=>{state.snapshot=snapshot;guard(snapshot.dirty||!!state.job);save();},
      onDiscard:clear,
      attachments:available.attachments===true,
      sendText,
      onSent:kind=>{clear();onSent?.(kind);},
    });
  };
})();

