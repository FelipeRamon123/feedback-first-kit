// Optional local inference. All runtime and model files are served by the same origin.
import {pipeline,env} from './browser-asr/transformers.min.js';
env.allowRemoteModels=false;
env.allowLocalModels=true;
env.useBrowserCache=true;
env.localModelPath=new URL('./browser-asr/models/',self.location.href).href;
env.backends.onnx.wasm.wasmPaths=new URL('./browser-asr/',self.location.href).href;
env.backends.onnx.wasm.numThreads=self.crossOriginIsolated?Math.min(4,self.navigator.hardwareConcurrency||1):1;
let model;
self.onmessage=async ({data:{audio,id}})=>{
  try {
    self.postMessage({id,stage:'preparing'});
    model??=await pipeline('automatic-speech-recognition','Xenova/whisper-small',{
      device:'wasm',dtype:'q8'});
    self.postMessage({id,stage:'transcribing'});
    const result=await model(audio,{task:'transcribe',
      chunk_length_s:30,stride_length_s:5,return_timestamps:false});
    if(typeof result?.text!=='string'||!result.text.trim())throw Error('No speech');
    self.postMessage({id,stage:'success',text:result.text.trim()});
  }catch(error){console.error('Browser ASR failed:',String(error));self.postMessage({id,stage:'error'});}
};
