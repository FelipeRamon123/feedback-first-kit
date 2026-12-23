// Lazy-loaded only when the developer selects browser mode. Abort terminates the worker.
let worker=null, busy=false, serial=0;
function release(){worker?.terminate();worker=null;}
const aborted=signal=>signal?.reason||new DOMException('Aborted','AbortError');
export async function transcribeBrowser(blob,{signal,onStatus}={}){
  if(!globalThis.isSecureContext||typeof Worker!=='function'||typeof WebAssembly!=='object')
    throw Error('This browser does not support local transcription. You can still type your feedback.');
  if(busy)throw Error('Local transcription is already running.');
  if(signal?.aborted)throw aborted(signal);
  busy=true;
  try{
    const Ctx=window.AudioContext||window.webkitAudioContext;
    if(!Ctx)throw Error('The browser could not open the audio.');
    const context=new Ctx();
    let decoded;
    try{decoded=await context.decodeAudioData(await blob.arrayBuffer());}
    finally{await context.close();}
    if(signal?.aborted)throw aborted(signal);
    if(decoded.duration>121||decoded.duration<=0)throw Error('The recording must be no longer than two minutes.');
    const out=new OfflineAudioContext(1,Math.ceil(decoded.duration*16000),16000);
    const source=out.createBufferSource();source.buffer=decoded;
    source.connect(out.destination);source.start(0);
    const pcm=new Float32Array((await out.startRendering()).getChannelData(0));
    if(signal?.aborted)throw aborted(signal);
    const id=++serial;
    return await new Promise((resolve,reject)=>{
      let finished=false;
      const finish=(error,text)=>{
        if(finished)return;
        finished=true;clearTimeout(timeout);signal?.removeEventListener('abort',abort);
        if(worker){worker.onmessage=null;worker.onerror=null;worker.onmessageerror=null;}
        if(error){release();reject(error);}else resolve(text);
      };
      const abort=()=>finish(aborted(signal));
      const timeout=setTimeout(()=>finish(Error('Local transcription took too long. Retry or use the server if available.')),150000);
      signal?.addEventListener('abort',abort,{once:true});
      if(signal?.aborted){abort();return;}
      try{
        worker??=new Worker(new URL('./browser-asr-worker.mjs',import.meta.url),{type:'module'});
        worker.onerror=worker.onmessageerror=()=>finish(Error('Could not load browser transcription. Your audio was kept.'));
        worker.onmessage=({data})=>{
          if(data.id!==id)return;
          if(data.stage==='preparing')onStatus?.('Preparing local model… The first use may download about 260 MiB.');
          else if(data.stage==='transcribing')onStatus?.('Transcribing on your device…');
          else if(data.stage==='success')finish(null,data.text);
          else if(data.stage==='error')finish(Error('Could not transcribe on this device. Your audio was kept.'));
        };
        worker.postMessage({id,audio:pcm},[pcm.buffer]);
      }catch{finish(Error('Could not start local transcription. Your audio was kept.'));}
    });
  }finally{busy=false;}
}
