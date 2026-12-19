'use strict';
const $ = id => document.getElementById(id);
const audio = $('audio'), audition = $('audition');
const create = (tag, cls='', text='') => {
  const el=document.createElement(tag);
  el.className=cls;
  el.textContent=text;
  return el;
};
const cap = str => str.charAt(0).toUpperCase()+str.slice(1);
const displayVoice = str => str.replaceAll('_',' ');
const time = value => Math.floor(value/60)+':'+String(Math.floor(value%60)).padStart(2,'0');
const addOptions = (id, items) => $(id).replaceChildren(...Object.entries(items).map(([value,text])=>new Option(text,value)));
const choices = values => Object.fromEntries(values.map(v=>[v,cap(v)]));
const defaults = {emotion:'natural',tone:'Neutral',expression:50,pitch:0,speed:1,pause:200,
  direction:'',pace:'normal',gain:0,seed:42,preset:'natural'};
const faders = [
  ['speed','Speed',.7,1.3,.05,v=>v.toFixed(2)+'×','Change timing independently of pitch.'],
  ['pitch','Pitch',-6,6,.5,v=>(v>0?'+':'')+v+' st','Adjust pitch in semitones while preserving formants.'],
  ['expression','Expressiveness',0,100,25,v=>v+'%','Direct the model from restrained to dramatic. Results vary by voice.'],
  ['pause','Pause length',0,2000,50,v=>v+' ms','Silence between lines and automatically split sections.'],
  ['gain','Output gain',-12,6,.5,v=>(v>0?'+':'')+v+' dB','Peak protection limits loud outputs.']
];
let state, mode='qwen', voice='Ryan', reference='', device='auto', selected, job, toastTimer;
let playingButton, peaks, audioContext, uploadBusy=false, starting=false;
const lastLanguage={qwen:'English',xtts:'en',custom:'English'};
let customId='';
function notify(message){
  clearTimeout(toastTimer);
  $('toast').textContent=message;
  $('toast').hidden=false;
  toastTimer=setTimeout(()=>$('toast').hidden=true,3700);
}
function failure(error){
  $('error').textContent=error.message || String(error);
  $('error').hidden=false;
  notify($('error').textContent);
}
async function api(path, body, headers={}){
  const options=body===undefined?{}:{method:'POST',body:body instanceof File ? body:JSON.stringify(body),
    headers:{'X-Formant':'1','Content-Type':'application/json',...headers}};
  const response=await fetch('/api/'+path,options);
  const json=await response.json();
  if(!response.ok) throw Error(Array.isArray(json.detail)?json.detail[0].msg:json.detail||'Request failed.');
  return json;
}
function button(label,symbol,action,cls='icon'){
  const b=create('button',cls);
  b.title=label;
  b.setAttribute('aria-label',label);
  b.innerHTML=icon(symbol);
  b.onclick=action;
  return b;
}
function modal(title,...content){
  $('dialogTitle').textContent=title;
  $('dialogBody').replaceChildren(...content);
  if(!$('dialog').open) $('dialog').showModal();
  $('dialogBody').parentElement.scrollTop=0;
}
function closeModal(){ $('dialog').close(); }
$('close').onclick=closeModal;
$('dialog').onclick=e=>{
  const r=$('dialog').getBoundingClientRect();
  if(e.target===$('dialog') && (e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)) closeModal();
};
$('dialog').onclose=()=>audition.pause();
function menuItem(text,symbol,onClick){
  const b=button(text,symbol,onClick,'menu');
  b.append(create('span','',text));
  return b;
}
function fillRange(r){
  const progress=(Number(r.value)-Number(r.min))/(Number(r.max)-Number(r.min));
  r.style.setProperty('--pct',progress*100+'%');
}
for(const [id,label,min,max,step,format,hint] of faders){
  const container=create('label','fader'), row=create('span','row'), range=create('input'), output=create('output');
  container.title=hint+' Double-click to reset.';
  output.htmlFor=id;
  row.append(create('span','',label),output);
  Object.assign(range,{type:'range',id,min,max,step,value:defaults[id]});
  range.setAttribute('aria-label',label);
  range.oninput=()=>{
    fillRange(range);
    output.value=format(+range.value);
    range.setAttribute('aria-valuetext',output.value);
    if(id==='speed') counts();
  };
  range.ondblclick=()=>{range.value=defaults[id];range.oninput();saveDraft();};
  container.append(row,range);
  $(id==='gain'||id==='pause'?'moreFaders':'faders').append(container);
}
function performanceValues(values){
  for(const [key,def] of Object.entries(defaults)){
    $(key).value=values[key]??def;
    if($(key).type==='range') $(key).oninput();
  }
}
function current(){
  const values={engine:mode,reference,voice,custom_id:customId,text:$('text').value,language:$('language').value,device};
  for(const [key,def] of Object.entries(defaults)) values[key]=typeof def==='number'?Number($(key).value):$(key).value;
  return values;
}
function restore(s){
  voice=state.voices[s.voice]?s.voice:'Ryan';
  reference=state.references.some(r=>r.id===s.reference)?s.reference:'';
  customId=state.favorites.some(v=>v.id===s.custom_id)?s.custom_id:'';
  $('text').value=s.text||'';
  performanceValues(s);
  switchMode(s.engine,s.language);
}
function saveDraft(){
  if(!state)return;
  try{localStorage.setItem('formant-v1',JSON.stringify({...current(),take:selected?.id}));}catch{}
}
function counts(){
  const text=$('text').value.trim();
  const words=text.split(/\s+/).filter(Boolean).length;
  $('count').textContent=words+' word'+(words===1?'':'s');
  const estimate=Math.ceil(Math.max(words,text.replace(/[^\u3040-\u9fff\uac00-\ud7af]/g,'').length/2)*.39/(+$('speed').value||1));
  $('duration').textContent=estimate<60?'~'+estimate+' sec':'~'+time(estimate)+' min';
  const sample=!text&&mode==='xtts'&&$('language').value==='en';
  $('text').placeholder=sample?'Enter a script or leave blank to hear “'+state.demo+'” in English.':'Type, paste, or drop your script here…';
  if(sample){$('count').textContent='Sample line';$('duration').textContent='~2 sec';}
  $('generateLabel').textContent=sample?'Generate sample':'Generate speech';
  $('compare').disabled=$('generate').disabled=uploadBusy||starting||!state?.engines[mode]||(mode==='custom'&&!customId);
}
$('text').oninput=counts;
$('language').onchange=counts;
$('studio').addEventListener('input',saveDraft);
$('studio').addEventListener('change',saveDraft);
$('reset').onclick=()=>{ performanceValues(defaults);saveDraft();notify('Performance reset'); };

// Each voice has an abstract waveform medallion, drawn locally.
function portrait(key){
  const canvas=create('canvas');
  canvas.width=canvas.height=120;
  const i=state.voices[key]?Object.keys(state.voices).indexOf(key):parseInt(key.slice(0,4),16)%9;
  const hue=[225,176,310,16,263,194,145,353,280][i]||212;
  const ctx=canvas.getContext('2d');
  const g=ctx.createLinearGradient(0,0,106,116);
  g.addColorStop(0,'hsl('+(hue-22)+' 100% 83%)');
  g.addColorStop(.5,'hsl('+hue+' 95% 64%)');
  g.addColorStop(1,'hsl('+(hue+17)+' 85% 38%)');
  ctx.fillStyle=g;ctx.fillRect(0,0,120,120);
  ctx.translate(60,60);ctx.rotate(-.64+.12*i);
  for(let y=-110;y<110;y+=5){
    ctx.beginPath();
    for(let x=-100;x<=100;x++){
      const dy=18*Math.sin(x*.043+y*.031+i*.64)+8*Math.sin(x*.076-y*.024);
      ctx.lineTo(x,y+dy);
    }
    ctx.strokeStyle='hsla('+hue+',100%,97%,'+(.45+.27*Math.cos(y*.045))+')';
    ctx.lineWidth=2.2;ctx.stroke();
  }
  return canvas;
}
function identity(title,desc){
  const node=create('span','identity');
  node.append(create('strong','',title),create('small','',desc));
  return node;
}
function voiceInfo(id){
  if(mode==='custom'){
    const item=state.favorites.find(v=>v.id===id);
    return item?[item.name,item.language+' · '+item.description]:['Choose a custom voice','Open Voice Designer to save a favorite'];
  }
  if(mode==='xtts'){
    const item=state.references.find(r=>r.id===id);
    return item?[item.name,item.count+' reference clip'+(item.count>1?'s':'')]:['Saved references','Choose from your library'];
  }
  const [base,...desc]=state.voices[id].split(', ');
  return [displayVoice(id),base.split(' ').map(cap).join(' · ')+' · '+cap(desc.join(', '))];
}
function voiceId(){return mode==='qwen'?voice:mode==='custom'?customId:reference;}
function updateVoice(){
  const id=voiceId();
  [$('voiceName').textContent,$('description').textContent]=voiceInfo(id);
  $('voiceButton').title=$('description').textContent;
  if(mode!=='xtts'&&id) $('avatar').replaceChildren(portrait(id));
  else $('avatar').innerHTML=icon(mode==='custom'?'design':'audio');
  $('sample').disabled=mode==='qwen'?!state.previews.includes(id):!id;
}
function switchMode(next,language){
  audition.pause();
  if($('language').value)lastLanguage[mode]=$('language').value;
  mode=next;
  const preset=mode==='qwen';
  $('model').textContent=mode==='xtts'?'XTTS v2':'Qwen3-TTS';
  $('presetMode').setAttribute('aria-pressed',String(preset));
  $('referenceMode').setAttribute('aria-pressed',String(mode==='xtts'));
  $('customMode').setAttribute('aria-pressed',String(mode==='custom'));
  $('customNote').hidden=mode!=='custom';
  $('compare').hidden=mode==='custom';
  for(const el of [$('mood'),$('expression').parentElement,$('directions'),$('phrasing')]) el.hidden=!preset;
  for(const id of ['referenceArea','delivery','refNote']) $(id).hidden=mode!=='xtts';
  const prevLang=$('language').selectedOptions[0]?.text;
  addOptions('language',state.languages[mode]);
  const match=Object.entries(state.languages[mode]).find(([,v])=>v===prevLang);
  $('language').value=language||match?.[0]||lastLanguage[mode];
  updateVoice();counts();saveDraft();
  $('error').hidden=true;
  if(!state.engines[mode])failure('This model is missing. Check Settings.');
}
$('presetMode').onclick=()=>switchMode('qwen');
$('referenceMode').onclick=()=>switchMode('xtts');
$('customMode').onclick=()=>{
  if(!state.favorites.length){location.hash='designer';return;}
  if(!customId)customId=state.favorites[0].id;
  switchMode('custom');
  if(state.favorites.length>1)$('voiceButton').click();
};
function stopSample(){
  if(!audition.paused)return;
  if(playingButton){
    playingButton.innerHTML=icon('play');
    playingButton.classList.remove('audible');
    playingButton=null;
  }
}
audition.onpause=stopSample;
audition.onended=stopSample;
audition.ontimeupdate=()=>{
  const wave=playingButton?.parentElement.querySelector('.miniWave');
  if(wave&&audition.duration)wave.style.setProperty('--position',100*audition.currentTime/audition.duration+'%');
};
async function hear(id,btn,path){
  const alreadyPlaying=playingButton===btn&&!audition.paused;
  audition.pause();stopSample();audio.pause();
  if(alreadyPlaying) return;
  audition.src='/api/'+(path||({qwen:'preview/',xtts:'reference/',custom:'voices/'}[mode]+encodeURIComponent(id)));
  try{
    await audition.play();
    playingButton=btn;
    audition.ontimeupdate();
    btn.classList.add('audible');
    btn.innerHTML=icon('pause');
  }catch(err){ if(err.name!=='AbortError')notify('Could not play the sample.'); }
}
$('sample').onclick=()=>hear(voiceId(),$('sample'));
$('voiceButton').onclick=()=>{
  audition.pause();
  const preset=mode==='qwen';
  const custom=mode==='custom';
  const ids=preset?Object.keys(state.voices):(custom?state.favorites:state.references).map(r=>r.id);
  const rows=ids.map(id=>{
    const row=create('div','row'),pick=create('button','menu'),avatar=create('span','avatar');
    if(preset||custom) avatar.append(portrait(id)); else avatar.innerHTML=icon('audio');
    const [title,desc]=voiceInfo(id);
    pick.append(avatar,identity(title,desc));
    if(voiceId()===id){
      pick.classList.add('chosen');
      pick.insertAdjacentHTML('beforeend',icon('check'));
    }
    pick.onclick=()=>{
      if(preset) voice=id;else if(custom) customId=id;else reference=id;
      closeModal();updateVoice();counts();saveDraft();
    };
    const preview=button('Preview '+title,'play',()=>hear(id,preview),'round preview');
    preview.disabled=preset&&!state.previews.includes(id);
    row.append(pick,preview);
    return row;
  });
  if(custom){
    modal('My voices',...rows,menuItem('Open Voice Designer','design',()=>{closeModal();location.hash='designer';}));
  }else modal(preset?'Preset voices':'Saved references',...rows,create('p','',preset?'Auditions use the same short English script. Each preset can speak any supported language.':'Preview plays the first clip. All clips in the selected folder condition the voice.'));
};
function setScript(text){
  if(text.length>12000||!text.trim()||text.includes('\0'))throw Error('Choose a nonempty plain text script up to 12,000 characters.');
  $('text').value=text;
  counts();saveDraft();$('text').focus();$('error').hidden=true;
}
async function loadText(file){
  if(!/\.(txt|md)$/i.test(file.name)||file.size>100000) throw Error('Use a UTF-8 .txt or .md script.');
  setScript(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));
}
$('scriptMore').onclick=()=>modal('Script options',
  menuItem('Open a project script','folder',()=>{
    modal('Project scripts',...Object.entries(state.scripts).map(([key,name])=>menuItem(name,'file',async()=>{
      closeModal();
      try{setScript((await api('script/'+key)).text);}catch(e){failure(e);}
    })));
  }),
  menuItem('Copy script','copy',async()=>{
    closeModal();
    try{await navigator.clipboard.writeText($('text').value);notify('Copied to clipboard');}catch{ $('text').select(); }
  }),
  menuItem('Clear script','trash',()=>{
    closeModal();$('text').value='';counts();saveDraft();$('text').focus();
  }));
async function upload(file){
  if(uploadBusy)return;
  if(file.size>25*1024*1024)throw Error('Choose a reference up to 25 MB.');
  switchMode('xtts');
  uploadBusy=true;counts();$('uploadRef').disabled=true;
  try{
    const result=await api('upload',file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)});
    state.references=result.references;
    reference=result.selected;
    updateVoice();saveDraft();notify('Reference saved locally');
  }finally{uploadBusy=false;counts();$('uploadRef').disabled=false;}
}
for(const [id,fileId,fn] of [['import','textFile',loadText],['uploadRef','refFile',upload]]){
  $(id).onclick=()=>$(fileId).click();
  $(fileId).onchange=async()=>{
    const file=$(fileId).files[0];$(fileId).value='';
    if(file)try{await fn(file);}catch(e){failure(e);}
  };
}
function drag(active){
  for(const id of ['editor','source']) $(id).classList.toggle('dragging',active);
}
window.ondragover=e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();drag(true);}};
window.ondragleave=e=>{if(!e.relatedTarget)drag(false);};
window.ondrop=async e=>{
  if(!e.dataTransfer.files.length)return;
  e.preventDefault();drag(false);
  const files=[...e.dataTransfer.files];
  const text=files.filter(f=>/\.(txt|md)$/i.test(f.name)),samples=files.filter(f=>!text.includes(f));
  if(text.length>1||samples.length>1)return failure('Drop one script, one reference, or one of each.');
  try{
    if(text.length)await loadText(text[0]);
    if(samples.length)await upload(samples[0]);
  }catch(err){failure(err);}
};

// The waveform is computed from the selected recording, including the old CLI takes.
function draw(){
  const canvas=$('waveform'),w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h||!selected)return;
  const ratio=window.devicePixelRatio||1;
  canvas.width=w*ratio;canvas.height=h*ratio;
  const ctx=canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const mid=(h-20)/2;
  const step=[.25,.5,1,2,5,10,15,30,60,120,300,600,1800].find(s=>s*w/selected.seconds>56)||3600;
  ctx.font='11px "Cascadia Mono",monospace';
  for(let i=0;i*step<selected.seconds;i++){
    const x=Math.round(i*step*w/selected.seconds);
    ctx.fillStyle='#ffffff0f';ctx.fillRect(x,0,1,h-23);
    ctx.fillStyle='#8f9cb6';ctx.textAlign=i?'center':'left';
    if(x<w-16)ctx.fillText(step<1?(step*i).toFixed(2):time(step*i),x,h-2);
    for(let j=0;j<5;j++){
      ctx.fillStyle=j?'#ffffff25':'#ffffff60';
      ctx.fillRect(x+j*step*w/selected.seconds/5,h-22,1,j?3:5);
    }
  }
  ctx.fillStyle='#7997ec77';ctx.fillRect(0,mid,w,1);
  if(!peaks)return;
  const gradient=ctx.createLinearGradient(0,0,w,0);
  ['#8a8aff','#719aff','#5fbcff','#6c9bff','#9889ff'].forEach((c,i)=>gradient.addColorStop(i/4,c));
  ctx.fillStyle=gradient;
  const bars=Math.round(w/3.1);
  for(let i=0;i<bars;i++){
    const from=Math.floor(i*peaks.length/bars),to=Math.floor((i+1)*peaks.length/bars);
    let max=0;
    for(let j=from;j<to;j++)max=Math.max(max,peaks[j]);
    const size=Math.max(1.1,Math.pow(max,.66)*(mid-3));
    ctx.beginPath();ctx.roundRect(i*w/bars,mid-size,2.05,size*2,1);ctx.fill();
  }
}
new ResizeObserver(draw).observe($('timeline'));
async function waveform(take){
  peaks=null;draw();
  try{
    const buffer=await (await fetch('/api/audio/'+take.id)).arrayBuffer();
    audioContext??=new OfflineAudioContext(1,1,24000);
    const data=(await audioContext.decodeAudioData(buffer)).getChannelData(0);
    if(selected!==take)return;
    const bins=new Float32Array(4096);
    let peak=.001;
    for(let i=0;i<data.length;i++){
      const value=Math.abs(data[i]),idx=Math.floor(i*bins.length/data.length);
      bins[idx]=Math.max(bins[idx],value);peak=Math.max(peak,value);
    }
    peaks=bins.map(v=>v/peak);draw();
  }catch{notify('Waveform unavailable for this take.');}
}
function updateTime(){
  const t=audio.currentTime||0;
  $('position').textContent=time(t);
  $('seek').value=t/(audio.duration||selected?.seconds||1);
  $('seek').setAttribute('aria-valuetext',time(t));
  $('playhead').style.left=Number($('seek').value)*100+'%';
}
function setTake(take,play=false){
  audio.pause();
  selected=take;
  $('empty').hidden=!!take;
  for(const id of ['play','seek','restart','loop','sync']) $(id).disabled=!take;
  $('punch').disabled=!take?.settings;
  $('punch').title=take?.settings?'Replace a line in this take':'Choose a take with a saved script and voice.';
  $('download').hidden=!take;
  $('playhead').hidden=!take;
  if(!take)return;
  audio.src='/api/audio/'+take.id;
  $('download').href=audio.src;
  $('download').download=take.filename;
  $('now').textContent=[displayVoice(take.voice),take.style].filter(Boolean).join('  ·  ');
  $('now').title=take.filename;
  $('total').textContent=time(Math.round(take.seconds));
  updateTime();waveform(take);playState();saveDraft();
  if(play)togglePlay();
}
function togglePlay(){
  if(!selected)return;
  audition.pause();
  if(audio.paused)audio.play().catch(e=>{if(e.name!=='AbortError')notify('Could not play recording.');});
  else audio.pause();
}
function playState(){
  const active=!audio.paused;
  $('play').innerHTML=icon(active?'pause':'play');
  $('play').setAttribute('aria-label',active?'Pause':'Play');
  document.querySelectorAll('[data-take]').forEach(b=>{
    const playing=active&&b.dataset.take===selected?.id;
    b.innerHTML=icon(playing?'pause':'play');
    b.classList.toggle('audible',playing);
  });
}
audio.onplay=playState;audio.onpause=playState;audio.ontimeupdate=updateTime;
$('play').onclick=togglePlay;
$('seek').oninput=()=>{audio.currentTime=+$('seek').value*(audio.duration||selected.seconds);updateTime();};
$('restart').onclick=()=>{audio.currentTime=0;updateTime();};
$('loop').onclick=()=>{$('loop').setAttribute('aria-pressed',String(audio.loop=!audio.loop));};
function volume(){
  audio.volume=audition.volume=Number($('volume').value);
  $('mute').innerHTML=icon(audio.muted||!audio.volume?'mute':'volume');
  fillRange($('volume'));
}
$('mute').onclick=()=>{audio.muted=audition.muted=!audio.muted;volume();};
$('volume').oninput=()=>{audio.muted=audition.muted=false;volume();};
volume();

function details(take){
  const when=new Date(take.date).toLocaleString();
  const meta=create('p','',[take.engine,take.rate/1000+' kHz',take.seconds.toFixed(2)+' sec',when].join(' · '));
  const content=[meta,create('p','fulltext',take.settings?.text||take.filename)];
  if(take.settings){
    const s=take.settings;
    content.push(create('p','',[state.languages[s.engine][s.language], s.engine==='qwen'?s.tone:null, (s.speed??1)+'×', (s.pitch??0)+' st','Seed '+s.seed,s.engine==='qwen'?s.direction:null].filter(Boolean).join(' · ')));
    const use=create('button','primary','Load script and settings');
    use.onclick=()=>{
      closeModal();
      const keepDevice=device;
      restore(s);device=keepDevice;setTake(take);recent();
      location.hash='studio';window.scrollTo({top:0});
      notify('Take loaded in the studio');
    };
    const edit=menuItem('Punch In','punch',()=>{closeModal();punchUI.open(take);});
    content.push(use,edit);
  }else content.push(create('p','','This recording has no saved script or voice settings for Punch In.'));
  const open=create('button','btn','Open in player');
  open.onclick=()=>{closeModal();setTake(take);location.hash='studio';setTimeout(()=>$('player').scrollIntoView({block:'center'}),40);};
  modal([displayVoice(take.voice),take.style].filter(Boolean).join(' · '),...content,open);
}
function takeRow(take,recent){
  const row=create('div','take');
  const play=button('Play '+take.filename,'play',()=>selected?.id===take.id?togglePlay():setTake(take,true),'round');
  play.dataset.take=take.id;
  const title=create('button','takeName',recent?[displayVoice(take.voice),take.style].filter(Boolean).join(' · '):take.title);
  title.title='Open take details';
  const when=new Date(take.date).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});
  const sub=recent?take.title:[displayVoice(take.voice),take.style,take.engine,when].filter(Boolean).join(' · ');
  title.append(create('small','',sub));
  title.onclick=()=>details(take);
  const download=create('a','icon');
  download.href='/api/audio/'+take.id;
  download.download=take.filename;
  download.innerHTML=icon('download');
  download.title='Download WAV';
  download.setAttribute('aria-label','Download '+take.filename);
  row.append(play,title,create('span','takeTime',time(Math.round(take.seconds))),download,button('Take details','more',()=>details(take)));
  return row;
}
function listTakes(){
  const term=$('search').value.trim().toLowerCase();
  const filtered=state.takes.filter(t=>(!$('filter').value||t.engine===$('filter').value)&&
     [t.settings?.text,t.voice,t.style,t.engine,t.filename].join(' ').toLowerCase().includes(term));
  $('libraryCount').textContent=filtered.length;
  $('list').replaceChildren(...filtered.map(t=>takeRow(t,false)));
  if(!filtered.length)$('list').append(create('p','','No matching takes.'));
  playState();
}
function recent(){
  const latest=state.takes.slice(0,3);
  $('recent').replaceChildren(...latest.map(t=>takeRow(t,true)));
  if(!latest.length)$('recent').append(create('p','','Your next take will appear here.'));
  listTakes();
}
$('search').oninput=listTakes;$('filter').onchange=listTakes;
$('refresh').onclick=async()=>{
  try{state.takes=await api('takes');recent();notify('Library refreshed');}catch(err){failure(err);}
};
function navigate(){
  const library=location.hash==='#library';
  const designing=location.hash==='#designer';
  audition.pause();
  if(designing)audio.pause();
  $('studio').hidden=library||designing;
  $('library').hidden=!library;
  $('designer').hidden=!designing;
  $('homeNav').classList.toggle('selected',!library&&!designing);
  $('libNav').classList.toggle('selected',library);
  $('designNav').classList.toggle('selected',designing);
  (designing?$('designProgress'):$('editor')).insertBefore($('progress'),designing?null:$('error'));
  if(designing&&state)showDesigner();
  window.scrollTo({top:0});
  if(state)listTakes();
  if(state&&location.hash==='#punch'){
    history.replaceState(null,'','#studio');
    const source=selected?.settings?selected:state.takes.find(t=>t.settings);
    if(source)punchUI.open(source);
    else notify('Generate a take first to use Punch In.');
  }
}
window.onhashchange=navigate;
$('preferences').onclick=async()=>{
  const select=create('select');
  for(const [key,label] of Object.entries({'auto':'Automatic','cuda:0':'NVIDIA GPU','cpu':'CPU'}))select.add(new Option(label,key));
  select.value=device;
  select.onchange=()=>{device=select.value;saveDraft();};
  const label=create('label','','Render device');
  label.append(select);
  const gpu=create('p','','Checking graphics memory…');
  modal('Studio settings',label,gpu,
    create('p','','Automatic uses the GPU when enough memory is free. Each render releases the model on completion.'),
    create('p','',Object.entries({qwen:'Qwen3-TTS 1.7B CustomVoice',design:'Qwen3-TTS 1.7B VoiceDesign',custom:'Qwen3-TTS 1.7B Base',xtts:'XTTS v2'}).map(([id,name])=>name+' · '+(state.engines[id]?'Installed':'Missing')).join('\n')),
    create('p','','The last script and controls are saved in this browser. Takes and uploaded reference audio stay in output/formant on this PC. WAV export is 24 kHz, 16-bit mono.'),
    create('p','','Ctrl + Enter generates speech. Space plays or pauses outside the editor. Double-click a slider to reset it.'));
  $('dialogBody').children[3].style.whiteSpace='pre-line';
  try{
    const hw=await api('gpu');
    gpu.textContent=hw.name==='CPU'?'No NVIDIA GPU detected.':hw.name+' · '+(hw.free/1024).toFixed(1)+' GB free · '+(hw.free>=(mode==='xtts'&&$('designer').hidden?2400:4800)?'GPU':'CPU')+' in automatic mode';
  }catch{gpu.textContent='Graphics memory unavailable.';}
};
async function watch(initial){
  const start=Date.now();
  job=initial;
  punchUI.progress(job);
  $('designButton').hidden=true;
  $('progress').hidden=false;$('actions').hidden=true;
  $('cancel').disabled=false;
  try{
    while(job.state==='running'||job.state==='stopping'){
      $('stage').textContent=job.stage;
      punchUI.progress(job);
      $('elapsed').textContent=time((Date.now()-start)/1000);
      await new Promise(res=>setTimeout(res,800));
      job=await api('jobs/'+job.id);
    }
    if(job.state==='done'){
      if(job.engine==='punch'){
        punchUI.ready(job);
        return;
      }
      if(job.engine==='design'){
        Object.assign(state,await api('designer'));
        showDesigner(job.design);
        notify('Three samples ready in Voice Designer');
        if(!$('designer').hidden&&!visible($('candidates')))$('candidates').scrollIntoView({behavior:'smooth',block:'center'});
        return;
      }
      state.takes=await api('takes');
      const take=state.takes.find(t=>t.id===job.take);
      if(!take)throw Error('Could not find the new take. Refresh the library.');
      setTake(take);recent();
      if(job.takes?.length>1){
        notify('Three performances saved to Library');
        if(!$('studio').hidden)$('recent').scrollIntoView({behavior:'smooth',block:'nearest'});
      }else{
        notify('Take saved to Library');
        if(!visible($('player'))&&!$('studio').hidden)$('player').scrollIntoView({behavior:'smooth',block:'center'});
      }
    }else if(job.state==='failed')throw Error(job.stage);
    else notify('Render cancelled');
  }catch(err){
    if(initial.engine==='punch')punchUI.failure(err);
    else if(initial.engine==='design')designFailure(err);
    else failure(err);
  }
  finally{
    job=null;$('progress').hidden=true;$('actions').hidden=false;$('designButton').hidden=false;counts();
    punchUI.progress(null);
  }
}
function visible(el){const r=el.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight;}
async function generate(compare=false){
  if(job||!state||starting||$('generate').disabled)return;
  $('error').hidden=true;
  const s=current();
  if(mode==='xtts'&&!reference){failure('Upload a sample or choose a saved reference.');$('voiceButton').focus();return;}
  if(!s.text.trim()&&(mode==='qwen'||s.language!=='en')){failure('Enter a script for this voice and language.');$('text').focus();return;}
  if(!$('seed').value||!$('seed').checkValidity()){failure('Enter a whole seed between 0 and 4294967295.');return;}
  audition.pause();
  starting=true;counts();saveDraft();
  try{
    const next=await api('jobs',{...s,compare});
    starting=false;
    await watch(next);
  }catch(err){failure(err);}
  finally{starting=false;counts();}
}
$('generate').onclick=()=>generate();
$('compare').onclick=()=>{
  const start=create('button','primary','Generate three takes');
  start.onclick=()=>{closeModal();generate(true);};
  const choices=state.comparisons[mode].map(cap);
  modal('Compare performances',
    create('p','fulltext',choices.join('  ·  ')),
    create('p','','Render the same script three times with the same voice and seed. Only the '+(mode==='qwen'?'emotion':'delivery preset')+' changes. Listen to the results in Recent takes.'),
    start);
};
$('cancel').onclick=async()=>{
  if(!job)return;
  $('cancel').disabled=true;
  try{await api('jobs/'+job.id+'/cancel',{});}catch(err){failure(err);$('cancel').disabled=false;}
};
window.onkeydown=e=>{
  if($('dialog').open||$('beats').open||$('punchPanel').open)return;
  if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!$('studio').hidden){e.preventDefault();generate();}
  if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!$('designer').hidden){e.preventDefault();$('designButton').click();}
  if(e.code==='Space'&&e.target===document.body&&$('designer').hidden){e.preventDefault();togglePlay();}
};
async function boot(){
  $('generate').disabled=true;
  state=await api('studio');
  addOptions('emotion',choices(state.emotions));
  addOptions('tone',choices(state.tones));
  let draft;
  try{draft=JSON.parse(localStorage.getItem('formant-v1'));}catch{}
  const demo=state.takes.find(t=>t.filename==='ryan_demo_natural_seed42.wav');
  const take=state.takes.find(t=>t.id===draft?.take)||demo||state.takes[0];
  device=draft?.device||'auto';
  restore(draft||demo?.settings||{engine:'qwen',text:state.demo});
  setTake(take);
  initializeDesigner();
  recent();navigate();
  if(state.job)watch(state.job);
}
window.addEventListener('DOMContentLoaded',()=>boot().catch(err=>{
  $('connection').textContent='Disconnected';
  $('connection').parentElement.classList.add('off');
  failure(err);
}));
