'use strict';
(() => {
  const name='report-composer', REPORT_MAX=3600, TRANSCRIPT_MAX=16000;
  if (customElements.get(name)) return;
  const MIC='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2.5" width="6" height="12" rx="3"/><path d="M5 10v1a7 7 0 0 0 14 0v-1M12 18v4m-3 0h6"/></svg>';
  const SPARK='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z"/></svg>';
  const fmts=['audio/webm;codecs=opus','audio/mp4;codecs=mp4a.40.2','audio/ogg;codecs=opus','audio/webm','audio/mp4','audio/ogg'];
  const stopTracks=s=>s?.getTracks().forEach(t=>t.stop());
  class ReportComposer extends HTMLElement {
    connectedCallback(){
      if(this.dialog)return;
      const isolated=this.hasAttribute('isolated');
      const root=isolated?this.attachShadow({mode:'open'}):this;
      root.innerHTML='<dialog aria-labelledby="rc-title"><form><h2 id="rc-title">Send feedback</h2><p data-target-label hidden></p><div data-editor><section data-comparison hidden aria-labelledby="rc-comparison"><h3 id="rc-comparison" tabindex="-1">Compare texts</h3><div class="rc-original"><details data-original-box><summary>Original</summary><div data-original tabindex="0" role="region" aria-label="Original text"></div></details><button type="button" data-restore>Restore original</button></div></section><label for="rc-text" data-label>Describe the issue or idea.</label><p id="rc-help" data-help>If helpful, attach a screenshot or reference image.</p><textarea id="rc-text" data-text rows="5" aria-describedby="rc-help"></textarea><p data-count hidden></p><div class="rc-tools"><button type="button" data-mic aria-label="Record audio" title="Record audio">'+MIC+'</button><button type="button" data-ai>'+SPARK+' Improve with AI</button><button type="button" data-retry>Retry transcription</button><button type="button" data-transcribe-fallback hidden>Transcribe on server</button><button type="button" data-record-again>Record again</button></div><div data-image-actions><input type="file" data-image-input accept="image/png,image/jpeg,image/webp" hidden><button type="button" data-image-add>Attach image</button><img data-image-preview alt="Attached image preview" hidden><button type="button" data-image-remove hidden>Remove image</button></div></div><div data-capture hidden><span data-rec-label>Recording</span><span data-clock aria-label="Recording time">0:00</span><canvas data-wave width="320" height="44" aria-hidden="true"></canvas></div><p data-note>Do not include personal or contact information.</p><p data-status role="status" aria-live="polite"></p><div data-transcribe-meter hidden><progress max="100" aria-label="Transcription progress"></progress><span data-percent aria-hidden="true"></span></div><div class="rc-actions"><button type="button" data-cancel>Cancel</button><button type="button" data-stop>Stop and transcribe</button><button type="submit">Send feedback</button></div></form></dialog>';
      if(isolated){
        const link=document.createElement('link');link.rel='stylesheet';link.href=this.getAttribute('sheet')||'/src/report-composer-shadow.css';
        this.stylesReady=new Promise((resolve,reject)=>{link.onload=resolve;link.onerror=()=>reject(Error('Could not load the form styles.'));});
        // Prevent an unhandled rejection before a user opens the widget.
        this.stylesReady.catch(()=>{});root.prepend(link);
      }else this.stylesReady=Promise.resolve();
      this.dialog=root.querySelector('dialog');
      this.fields={form:root.querySelector('form'),submit:root.querySelector('button[type=submit]')};
      const f=this.fields;
      for(const key of ['target-label','editor','text','label','count','mic','ai','comparison','original-box','original','restore','retry','transcribe-fallback','capture','clock','wave','note','status','cancel','stop','transcribe-meter','percent','image-actions','image-input','image-add','image-preview','image-remove','help','record-again'])f[key]=root.querySelector('[data-'+key+']');
      f['image-add'].onclick=()=>f['image-input'].click();
      f['image-input'].onchange=()=>this.selectImage();
      f['image-remove'].onclick=()=>{this.clearImage();this.say('Image removed.');this.refresh();f['image-add'].focus();};
      f.mic.onclick=()=>this.record();
      f.stop.onclick=()=>this.stop();
      f.retry.onclick=()=>this.assist('transcribe');
      f['transcribe-fallback'].onclick=()=>this.assist('transcribe',null,true);
      f['record-again'].onclick=()=>{this.dropAudio();this.say('');this.refresh();void this.record();};
      f.ai.onclick=()=>this.assist('rewrite');
      f.restore.onclick=()=>{
        if(this.original===null||this.sending)return;
        this.draft=this.original;f.text.value=this.original;
        this.say('Original text restored.');this.refresh();
        this.focusComparison();
      };
      f.text.oninput=()=>{this.draft=f.text.value;this.say('');this.refresh();};
      f.cancel.onclick=()=>this.cancel();
      f.form.onsubmit=e=>{e.preventDefault();this.send();};
      this.dialog.addEventListener('cancel',e=>{e.preventDefault();this.cancel();});
      this.dialog.addEventListener('close',()=>{if(!this.dialog.open)this.reset();});
    }
    disconnectedCallback(){this.reset(false);}
    t(message){return window.FeedbackKitI18n?.text(this.locale||'en',message)??message;}
    localizeLabels(){
      const f=this.fields,t=message=>this.t(message),q=selector=>this.dialog.querySelector(selector);
      this.dialog.lang=this.locale||'en';
      q('#rc-title').textContent=t('Send feedback');
      q('#rc-comparison').textContent=t('Compare texts');
      f['original-box'].querySelector('summary').textContent=t('Original');
      f.original.setAttribute('aria-label',t('Original text'));
      f.restore.textContent=t('Restore original');
      f.mic.setAttribute('aria-label',t('Record audio'));f.mic.title=t('Record audio');
      f.ai.lastChild.nodeValue=' '+t('Improve with AI');
      f.retry.textContent=t('Retry transcription');
      f['record-again'].textContent=t('Record again');
      f['image-add'].textContent=t('Attach image');
      f['image-preview'].alt=t('Attached image preview');
      f['image-remove'].textContent=t('Remove image');
      q('[data-rec-label]').textContent=t('Recording');
      f.clock.setAttribute('aria-label',t('Recording time'));
      f.note.textContent=t('Do not include personal or contact information.');
      f['transcribe-meter'].querySelector('progress').setAttribute('aria-label',t('Transcription progress'));
      f.stop.textContent=t('Stop and transcribe');
      f.submit.textContent=t('Send feedback');
    }

    open(options){
      if(!this.dialog)throw Error('Add the component to the page before opening it.');
      if(this.dialog.open)return;
      this.reset();this.options=options;
      this.locale=window.FeedbackKitI18n?.resolve(options.locale||this.getAttribute('lang')||'auto')||'en';
      this.localizeLabels();
      this.fields['target-label'].textContent=options.targetLabel||'';this.fields['target-label'].hidden=!options.targetLabel;
      const saved=options.restore||{};
      this.draft=saved.draft||'';this.fields.text.value=this.draft;
      this.original=typeof saved.original==='string'?saved.original:null;
      if(this.original!==null){this.fields.original.textContent=this.original;this.fields['original-box'].open=true;}
      this.rewriteDone=saved.rewriteDone===true;
      this.dialog.showModal();this.refresh();
      if(saved.interrupted&&!saved.job)this.say('The recording did not finish. You can record again.');
      else if(saved.hadImage)this.say('Your text was recovered. Attach the image again if needed.');this.dialog.querySelector('h2').setAttribute('tabindex','-1');this.dialog.querySelector('h2').focus();
      if(saved.job&&saved.kind==='rewrite'&&options.resumeRewrite)void this.assist('rewrite',saved.job);
      else if(saved.job&&options.resumeTranscription)void this.assist('transcribe',saved.job);
    }
    clearImage(){
      this.imageVersion=(this.imageVersion||0)+1;
      if(this.imageUrl) URL.revokeObjectURL(this.imageUrl);
      this.imageUrl=null;this.imageFile=null;this.imageChecking=false;
      this.fields['image-input'].value='';this.fields['image-preview'].removeAttribute('src');
    }
    async selectImage(){
      const f=this.fields,input=f['image-input'],file=input.files[0];
      if(!file||this.imageChecking||this.sending||!this.options?.attachments)return;
      if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size<1||file.size>5*1024*1024){
        input.value='';this.say('Choose a PNG, JPG or WebP image up to 5 MB.');return;
      }
      const rev=this.imageVersion=(this.imageVersion||0)+1;
      this.imageChecking=true;this.refresh();
      let url=null;
      try{
        // Keep the Android picker lease until the bytes are copied.
        const bytes=await file.arrayBuffer();
        if(rev!==this.imageVersion||!this.dialog.open)return;
        if(bytes.byteLength!==file.size)throw Error('incomplete image');
        const stable=new Blob([bytes],{type:file.type});
        url=URL.createObjectURL(stable);
        const probe=new Image();probe.src=url;
        await probe.decode();
        if(rev!==this.imageVersion||!this.dialog.open)return;
        if(this.imageUrl)URL.revokeObjectURL(this.imageUrl);
        this.imageUrl=url;this.imageFile=stable;f['image-preview'].src=url;url=null;
        this.say('Image attached.');
      }catch{
        if(rev===this.imageVersion)this.say('Could not read the image. Choose the file again or send without an attachment.');
      }finally{
        if(url)URL.revokeObjectURL(url);
        if(rev===this.imageVersion){
          input.value='';this.imageChecking=false;this.refresh();
          if(this.imageFile)f['image-remove'].focus();
        }
      }
    }
    say(message){this.fields.status.textContent=this.t(message);}
    focusComparison(){
      this.fields.comparison.querySelector('h3').focus({preventScroll:true});
      this.dialog.scrollTop=0;
    }
    refresh(){
      const f=this.fields,o=this.options||{}, rec=!!this.recorder||!!this.micPending, converting=this.working==='transcribe', rewriting=this.working==='rewrite', capture=rec&&!converting;
      const edit=!rec&&!converting&&!rewriting, compare=this.original!==null, source=(this.draft||'').trim();
      this.dialog.dataset.state=converting?'transcribing':rewriting?'rewriting':capture?'recording':compare?'compare':'edit';
      f.editor.hidden=!edit;f.text.readOnly=rewriting||!!this.sending;
      f.comparison.hidden=!compare;
      f.restore.disabled=!!this.sending||this.draft===this.original;
      f.label.textContent=this.t(compare?'Text to send':'Describe the issue or idea');
      f.help.textContent=this.t(o.transcribe?'Type or record audio. If helpful, attach a screenshot or reference image.':'If helpful, attach a screenshot or reference image.');
      if(o.browserTranscription)f.help.textContent+=this.t(' Transcription runs on your device; the first use may download about 260 MiB.');
      f.help.hidden=compare||(!o.attachments&&!o.browserTranscription);
      f['image-actions'].hidden=!o.attachments;
      f['image-add'].hidden=!!this.imageFile;
      f['image-add'].disabled=!!this.sending||!!this.imageChecking;
      f['image-preview'].hidden=!this.imageFile;
      f['image-remove'].hidden=!this.imageFile;
      f['image-remove'].disabled=!!this.sending;
      f.count.textContent=(this.draft||'').length+' / '+REPORT_MAX+this.t(' characters');
      f.count.hidden=(this.draft||'').length<REPORT_MAX-200;
      f.mic.hidden=compare||!o.transcribe||!!this.clip;
      f.mic.disabled=rewriting||!!this.sending;
      f.ai.hidden=compare||!o.rewrite||!!this.rewriteDone||rewriting;
      f.ai.disabled=source.length<8||source.length>REPORT_MAX||!!this.sending;
      f.retry.hidden=compare||!this.clip||rewriting;
      f['transcribe-fallback'].hidden=!edit||compare||!this.clip||!o.transcribeFallback;
      f['transcribe-fallback'].textContent=this.t(o.fallbackLabel||'Alternative transcription method');
      f['transcribe-fallback'].title=this.t(o.fallbackTitle||'');
      f['transcribe-fallback'].disabled=!!this.sending;
      f['record-again'].hidden=compare||!this.clip||!o.transcribe||rewriting;
      f['record-again'].disabled=!!this.sending;
      f.capture.hidden=!capture||!this.recorder;
      f.stop.hidden=!capture||!this.recorder||this.recorder.state!=='recording';
      f.note.hidden=converting||rewriting||compare;
      f['transcribe-meter'].hidden=!converting;
      f.cancel.textContent=this.t(converting?'Cancel transcription':rewriting?'Cancel rewrite':'Cancel');
      f.cancel.disabled=!!this.sending;
      f.submit.hidden=!edit;
      f.submit.disabled=!!this.imageChecking||!!this.sending||rewriting||source.length<8||(this.draft||'').length>REPORT_MAX;
      if(this.dialog.open)o.onDraftState?.({draft:this.draft||'',original:this.original,rewriteDone:this.rewriteDone,
        dirty:!!(this.draft||this.imageFile||this.imageChecking||rec||converting||rewriting||this.sending||this.clip),
        interrupted:!!(rec||this.clip||converting),hadImage:!!this.imageFile});
    }
    cancelPending(notify=true){
      const request=this.pending, job=this.job, kind=this.working;
      this.pending=null;this.job=null;this.working=null;
      if(notify&&job){try{Promise.resolve(this.options?.cancelTranscription?.(job,kind)).catch(()=>{});}catch{}}
      request?.abort();
    }
    cancel(){
      if(this.sending)return;
      if(this.working==='rewrite'){
        this.cancelPending();this.say('Rewrite canceled. Your text was kept.');this.refresh();this.fields.text.focus();return;
      }
      if(this.working==='transcribe'||this.capture){
        this.cancelPending();this.dropAudio();this.say('');this.refresh();this.fields.text.focus();return;
      }
      this.options?.onDiscard?.();this.dialog.close();this.reset();
    }
    reset(notify=true){
      if(!this.fields)return;
      this.cancelPending(notify);this.sending=false;this.options=null;this.draft='';this.original=null;this.rewriteDone=false;
      this.clearImage();this.fields['target-label'].textContent='';this.fields['target-label'].hidden=true;this.fields.original.textContent='';this.fields['original-box'].open=false;
      this.dropAudio();this.fields.form.reset();this.say('');this.refresh();
    }
    startLevel(stream){
      this.stopLevel();const f=this.fields, start=performance.now();let analyser, source, samples, pen, bars=[];
      f.clock.textContent='0:00';
      const updateClock=()=>{const n=Math.min(120,Math.floor((performance.now()-start)/1000));f.clock.textContent=Math.floor(n/60)+':'+String(n%60).padStart(2,'0');};
      this.clockTick=setInterval(updateClock,250);
      try{
        const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)return;
        const ctx=this.levelContext=new Audio();source=ctx.createMediaStreamSource(stream);
        analyser=ctx.createAnalyser();analyser.fftSize=1024;source.connect(analyser);this.levelSource=source;
        const resumed=ctx.resume?.();resumed?.catch(()=>{});
        pen=f.wave.getContext('2d');if(!pen)return;
        const color=getComputedStyle(f.capture).color;
        samples=new Float32Array(analyser.fftSize);bars=Array(28).fill(0);
        let previous=0;
        const draw=now=>{
          if(this.levelContext!==ctx)return;
          if(now-previous>=33){
            previous=now;analyser.getFloatTimeDomainData(samples);
            let sum=0;for(const sample of samples)sum+=sample*sample;
            const level=Math.sqrt(sum/samples.length);
            bars.shift();bars.push(Math.max(0,Math.min(1,(level-.006)*6)));
            pen.clearRect(0,0,320,44);pen.fillStyle=color;
            bars.forEach((b,i)=>{const height=3+38*b;pen.fillRect(i*11.4+2,(44-height)/2,6,height);});
          }
          this.levelFrame=requestAnimationFrame(draw);
        };this.levelFrame=requestAnimationFrame(draw);
      }catch{/* The real recording and timer still work when visual analysis is unavailable. */}
    }
    stopLevel(){
      clearInterval(this.clockTick);cancelAnimationFrame(this.levelFrame);this.levelFrame=null;
      const ctx=this.levelContext;this.levelContext=null;
      try{this.levelSource?.disconnect();}catch{}this.levelSource=null;
      if(ctx)try{ctx.close()?.catch(()=>{});}catch{}
      try{this.fields.wave.getContext('2d')?.clearRect(0,0,320,44);}catch{}
    }
    dropAudio(){
      this.stopLevel();
      this.capture=null;this.micPending=false;clearTimeout(this.timer);
      const r=this.recorder;this.recorder=null;if(r?.state==='recording'){try{r.stop();}catch{}}
      stopTracks(this.stream);this.stream=null;this.clip=null;
    }
    stop(){if(this.recorder?.state==='recording'){this.recorder.stop();this.stopLevel();this.refresh();}}
    async record(){
      if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){this.say('Microphone unavailable. You can type your feedback.');return;}
      if(this.capture||this.clip||!this.dialog.open)return;
      const token=Symbol();this.capture=token;this.micPending=true;this.refresh();
      let stream;
      try{
        stream=await navigator.mediaDevices.getUserMedia({audio:true});
        if(this.capture!==token){stopTracks(stream);return;}
        this.stream=stream;
        const mime=fmts.find(m=>MediaRecorder.isTypeSupported?.(m));
        let rec;try{rec=new MediaRecorder(stream,{...(mime?{mimeType:mime}:{}),audioBitsPerSecond:64000});}catch{rec=new MediaRecorder(stream);}
        this.recorder=rec;const chunks=[];
        rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
        rec.onerror=()=>{if(this.capture===token){this.dropAudio();this.refresh();this.say('Recording failed. Try again or type your feedback.');}};
        rec.onstop=()=>{
          stopTracks(stream);
          if(this.capture!==token)return;
          this.stopLevel();clearTimeout(this.timer);this.recorder=null;this.stream=null;this.capture=null;
          const type=(chunks[0]?.type||rec.mimeType||mime||'').split(';')[0].replace(/^video\//,'audio/');
          const clip=new Blob(chunks,{type});
          if(!['audio/mp4','audio/webm','audio/ogg'].includes(type)||clip.size<16||clip.size>4*1024*1024){
            this.say('Could not prepare the audio. Try a shorter recording or type your feedback.');this.refresh();return;
          }
          this.clip=clip;void this.assist('transcribe');
        };
        rec.start();this.startLevel(stream);this.micPending=false;this.timer=setTimeout(()=>{if(this.capture===token)this.stop();},120000);
        this.say('');this.refresh();this.fields.stop.focus();
      }catch{
        stopTracks(stream);if(this.capture!==token)return;
        this.dropAudio();this.refresh();this.say('Could not access the microphone. Check permissions or type your feedback.');
      }
    }
    showProgress(percent){
      const p=this.fields['transcribe-meter'].querySelector('progress');
      if(!Number.isInteger(percent)||percent<0||percent>100){
        p.removeAttribute('value');this.fields.percent.textContent='';return;
      }
      // The backend may report completion before the actual text is ready.
      const n=Math.max(p.hasAttribute('value')?p.value:0,Math.min(99,percent));
      p.value=n;this.fields.percent.textContent=n+'%';
    }
    async assist(kind,resumeJob=null,forceFallback=false){
      const t=kind==='transcribe', f=this.fields;
      const resume=t?this.options?.resumeTranscription:this.options?.resumeRewrite;
      const fn=resumeJob?resume:forceFallback?this.options?.transcribeFallback:this.options?.[kind], source=resumeJob||(t?this.clip:this.draft.trim());
      if(!fn||!source||this.pending||this.sending||this.capture||!t&&!resumeJob&&(this.rewriteDone||source.length<8||source.length>REPORT_MAX))return;
      const request=new AbortController();this.pending=request;this.working=kind;
      const job=(t||resume)?(resumeJob||Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')):null;
      this.job=job;
      this.say(t?'Transcribing… This may take a moment.':'Improving text…');
      this.showProgress(null);this.refresh();f.cancel.focus();
      let polling;
      const poll=async()=>{
        if(this.pending!==request||!this.options?.transcriptionProgress)return;
        try{
          const n=await this.options.transcriptionProgress(job,{signal:AbortSignal.any([request.signal,AbortSignal.timeout(3500)])});
          if(this.pending===request&&Number.isInteger(n))this.showProgress(n);
        }catch{/* Never estimate progress on polling errors. */}
        if(this.pending===request)polling=setTimeout(poll,1700);
      };
      if(t)polling=setTimeout(poll,750);
      const hint=t?setTimeout(()=>{if(this.pending===request)this.say('Still transcribing…');},60000):null;
      const local=t&&!resumeJob&&(forceFallback?this.options?.browserFallback:this.options?.browserTranscription);
      const timer=resume&&!local?null:setTimeout(()=>{
        if(this.pending!==request)return;
        this.cancelPending();this.say(t?'Transcription took too long. Try a shorter recording or type your feedback.':'The operation took too long. You can try again.');this.refresh();
      },local?155000:t?260000:62000);
      try{
        const out=await fn(source,{signal:request.signal,job,onProgress:n=>{if(this.pending===request)this.showProgress(n);},onStatus:v=>{if(this.pending===request)this.say(v);}});
        if(this.pending!==request||!this.dialog.open)return;
        const value=typeof out==='string'?out.trim():typeof out?.text==='string'?out.text.trim():'';
        if(!value||value.length>(t?TRANSCRIPT_MAX:REPORT_MAX))throw Error('No usable text was returned. Your draft was preserved.');
        if(t){this.draft=[this.draft.trimEnd(),value].filter(Boolean).join('\n\n');f.text.value=this.draft;this.clip=null;}
        else{
          this.rewriteDone=true;
          if(out?.changed!==false&&value.replace(/\s+/g,' ')!==source.replace(/\s+/g,' ')){
            this.original=this.draft;f.original.textContent=this.original;
            f['original-box'].open=true;this.draft=value;f.text.value=value;
          }
        }
        if(job)this.options?.onJobResult?.();
        this.say(t&&this.draft.length>REPORT_MAX?'Shorten the text to fit the limit before sending.':!t&&this.original===null?'AI found no meaningful improvement. Your original text was kept.':'');
      }catch(e){if(this.pending===request){
        if(!t&&e?.code==='rewrite_used')this.rewriteDone=true;
        this.say(e?.message||'Could not finish. Your draft was preserved.');
      }}
      finally{clearTimeout(timer);clearTimeout(hint);clearTimeout(polling);if(this.pending===request){this.pending=null;this.job=null;this.working=null;this.refresh();if(t&&!this.clip)f.text.focus();else if(!t&&this.original!==null)this.focusComparison();}}
    }
    async send(){
      const o=this.options,f=this.fields, fn=o?.sendText;
      const data=f.text.value;
      if(!fn||this.imageChecking||this.sending||this.pending||this.capture||data.trim().length<8||data.length>REPORT_MAX)return;
      const request=new AbortController();this.pending=request;this.sending=true;this.refresh();this.say('Sending…');
      const timer=setTimeout(()=>request.abort(),30000);
      try{
        await fn(data,{signal:request.signal,attachment:this.imageFile||null});
        if(this.pending===request){this.dialog.close();this.reset();o.onSent?.('text');}
      }catch(e){if(this.pending===request)this.say(e?.name==='AbortError'?'Submission was not confirmed. Your feedback was preserved.':e?.message||'Could not send.');}
      finally{clearTimeout(timer);if(this.pending===request){this.pending=null;this.sending=false;this.refresh();}}
    }
  }
  customElements.define(name,ReportComposer);
})();


