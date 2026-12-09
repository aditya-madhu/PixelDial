
const el=id=>document.getElementById(id);
let library=JSON.parse(el('modelCatalog').textContent);
let file, x=.5, y=.5, sourceURL, outputURLs=[], busy=false, loaded=false;
let releaseTask=Promise.resolve();
let fullReady=false, draft=null, mixedURL=null, mixTask=null, mixTimer, mixVersion=0;
function resetBlend(){
 ++mixVersion;clearTimeout(mixTimer);
 if(draft){
  const key=draft;draft=null;
  releaseTask=Promise.all([releaseTask,mixTask]).then(()=>fetch('/blend/'+key,{method:'DELETE',headers:auth()})).catch(()=>{});
 }
 if(mixedURL){URL.revokeObjectURL(mixedURL);mixedURL=null}
}
function auth(){return {'X-PixelDial':document.querySelector('meta[name=local-token]').content}}
function clearResult(){
 el('modelPair').hidden=true;fullReady=false;resetBlend();el('poster').hidden=!loaded;el('save').hidden=true;el('zoom').disabled=true;
 el('stage').classList.remove('comparing');
 el('result').hidden=true;
 outputURLs.forEach(url=>URL.revokeObjectURL(url)); outputURLs=[];
}
function selectFile(f){
 if(busy)return;
 el('dimensions').textContent='';clearResult(); file=f; x=y=.5; loaded=false;
 el('preview').disabled=el('full').disabled=true;
 if(sourceURL)URL.revokeObjectURL(sourceURL);
 el('picker').hidden=true;el('poster').hidden=true;el('poster').removeAttribute('src');
 el('source').removeAttribute('src');el('compareModels').disabled=true;
 el('filename').textContent=f?f.name:'Source image';
 el('point').textContent='Choose or drop a photo to begin.';
 if(!f){el('status').textContent='Your result will appear here.';return}
 if(f.size>24*1024*1024){el('status').textContent='File exceeds 24 MiB.';return}
 el('filename').textContent=f.name;sourceURL=URL.createObjectURL(f);
 el('poster').src=el('source').src=sourceURL;el('poster').hidden=false;
 el('picker').hidden=false; el('status').textContent='Ready to process.';
 
}
el('source').onload=()=>{loaded=true;syncSettings();showSize();drawCrop();el('preview').disabled=el('full').disabled=false};
el('source').onerror=()=>{el('poster').hidden=true;if(!el('source').hasAttribute('src'))return;loaded=false;el('picker').hidden=true;el('status').textContent='Choose a readable JPG, PNG or WebP.'};
el('file').onchange=e=>selectFile(e.target.files[0]);
window.ondragover=e=>e.preventDefault();
window.ondrop=e=>{
 e.preventDefault();
 if(busy||!e.dataTransfer.files.length)return;
 const batchDrop=e.dataTransfer.files.length>1 ||
   (e.target instanceof Element && e.target.closest('.batch'));
 if(batchDrop){
  showTab(true);
  el('batchFiles').files=e.dataTransfer.files;
  updateBatchButtons();
  el('batchStatus').textContent=el('batchFiles').files.length+' selected for batch export.';
 }else{
  showTab(false);el('file').files=e.dataTransfer.files;
  selectFile(el('file').files[0]);
 }
};
const picker=el('picker');
let drag=null;
function limits(){
 const w=el('source').naturalWidth,h=el('source').naturalHeight;
 const cw=Math.min(192,w),ch=Math.min(192,h);
 const left=Math.max(0,Math.min(w-cw,Math.floor(x*w)-Math.floor(cw/2)));
 const top=Math.max(0,Math.min(h-ch,Math.floor(y*h)-Math.floor(ch/2)));
 return {w,h,cw,ch,left,top};
}
function drawCrop(){
 const {w,h,cw,ch,left,top}=limits();
 Object.assign(el('crop').style,{left:100*left/w+'%',top:100*top/h+'%',width:100*cw/w+'%',height:100*ch/h+'%'});
 el('point').textContent=cw+' × '+ch+' px at ('+left+', '+top+'). Drag or use arrow keys.';
}
function position(e){
 const r=picker.getBoundingClientRect();
 return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height];
}
function move(xp,yp){
 x=Math.max(0,Math.min(1,xp));y=Math.max(0,Math.min(1,yp));drawCrop();
}
picker.onpointerdown=e=>{
 if(!loaded||busy||e.button!==0)return;
 const [px,py]=position(e),{w,h,left,top,cw,ch}=limits();
 const inside=px*w>=left&&px*w<left+cw&&py*h>=top&&py*h<top+ch;
 drag=inside?[(left+cw/2)/w-px,(top+ch/2)/h-py]:[0,0];
 picker.focus();picker.setPointerCapture(e.pointerId);move(px+drag[0],py+drag[1]);
};
picker.onpointermove=e=>{if(drag&&!busy){const [px,py]=position(e);move(px+drag[0],py+drag[1])}};
picker.onlostpointercapture=()=>{drag=null};
picker.onkeydown=e=>{
 const steps={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
 if(!steps[e.key]||busy||!loaded)return;
 e.preventDefault();
 const {w,h,cw,ch,left,top}=limits(),[dx,dy]=steps[e.key];
 move((left+Math.floor(cw/2)+0.25+dx)/w,(top+Math.floor(ch/2)+0.25+dy)/h);
};
el('zoom').onclick=()=>{
 const actual=el('viewport').classList.toggle('actual');
 el('zoom').setAttribute('aria-pressed',String(actual));el('zoom').textContent=actual?'Fit to view':'View at 100%';
};
function setBusy(value){
 if(value)el('memoryNotice').textContent='';
 busy=value;el('modelActions').disabled=value;el('file').disabled=value;updateBatchButtons();el('controls').disabled=value;el('device').disabled=value;
 el('testPerformance').disabled=value||!el('mode').querySelector('[value="ai"]');
 el('testGpu').disabled=value||!el('mode').querySelector('[value="ai"]');
}
const gpuResults=new Map();
function gpuResultKey(model){return el('device').value+'/'+(el('lowMemory').checked?'low':'normal')+'/'+model}
function showGpuStatus(){
 el('gpuStatus').textContent=gpuResults.get(gpuResultKey(el('model').value))||
  (library.default?'Run the check for the selected model and device.':'Run Setup AI.cmd and refresh to enable AI.');
}
async function testModel(model,status){
 if(busy)return;
 setBusy(true);status.textContent='Testing model on the selected GPU…';
 try{
  await settleBlend();
  const selected=el('device').value;
  const response=await fetch('/benchmark?'+new URLSearchParams({gpu:selected,model,low_memory:el('lowMemory').checked?'1':'0'}),{method:'POST',headers:auth()});
  if(!response.ok)throw Error(await response.text());
  const info=await response.json();
  el('device').replaceChildren(new Option('Engine default',''));
  for(const [index,name] of Object.entries(info.devices))el('device').add(new Option(name+' (GPU '+index+')',index));
  el('device').value=selected;
  el('adapter').textContent=info.device;
  status.textContent='Passed · '+info.device+' · '+info.width+' × '+info.height+' px · '+info.seconds+' s';
 }catch(error){status.textContent=error.message}
 finally{
  gpuResults.set(gpuResultKey(model),status.textContent);
  showModelCards();showGpuStatus();setBusy(false);
 }
}
el('testGpu').onclick=()=>testModel(el('model').value,el('gpuStatus'));
el('device').onchange=()=>{el('adapter').textContent='Engine ready';clearResult();showGpuStatus();showModelCards()};
el('slider').oninput=e=>el('stage').style.setProperty('--split',e.target.value+'%');
async function render(mode, crop, format, input=file, batchId=null, key=null, model=el('model').value, strength=el('strength').value){
 await releaseTask;
 const params=new URLSearchParams({mode,format,scale:el('scale').value});
 if(el('sizeBy').value){params.set('axis',el('sizeBy').value);params.set('target',el('targetPx').value)}
 if(el('lowMemory').checked)params.set('low_memory','1');
 if(mode==='ai'){params.set('model',model);params.set('strength',strength)}
 if(key)params.set('draft',key);
 if(batchId||editorJob)params.set('batch',batchId||editorJob);
 if(mode==='ai'&&el('device').value)params.set('gpu',el('device').value);
 if(crop){params.set('x',x);params.set('y',y)}
 let response;
 while(true){
  if(batchId&&currentBatch?.stopped)throw Error('Cancelled.');
  response=await fetch('/process?'+params,{method:'POST',headers:auth(),body:input});
  if(!batchId||response.status!==409||response.headers.get('X-PixelDial-Busy')!=='1')break;
  await response.text();
  el('batchStatus').textContent='Waiting for the current export to finish…';
  await new Promise(resolve=>setTimeout(resolve,650));
 }
 if(batchId&&response.ok)el('batchStatus').textContent='Finishing '+input.name;
 if(!response.ok)throw Error(response.status===413?'File exceeds 24 MB.':await response.text());
 const retryTile=response.headers.get('X-PixelDial-Retry-Tile');
 if(retryTile)el('memoryNotice').textContent='GPU memory fallback used '+retryTile+' px tiles.';
 const url=URL.createObjectURL(await response.blob()); if(!batchId)outputURLs.push(url);return url;
}
async function settleBlend(){
 clearTimeout(mixTimer);
 if(draft&&el('save').hidden)await updateBlend();
 while(mixTask)await mixTask;
 await releaseTask;
}
async function getBlend(key,strength,fmt){
 const response=await fetch('/blend/'+key+'?'+new URLSearchParams({strength,format:fmt}),{method:'POST',headers:auth()});
 if(!response.ok)throw Error(await response.text());
 return URL.createObjectURL(await response.blob());
}
async function updateBlend(){
 if(mixTask||!draft)return;
 const key=draft,version=mixVersion,fmt=el('format').value,value=el('strength').value;
 mixTask=(async()=>{
  try{
   const url=await getBlend(key,value,fmt);
   if(key!==draft||version!==mixVersion){URL.revokeObjectURL(url);return}
   const old=mixedURL;mixedURL=url;el('after').src=url;
   el('save').href=url;el('save').hidden=false;
   if(old)URL.revokeObjectURL(old);
   el('blendTag').textContent='AI blend · '+value+'%';
  }catch(error){if(key===draft&&version===mixVersion)el('status').textContent=error.message}
 })();
 try{await mixTask}finally{
  mixTask=null;
  if(draft&&mixVersion!==version)updateBlend();
 }
}
el('strength').oninput=()=>{
 el('strengthValue').textContent=el('strength').value+'%';
 if(draft){mixVersion++;el('save').hidden=true;clearTimeout(mixTimer);mixTimer=setTimeout(updateBlend,100)}
};
let editorJob=null, stopRequested=false, timer=null;
async function beginJob(){
 stopRequested=false;
 el('cancelExport').hidden=false;el('cancelExport').disabled=false;
 editorJob=await control('open');
 if(stopRequested)await control('cancel',editorJob);
 const id=editorJob;
 async function poll(){
  try{
   const r=await fetch('/batch/progress?'+new URLSearchParams({id}),{method:'POST',headers:auth()});
   if(r.ok&&editorJob===id){
    const state=await r.json();if(editorJob!==id)return;
    if(!stopRequested)el('status').textContent=state.stage+(state.retry_tile?' · GPU memory retry at '+state.retry_tile+' px':'');
    if(state.total){el('progress').max=state.total;el('progress').value=state.done}
    else el('progress').removeAttribute('value');
   }
  }catch{}finally{if(editorJob===id)timer=setTimeout(poll,450)}
 }
 poll();
}
async function finishJob(){
 const id=editorJob;editorJob=null;clearTimeout(timer);el('cancelExport').hidden=true;
 el('progress').removeAttribute('value');
 if(id)try{await control('close',id)}catch{}
}
el('cancelExport').onclick=async()=>{
 stopRequested=true;el('cancelExport').disabled=true;el('status').textContent='Cancelling…';
 try{if(editorJob)await control('cancel',editorJob)}catch(e){el('status').textContent=e.message}
};
function originalReference(crop){
 const source=el('source');
 if(!crop)return source.src;
 const {cw,ch,left,top}=limits();
 const canvas=document.createElement('canvas');
 canvas.width=cw;canvas.height=ch;
 canvas.getContext('2d').drawImage(source,left,top,cw,ch,0,0,cw,ch);
 return canvas.toDataURL('image/png');
}
async function run(crop){
 if(!loaded||busy)return;
 setBusy(true);
 const mode=el('mode').value, fmt=el('format').value, start=performance.now();
 try{
  if(!crop&&fullReady){
   if(draft&&el('save').hidden)await settleBlend();
   if(!el('save').hidden){el('save').click();return}
  }
  if(mixTask)await mixTask;
  el('progress').hidden=false;clearResult();
  el('status').textContent=crop?'Processing selected detail…':'Processing full image…';
  await beginJob();
  const key=mode==='ai'?crypto.randomUUID().replaceAll('-',''):null;
  const url=await render(mode,crop,fmt,file,null,key);
  draft=key;el('after').src=url;await el('after').decode();
  let comparisonReady=false, comparisonError='';
  const ai=mode==='ai',before=el('before');
  try{
   if(ai){
    el('status').textContent='Preparing bicubic comparison…';
    const refURL=await getBlend(key,0,fmt);outputURLs.push(refURL);before.src=refURL;
   }else{
    before.src=originalReference(crop);
   }
   await before.decode();comparisonReady=true;
  }catch(err){comparisonError=' · Comparison unavailable: '+err.message}

  if(stopRequested)throw Error('Cancelled.');
  before.classList.toggle('original',!ai);
  before.style.backgroundColor=!ai&&fmt==='jpeg'?'white':'';
  before.alt=ai?'Bicubic reference':'Original pixels';
  el('stage').classList.toggle('comparing',comparisonReady);
  el('beforeTag').textContent=ai?'Bicubic':'Original';
  el('blendTag').textContent=ai?'AI blend · '+el('strength').value+'%':'Bicubic';
  el('comparison').hidden=el('before').hidden=!comparisonReady;
  el('save').href=url;el('save').download=file.name.replace(/\.[^.]*$/,'')+'-'+mode+(crop?'-detail':'-'+sizeSuffix())+'.'+fmt;
  el('status').textContent=(crop?'Detail preview':'Full image')+' · '+el('after').naturalWidth+' × '+el('after').naturalHeight+' · '+((performance.now()-start)/1000).toFixed(1)+' s'+comparisonError;
  el('result').hidden=false;el('poster').hidden=true;el('save').hidden=false;el('zoom').disabled=false;
  fullReady=!crop;if(fullReady)el('save').click();
 }catch(err){clearResult();el('status').textContent=err.message}
 finally{await finishJob();setBusy(false);el('progress').hidden=true}
}
function showSize(){
 const scale=Number(el('scale').value);
 const w=el('source').naturalWidth,h=el('source').naturalHeight;

 if(loaded&&el('sizeBy').value){
  const axis=el('sizeBy').value,target=Number(el('targetPx').value);
  const side=axis==='width'?w:axis==='height'?h:Math.max(w,h);
  el('dimensions').textContent=Number.isInteger(target)&&target>0&&target<=4*side?
   [w,h].map(v=>Math.max(1,Math.round(v*target/side))).join(' × ')+' px':'Enter a target from 1 to '+(4*side)+' px';
  return;
 }
 if(loaded)el('dimensions').textContent=(w*scale)+' × '+(h*scale)+' px'+(scale===4&&w*h>3000000?' · Choose 2× for full export.':'');
}
function settingsChanged(){
 clearResult();showSize();syncSettings();showGpuStatus();
 if(loaded)el('status').textContent='Settings updated. Preview a detail or export the image.';
}
function sizeSuffix(){return el('sizeBy').value?el('targetPx').value+'px-'+el('sizeBy').value:el('scale').value+'x'}
el('sizeBy').onchange=()=>{el('pixelTarget').hidden=!el('sizeBy').value;settingsChanged()};
el('targetPx').oninput=settingsChanged;
el('lowMemory').onchange=()=>{settingsChanged();showModelCards()};
el('model').onchange=el('scale').onchange=el('format').onchange=el('mode').onchange=settingsChanged;
el('qualityLink').onfocus=el('qualityLink').onpointerdown=()=>{el('qualityLink').href='/quality?'+new URLSearchParams({gpu:el('device').value})};
const batchUrls=[];
let currentBatch=null;
const failedJobs=new Set();
function updateBatchButtons(){
 for(const input of el('queue').querySelectorAll('input'))input.disabled=busy;
 el('retryBatch').disabled=busy;el('retryBatch').hidden=!failedJobs.size;
 el('batchFiles').disabled=busy;
 el('startBatch').disabled=busy||zipping||!el('batchFiles').files.length;
 el('clearBatch').disabled=busy||zipping;
}
el('batchFiles').onchange=updateBatchButtons;
async function control(action,id){
 const response=await fetch('/batch/'+action+'?'+new URLSearchParams({id:id||''}),{method:'POST',headers:{'X-PixelDial':document.querySelector('meta[name=local-token]').content}});
 if(!response.ok)throw Error(await response.text());
 return action==='open'?(await response.json()).id:null;
}
el('stopBatch').onclick=async()=>{
 const batch=currentBatch;if(!batch)return;
 batch.stopped=true;el('stopBatch').disabled=true;el('batchStatus').textContent='Cancelling batch…';
 try{if(batch.id)await control('cancel',batch.id)}
 catch(error){if(currentBatch===batch)el('batchStatus').textContent='Stopping queue. '+error.message}
};
function clearBatchResults(){
 failedJobs.clear();updateBatchButtons();
 batchUrls.forEach(url=>URL.revokeObjectURL(url));batchUrls.length=0;
 el('zipBatch').hidden=true;el('zipStatus').textContent='';el('queue').replaceChildren();el('clearBatch').hidden=true;el('batchStatus').textContent='';
};
el('clearBatch').onclick=clearBatchResults;
el('startBatch').onclick=()=>runBatch(false);
el('retryBatch').onclick=()=>runBatch(true);
async function runBatch(retry){
 if(busy||(!retry&&zipping))return;
 if(!retry)clearBatchResults();
 const batch={id:null,stopped:false}, mode=el('mode').value, fmt=el('format').value;
 currentBatch=batch;setBusy(true);el('stopBatch').hidden=false;el('stopBatch').disabled=false;
 const jobs=retry?Array.from(failedJobs):Array.from(el('batchFiles').files,input=>{
  const li=document.createElement('li'),state=document.createElement('span');
  li.append(input.name+' · ',state);state.textContent='Queued';el('queue').append(li);return {input,state,li};
 });
 for(const job of jobs)job.state.textContent='Queued';
 let polling;
 async function batchProgress(){
  try{
   const response=await fetch('/batch/progress?'+new URLSearchParams({id:batch.id}),{method:'POST',headers:auth()});
   if(response.ok){const state=await response.json();if(currentBatch===batch&&state.retry_tile&&!batch.stopped)el('batchStatus').textContent='GPU memory retry · '+state.retry_tile+' px tiles'}
  }catch{}finally{if(currentBatch===batch&&batch.id)polling=setTimeout(batchProgress,600)}
 }

 try{
  await settleBlend();
  batch.id=await control('open');
  batchProgress();
  for(const [i,job] of jobs.entries()){
   if(batch.stopped)break;
   job.state.textContent='Processing';el('batchStatus').textContent='Processing '+(i+1)+' of '+jobs.length;
   try{
    const url=await render(mode,false,fmt,job.input,batch.id);
    const link=document.createElement('a');link.href=url;batchUrls.push(url);
    link.download=job.input.name.replace(/\.[^.]*$/,'')+'-'+mode+'-'+sizeSuffix()+'.'+fmt;
    link.textContent='Download';job.li.append(link);el('zipBatch').hidden=false;job.state.textContent='Completed';failedJobs.delete(job);job.replacement?.remove();
   }catch(error){
    if(batch.stopped){job.state.textContent='Cancelled';break}
    job.state.textContent='Failed · '+error.message;failedJobs.add(job);
    if(!job.replacement){
     const label=document.createElement('label');label.textContent=' Replace file ';
     const pick=document.createElement('input');pick.type='file';pick.disabled=busy;pick.accept='image/png,image/jpeg,image/webp';
     pick.onchange=()=>{if(pick.files[0]){job.input=pick.files[0];job.li.firstChild.textContent=job.input.name+' · '}};
     label.append(pick);job.li.append(label);job.replacement=label;
    }
   }
  }
  el('batchStatus').textContent=(batch.stopped?'Batch cancelled':'Batch finished')+' · '+batchUrls.length+' completed · '+failedJobs.size+' failed';
 }catch(error){el('batchStatus').textContent=error.message}
 finally{
  for(const job of jobs)if(job.state.textContent==='Queued')job.state.textContent=batch.stopped?'Cancelled':'Skipped';
  try{if(batch.id)await control('close',batch.id)}
  catch(error){el('batchStatus').textContent+=' · Batch cleanup failed: '+error.message}
  finally{
   clearTimeout(polling);currentBatch=null;el('stopBatch').hidden=true;el('clearBatch').hidden=false;setBusy(false);
  }
 }
};
el('preview').onclick=()=>run(true);el('full').onclick=()=>run(false);

function showTab(batch){
 el('editor').hidden=batch;el('batchView').hidden=!batch;el('editorActions').hidden=batch;
 el('editorTab').toggleAttribute('aria-current',!batch);el('batchTab').toggleAttribute('aria-current',batch);
 const active=batch?el('batchTab'):el('editorTab');active.setAttribute('aria-current','page');
}
el('editorTab').onclick=()=>showTab(false);el('batchTab').onclick=()=>showTab(true);
const groups={};
for(const id of ['scale','format']){
 const select=el(id),group=document.createElement('div');group.className='segments';group.setAttribute('role','group');
 group.setAttribute('aria-label',id==='scale'?'Scale':'Format');select.before(group);select.tabIndex=-1;
 for(const option of select.options){
  const button=document.createElement('button');button.type='button';button.textContent=option.text;button.dataset.value=option.value;
  button.onclick=()=>{select.value=option.value;select.dispatchEvent(new Event('change'))};group.append(button);
 }
 groups[id]=group;
}
function syncSettings(){
 const ai=el('mode').value==='ai';
 el('lowMemory').disabled=!ai;
 groups.scale.hidden=Boolean(el('sizeBy').value);
 el('model').disabled=!ai;el('compareModels').disabled=!ai||!loaded||library.models.filter(m=>m.installed).length<2;el('strength').disabled=!ai;
 if(!ai){if(!el('strength').dataset.saved)el('strength').dataset.saved=el('strength').value;el('strength').value='0'}
 else if(el('strength').dataset.saved){el('strength').value=el('strength').dataset.saved;delete el('strength').dataset.saved}
 el('strengthValue').textContent=el('strength').value+'%';
 el('alphaNote').textContent=el('format').value==='png'?'PNG preserves transparency.':'JPEG uses a white background.';
 for(const [id,group] of Object.entries(groups))for(const b of group.children)b.setAttribute('aria-pressed',String(b.dataset.value===el(id).value));
}
syncSettings();
let zipping=false;
el('zipBatch').onclick=async()=>{
 if(zipping)return;
 const links=Array.from(el('queue').querySelectorAll('a[download]'),a=>({url:a.href,name:a.download}));
 if(!links.length)return;
 zipping=true;el('zipBatch').disabled=true;updateBatchButtons();
 try{
  const pieces=[],used=new Set();
  const archive=new fflate.Zip((err,chunk)=>{if(err)throw err;pieces.push(chunk)});
  let total=0;
  for(const [i,item] of links.entries()){
   el('zipStatus').textContent='Packing '+(i+1)+' of '+links.length+'…';
   const clean=item.name.replace(/[\\/:*?"<>|]/g,'_'),dot=clean.lastIndexOf('.');
   let name=clean,number=2;
   while(used.has(name.toLowerCase()))name=clean.slice(0,dot)+' ('+(number++)+')'+clean.slice(dot);
   used.add(name.toLowerCase());
   const blob=await (await fetch(item.url)).blob();total+=blob.size;
   if(total>2000000000||links.length>65534)throw Error('This ZIP exceeds the supported size. Use the individual downloads.');
   const entry=new fflate.ZipPassThrough(name);archive.add(entry);
   const reader=blob.stream().getReader();
   while(true){const {value,done}=await reader.read();if(done)break;entry.push(value,false)}
   entry.push(new Uint8Array(0),true);
  }
  archive.end();const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(pieces,{type:'application/zip'}));
  link.download='PixelDial-exports.zip';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000);
  el('zipStatus').textContent=links.length+' completed image'+(links.length===1?'':'s')+' packed.';
 }catch(error){el('zipStatus').textContent=error.message}
 finally{zipping=false;el('zipBatch').disabled=false;updateBatchButtons()}
};
// The bundled photo is a real, editable input, including on an offline first launch.
const launchName=document.querySelector('meta[name=launch-image]').content;
fetch(launchName?'/launch-image':'/static/mountain-cabin.jpg',{headers:launchName?auth():{}})
.then(response=>{
 if(!response.ok)throw Error();
 return response.blob();
}).then(blob=>{
 if(!file&&!busy)selectFile(new File([blob],launchName||'Mountain cabin.jpg',{type:launchName?'image/png':'image/jpeg'}));
}).catch(()=>{el('status').textContent=launchName?'Could not open the exported PNG. Use Open to select it again.':'Open a photo to start.'});

el('compareModels').onclick=async()=>{
 if(busy||!loaded)return;
 setBusy(true);el('progress').hidden=false;
 try{
  await settleBlend();clearResult();await beginJob();
  const left=el('leftModel').value,right=el('rightModel').value;
  if(!left||!right||left===right)throw Error('Choose two different installed models.');
  for(const [model,target,tag,use] of [[left,'before','beforeTag','useLeft'],[right,'after','blendTag','useRight']]){
   const start=performance.now();
   const name=library.models.find(m=>m.id===model).name;
   el('status').textContent='Comparing '+name+'…';
   el(target).src=await render('ai',true,'png',file,null,null,model,100);await el(target).decode();
   if(stopRequested)throw Error('Cancelled.');
   el(tag).textContent=name+' · '+((performance.now()-start)/1000).toFixed(2)+' s';
   el(use).textContent='Use '+name;el(use).onclick=()=>{el('model').value=model;settingsChanged()};
  }
  el('before').classList.remove('original');el('before').style.backgroundColor='';
  el('before').alt='Left model preview';el('stage').classList.add('comparing');
  el('before').hidden=el('comparison').hidden=el('result').hidden=false;el('poster').hidden=true;
  el('modelPair').hidden=false;el('zoom').disabled=false;el('status').textContent='Same crop · both models at 100% AI strength';
 }catch(error){el('status').textContent=error.message}
 finally{await finishJob();setBusy(false);el('progress').hidden=true}
};
async function loadHistory(){
 const response=await fetch('/performance/history',{headers:auth()});
 if(!response.ok)throw Error('Benchmark history unavailable.');
 const {runs}=await response.json();
 el('benchHistory').replaceChildren(...runs.map(run=>{
  const li=document.createElement('li'),model=library.models.find(m=>m.id===run.model);
  li.textContent=[model?.name||run.model,run.adapter+' (device '+run.requested_device+')',run.input.join(' × ')+' → '+run.scale+'×',run.seconds+' s',run.retry_tile?'fallback '+run.retry_tile+' px':(run.low_memory?'64 px tiles':'128 px tiles'),new Date(run.timestamp*1000).toLocaleString()].join(' · ');
  return li;
 }));
 if(!runs.length)el('benchHistory').textContent='No saved runs yet.';
}
loadHistory().catch(e=>el('benchHistory').textContent=e.message);
el('cancelBenchmark').onclick=()=>el('cancelExport').click();
let perfUrl=null;
el('testPerformance').onclick=async()=>{
 if(busy)return;
 setBusy(true);el('perfDownload').hidden=true;el('perfResult').textContent='Restoring, encoding and checking sample…';
 try{
  await settleBlend();
  const params=new URLSearchParams({model:el('model').value,gpu:el('device').value,scale:el('scale').value,size:el('perfSize').value});
  await beginJob();el('cancelBenchmark').hidden=false;params.set('batch',editorJob);if(el('lowMemory').checked)params.set('low_memory','1');
  const r=await fetch('/performance?'+params,{method:'POST',headers:auth()});if(!r.ok)throw Error(await r.text());
  const report=await r.json();
  el('perfResult').textContent=(report.completed?'Completed':'Failed')+' · '+report.adapter+' · '+report.input.join(' × ')+' → '+(report.output?.join(' × ')||'—')+' · '+report.seconds+' s'+(report.error?' · '+report.error:'');
  if(perfUrl)URL.revokeObjectURL(perfUrl);
  perfUrl=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
  el('perfDownload').href=perfUrl;el('perfDownload').hidden=false;await loadHistory();if(report.history_error)el('perfResult').textContent+=' · '+report.history_error;
 }catch(error){el('perfResult').textContent=error.message}finally{el('cancelBenchmark').hidden=true;await finishJob();setBusy(false)}
};
let presetMap={};
async function presets(method='GET',body=null,selected=''){
 const r=await fetch('/presets',{method,headers:{...auth(),'Content-Type':'application/json'},body:body?JSON.stringify(body):null});
 if(!r.ok)throw Error(await r.text());
 presetMap=(await r.json()).presets;el('preset').replaceChildren(new Option('Choose a preset',''));
 for(const name of Object.keys(presetMap).sort())el('preset').add(new Option(name,name));
 el('preset').value=selected;el('removePreset').disabled=!selected;
}
el('savePreset').onclick=async()=>{
 const name=el('presetName').value.trim();
 try{
  await presets('POST',{name,mode:el('mode').value,model:el('model').value,scale:el('scale').value,format:el('format').value,strength:Number(el('strength').value),axis:el('sizeBy').value,target:el('sizeBy').value?Number(el('targetPx').value):2560,low_memory:el('lowMemory').checked},name);
  el('presetNote').textContent='Saved '+name;
 }catch(e){el('presetNote').textContent=e.message}
};
el('preset').onchange=()=>{
 const name=el('preset').value;if(!name){el('removePreset').disabled=true;return}
 const value=presetMap[name];el('removePreset').disabled=false;el('presetName').value=name;
 if(!Array.from(el('mode').options).some(o=>o.value===value.mode)){el('presetNote').textContent='Install the AI engine to use this preset.';return}
 if(value.mode==='ai'&&!library.models.some(m=>m.id===value.model&&m.installed)){el('presetNote').textContent='Install this preset’s model in Manage models first.';return}
 for(const key of ['mode','scale','format','strength'])el(key).value=value[key];
 if(Array.from(el('model').options).some(option=>option.value===value.model))el('model').value=value.model;
 el('sizeBy').value=value.axis||'';el('pixelTarget').hidden=!value.axis;
 el('targetPx').value=value.target||2560;el('lowMemory').checked=Boolean(value.low_memory);
 delete el('strength').dataset.saved;settingsChanged();showModelCards();el('presetNote').textContent='Applied '+name;
};
el('removePreset').onclick=async()=>{
 try{await presets('DELETE',{name:el('preset').value});el('presetName').value='';el('presetNote').textContent='Preset removed.'}
 catch(e){el('presetNote').textContent=e.message}
};
presets().catch(e=>{el('presetNote').textContent=e.message});

function showModelCards(){
 const installed=library.models.filter(m=>m.installed);
 for(const [id,index] of [['leftModel',0],['rightModel',1]]){
  const select=el(id),previous=select.value;
  select.replaceChildren(...installed.map(m=>new Option(m.name,m.id)));
  select.value=installed.some(m=>m.id===previous)?previous:(installed[index]?.id||'');
 }
 const cards=el('modelCards');
 cards.replaceChildren();
 for(const m of library.models){
  const card=document.createElement('section');
  card.className='model-card';card.dataset.model=m.id;
  const title=document.createElement('strong'),details=document.createElement('small');
  title.textContent=m.name;
  const state=m.installed?(library.default===m.id?'Installed · Default':'Installed'):'Available';
  details.textContent=state+' · 4× native · '+(m.size/1e6).toFixed(2)+' MB';
  const description=document.createElement('p');description.textContent=m.description;
  card.append(title,details,description);
  const result=document.createElement('small');result.setAttribute('role','status');
  const addButton=(label,action)=>{
   const button=document.createElement('button');button.type='button';button.textContent=label;
   button.onclick=action;card.append(button);
  };
  if(m.installed){
   result.textContent=gpuResults.get(gpuResultKey(m.id))||'';
   addButton('Test on my GPU',()=>testModel(m.id,result));
   if(m.id!==library.default)addButton('Set as default',()=>changeModel(m,'default'));
  }else if(library.engine&&m.downloadable){
   addButton('Download model',()=>changeModel(m,'download'));
  }else{
   result.textContent='Run Setup AI.cmd and refresh.';
  }
  card.append(result);cards.append(card);
 }
}
async function changeModel(model,action){
 if(busy)return;
 setBusy(true);
 const note=el('modelNotice');
 note.textContent=action==='download'?'Downloading '+model.name+'…':'Saving default…';
 try{
  const response=await fetch('/models/'+model.id+'/'+action,{method:'POST',headers:auth()});
  if(!response.ok)throw Error(await response.text());
  library=await response.json();
  const select=el('model'),previous=select.value;
  select.replaceChildren(...library.models.filter(m=>m.installed).map(m=>new Option(m.name,m.id)));
  select.value=action==='default'?library.default:previous;
  if(!select.value)select.value=library.default;
  if(library.default&&!el('mode').querySelector('[value="ai"]')){
   el('mode').add(new Option('Real-ESRGAN · GPU','ai'),0);
   el('mode').value='ai';
  }
  if(previous!==select.value||action==='default')settingsChanged();else syncSettings();
  showModelCards();
  note.textContent=action==='download'?model.name+' installed.':model.name+' is your default model.';
 }catch(error){note.textContent=error.message}
 finally{setBusy(false)}
}
showModelCards();
