
const el=id=>document.getElementById(id);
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
function auth(){return {'X-DetailLab':document.querySelector('meta[name=local-token]').content}}
function clearResult(){
 fullReady=false;resetBlend();el('poster').hidden=!loaded;el('save').hidden=true;el('zoom').disabled=true;
 el('stage').classList.remove('comparing');
 el('result').hidden=true;
 outputURLs.forEach(url=>URL.revokeObjectURL(url)); outputURLs=[];
}
function selectFile(f){
 if(busy)return;
 el('dimensions').textContent='';clearResult(); file=f; x=y=.5; loaded=false;
 el('preview').disabled=el('full').disabled=true;
 if(sourceURL)URL.revokeObjectURL(sourceURL);
 el('picker').hidden=true;
 el('source').removeAttribute('src');
 el('point').textContent='Choose or drop a photo to begin.';
 if(!f){el('status').textContent='Your result will appear here.';return}
 if(f.size>24*1024*1024){el('status').textContent='File exceeds 24 MiB.';return}
 el('filename').textContent=f.name;sourceURL=URL.createObjectURL(f);
 el('poster').src=el('source').src=sourceURL;el('poster').hidden=false;
 el('picker').hidden=false; el('status').textContent='Ready to process.';
 
}
el('source').onload=()=>{loaded=true;showSize();drawCrop();el('preview').disabled=el('full').disabled=false};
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
 busy=value;el('file').disabled=value;updateBatchButtons();el('controls').disabled=value;el('device').disabled=value;
 el('testGpu').disabled=value||!el('mode').querySelector('[value="ai"]');
}
el('testGpu').onclick=async()=>{
 if(busy)return;
 setBusy(true);el('gpuStatus').textContent='Running Real-ESRGAN on the sample…';
 try{
  await settleBlend();
  const selected=el('device').value;
  const response=await fetch('/benchmark?'+new URLSearchParams({gpu:selected}),{method:'POST',headers:{'X-DetailLab':document.querySelector('meta[name=local-token]').content}});
  if(!response.ok)throw Error(await response.text());
  const info=await response.json();
  el('device').replaceChildren(new Option('Engine default',''));
  for(const [index,name] of Object.entries(info.devices))el('device').add(new Option(name+' (GPU '+index+')',index));
  el('device').value=selected;
  el('adapter').textContent=info.device;el('gpuStatus').textContent='Passed · '+info.device+' · '+info.width+' × '+info.height+' px · '+info.seconds+' s';
 }catch(error){el('gpuStatus').textContent=error.message}
 finally{setBusy(false)}
};
el('device').onchange=()=>{clearResult();el('gpuStatus').textContent='Run the check for the selected device.'};
el('slider').oninput=e=>el('stage').style.setProperty('--split',e.target.value+'%');
async function render(mode, crop, format, input=file, batchId=null, key=null){
 await releaseTask;
 const params=new URLSearchParams({mode,format,scale:el('scale').value});
 if(mode==='ai')params.set('strength',el('strength').value);
 if(key)params.set('draft',key);
 if(batchId)params.set('batch',batchId);
 if(mode==='ai'&&el('device').value)params.set('gpu',el('device').value);
 if(crop){params.set('x',x);params.set('y',y)}
 const response=await fetch('/process?'+params,{method:'POST',headers:{'X-DetailLab':document.querySelector('meta[name=local-token]').content},body:input});
 if(!response.ok)throw Error(response.status===413?'File exceeds 24 MB.':await response.text());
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
async function run(crop){
 if(!loaded||busy)return;
 if(!crop&&fullReady){
  if(draft&&el('save').hidden)await settleBlend();
  if(!el('save').hidden){el('save').click();return}
 }
 if(mixTask)await mixTask;
 setBusy(true);el('progress').hidden=false;clearResult();
 const mode=el('mode').value, fmt=el('format').value, start=performance.now();
 try{
  el('status').textContent=crop?'Processing selected detail…':'Processing full image…';
  const key=mode==='ai'?crypto.randomUUID().replaceAll('-',''):null;
  const url=await render(mode,crop,fmt,file,null,key);
  draft=key;el('after').src=url;await el('after').decode();
  let comparisonReady=false, comparisonError='';
  if(mode==='ai'){try{
   el('status').textContent='Preparing bicubic comparison…';
   const refURL=await getBlend(key,0,fmt);outputURLs.push(refURL);el('before').src=refURL;await el('before').decode();
   comparisonReady=true;
  }catch(err){comparisonError=' · Comparison unavailable: '+err.message}}

  el('stage').classList.toggle('comparing',comparisonReady);
  el('blendTag').textContent='AI blend · '+el('strength').value+'%';
  el('comparison').hidden=el('before').hidden=!comparisonReady;
  el('save').href=url;el('save').download=file.name.replace(/\.[^.]*$/,'')+'-'+mode+(crop?'-detail':'-'+el('scale').value+'x')+'.'+fmt;
  el('status').textContent=(crop?'Detail preview':'Full image')+' · '+el('after').naturalWidth+' × '+el('after').naturalHeight+' · '+((performance.now()-start)/1000).toFixed(1)+' s'+comparisonError;
  el('result').hidden=false;el('poster').hidden=true;el('save').hidden=false;el('zoom').disabled=false;
  fullReady=!crop;if(fullReady)el('save').click();
 }catch(err){clearResult();el('status').textContent=err.message}
 finally{setBusy(false);el('progress').hidden=true}
}
function showSize(){
 const scale=Number(el('scale').value);
 const w=el('source').naturalWidth,h=el('source').naturalHeight;

 if(loaded)el('dimensions').textContent=(w*scale)+' × '+(h*scale)+' px'+(scale===4&&w*h>3000000?' · Choose 2× for full export.':'');
}
function settingsChanged(){
 clearResult();showSize();syncSettings();
 if(loaded)el('status').textContent='Settings updated. Preview a detail or export the image.';
}
el('scale').onchange=el('format').onchange=el('mode').onchange=settingsChanged;
el('qualityLink').onfocus=el('qualityLink').onpointerdown=()=>{el('qualityLink').href='/quality?'+new URLSearchParams({gpu:el('device').value})};
const batchUrls=[];
let currentBatch=null;
function updateBatchButtons(){
 el('batchFiles').disabled=busy;
 el('startBatch').disabled=busy||!el('batchFiles').files.length;
 el('clearBatch').disabled=busy||zipping;
}
el('batchFiles').onchange=updateBatchButtons;
async function control(action,id){
 const response=await fetch('/batch/'+action+'?'+new URLSearchParams({id:id||''}),{method:'POST',headers:{'X-DetailLab':document.querySelector('meta[name=local-token]').content}});
 if(!response.ok)throw Error(await response.text());
 return action==='open'?(await response.json()).id:null;
}
el('stopBatch').onclick=async()=>{
 const batch=currentBatch;if(!batch)return;
 batch.stopped=true;el('stopBatch').disabled=true;el('batchStatus').textContent='Cancelling batch…';
 try{if(batch.id)await control('cancel',batch.id)}
 catch(error){if(currentBatch===batch)el('batchStatus').textContent='Stopping queue. '+error.message}
};
el('clearBatch').onclick=()=>{
 batchUrls.forEach(url=>URL.revokeObjectURL(url));batchUrls.length=0;
 el('zipBatch').hidden=true;el('zipStatus').textContent='';el('queue').replaceChildren();el('clearBatch').hidden=true;el('batchStatus').textContent='';
};
el('startBatch').onclick=async()=>{
 if(busy)return;
 const batch={id:null,stopped:false}, mode=el('mode').value, fmt=el('format').value, scale=el('scale').value;
 currentBatch=batch;setBusy(true);el('stopBatch').hidden=false;el('stopBatch').disabled=false;
 const jobs=Array.from(el('batchFiles').files,input=>{
  const li=document.createElement('li'),state=document.createElement('span');
  li.append(input.name+' · ',state);state.textContent='Queued';el('queue').append(li);return {input,state,li};
 });
 let completed=0,failed=0;
 try{
  await settleBlend();
  batch.id=await control('open');
  for(const [i,job] of jobs.entries()){
   if(batch.stopped)break;
   job.state.textContent='Processing';el('batchStatus').textContent='Processing '+(i+1)+' of '+jobs.length;
   try{
    const url=await render(mode,false,fmt,job.input,batch.id);
    const link=document.createElement('a');link.href=url;batchUrls.push(url);
    link.download=job.input.name.replace(/\.[^.]*$/,'')+'-'+mode+'-'+scale+'x.'+fmt;
    link.textContent='Download';job.li.append(link);el('zipBatch').hidden=false;job.state.textContent='Completed';completed++;
   }catch(error){
    if(batch.stopped){job.state.textContent='Cancelled';break}
    job.state.textContent='Failed · '+error.message;failed++;
   }
  }
  el('batchStatus').textContent=(batch.stopped?'Batch cancelled':'Batch finished')+' · '+completed+' completed · '+failed+' failed';
 }catch(error){el('batchStatus').textContent=error.message}
 finally{
  for(const job of jobs)if(job.state.textContent==='Queued')job.state.textContent=batch.stopped?'Cancelled':'Skipped';
  try{if(batch.id)await control('close',batch.id)}
  catch(error){el('batchStatus').textContent+=' · Batch cleanup failed: '+error.message}
  finally{
   currentBatch=null;el('stopBatch').hidden=true;el('clearBatch').hidden=false;setBusy(false);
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
 const ai=el('mode').value==='ai';el('strength').disabled=!ai;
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
  link.download='Detail-Lab-exports.zip';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000);
  el('zipStatus').textContent=links.length+' completed image'+(links.length===1?'':'s')+' packed.';
 }catch(error){el('zipStatus').textContent=error.message}
 finally{zipping=false;el('zipBatch').disabled=false;updateBatchButtons()}
};
// The bundled photo is a real, editable input, including on an offline first launch.
fetch('/static/mountain-cabin.jpg').then(r=>r.blob()).then(blob=>{
 if(!file&&!busy)selectFile(new File([blob],'Mountain cabin.jpg',{type:'image/jpeg'}));
}).catch(()=>{el('status').textContent='Open a photo to start.'});
