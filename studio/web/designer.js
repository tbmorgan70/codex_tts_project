'use strict';

// Design drafts live separately from the script and controls in Studio.
function designFailure(err){
  $('designError').hidden=false;
  $('designError').textContent=err.message;
  notify(err.message);
}
function designValues(){
  return {description:$('brief').value,text:$('auditionText').value,language:$('auditionLang').value};
}
function saveBrief(){
  if(state.engines.design&&state.engines.custom)$('designError').hidden=true;
  $('lineCount').textContent=$('auditionText').value.length+' / 240';
  try{localStorage.setItem('formant-designer',JSON.stringify(designValues()));}catch{}
}
function loadBrief(item){
  $('brief').value=item.description;
  $('auditionText').value=item.text;
  $('auditionLang').value=item.language;
  saveBrief();
}
function initializeDesigner(){
  const examples={
    'After hours':$('brief').value,
    'Club ID':'Male, late twenties, a rich baritone with crisp attacks and a little rasp. Punchy, syncopated delivery like a DJ introducing a headline act. Keep the words clear.',
    'Documentary':'Female, mature, with a light, airy voice and a gentle Irish accent. Unhurried storytelling, soft consonants, warm curiosity and a slight lift at the end of each phrase.'
  };
  for(const [name,description] of Object.entries(examples)){
    const suggestion=create('button','btn small',name);
    suggestion.title=description;
    suggestion.onclick=()=>{$('brief').value=description;saveBrief();$('brief').focus();};
    $('starters').append(suggestion);
  }
  addOptions('auditionLang',state.languages.qwen);
  $('auditionLang').value='English';
  try{
    const draft=JSON.parse(localStorage.getItem('formant-designer'));
    if(draft&&state.languages.qwen[draft.language])loadBrief(draft);
  }catch{}
  for(const id of ['brief','auditionText','auditionLang'])$(id).oninput=saveBrief;
  saveBrief();
  $('designButton').disabled=!state.engines.design;
  $('designButton').onclick=generateDesign;
  $('designHistory').onchange=()=>{audition.pause();showDesigner();};
  if(!state.engines.design||!state.engines.custom){
    $('designError').hidden=false;
    $('designError').textContent='Run download_designer.py in the Qwen environment to install '+(!state.engines.design?'VoiceDesign for auditions.':'Base for speaking with saved voices.');
  }
}
async function generateDesign(){
  if(job||starting||!state)return;
  const s=designValues();
  for(const [id,value,msg] of [['brief',s.description,'Describe the voice you want.'],['auditionText',s.text,'Enter a short line to audition.']]){
    if(value.trim().length<3){$(id).focus();return designFailure(Error(msg));}
  }
  starting=true;
  audition.pause();
  $('designError').hidden=true;
  $('designButton').disabled=true;
  saveBrief();
  try{
    const next=await api('designs',{...s,device});
    starting=false;
    await watch(next);
  }catch(err){designFailure(err);}
  finally{starting=false;$('designButton').disabled=false;counts();}
}
function useVoice(item){
  customId=item.id;
  switchMode('custom');
  location.hash='studio';
  notify(item.name+' selected in Studio');
}
function saveVoice(design,sample){
  audition.pause();
  const form=create('form','saveForm');
  const label=create('label','','Voice name');
  const name=create('input');
  Object.assign(name,{required:true,maxLength:48,placeholder:'e.g. Midnight FM',autocomplete:'off'});
  label.append(name);
  const submit=create('button','primary','Save voice');
  const error=create('div','error');
  error.setAttribute('role','alert');
  error.hidden=true;
  const review=create('div','row');
  const preview=button('Play sample '+sample.slot,'play',()=>hear('',preview,'designs/'+design.id+'/'+sample.slot),'round preview');
  review.append(preview,create('span','','Sample '+sample.slot+' · '+design.language+' · '+sample.seconds.toFixed(1)+' s'));
  form.append(label,create('p','','The sample and its script will be saved on this PC. Find it in Studio under Custom.'),error,submit);
  form.onsubmit=async e=>{
    e.preventDefault();
    if(!name.value.trim()){name.focus();return;}
    submit.disabled=true;
    try{
      const saved=await api('voices',{design:design.id,slot:sample.slot,name:name.value.trim()});
      state.favorites=[saved,...state.favorites.filter(v=>v.id!==saved.id)];
      closeModal();
      showDesigner(design.id);
      notify(saved.name+' saved to My voices');
    }catch(err){error.hidden=false;error.textContent=err.message;submit.disabled=false;}
  };
  modal('Save custom voice',review,form);
  name.focus();
}
function savedRow(item){
  const row=create('div','savedRow');
  const avatar=create('span','avatar');
  avatar.append(portrait(item.id));
  const info=identity(item.name,item.language+' · '+item.description);
  info.title=item.description;
  const play=button('Preview '+item.name,'play',()=>hear('',play,'voices/'+item.id),'round preview');
  const use=create('button','btn small','Use voice');
  use.onclick=()=>useVoice(item);
  const more=button('Voice details for '+item.name,'more',()=>{
    const remix=menuItem('Load description and script','reset',()=>{
      closeModal();loadBrief(item);$('brief').focus();
    });
    const download=create('a','btn','Download sample');
    download.href='/api/voices/'+item.id;
    download.download='Formant-'+item.name+'.wav';
    modal(item.name,create('p','fulltext',item.description),create('p','','“'+item.text+'”'),
      create('p','',item.language+' · Sample '+item.slot+' · Seed '+item.seed),remix,download);
  });
  row.append(avatar,info,play,use,more);
  return row;
}

async function sampleWave(canvas,path){
  try{
    const buffer=await (await fetch('/api/'+path)).arrayBuffer();
    audioContext??=new OfflineAudioContext(1,1,24000);
    const data=(await audioContext.decodeAudioData(buffer)).getChannelData(0);
    if(!canvas.isConnected)return;
    const bins=new Float32Array(122);
    for(let i=0;i<data.length;i++){
      const index=Math.floor(i*bins.length/data.length);
      bins[index]=Math.max(bins[index],Math.abs(data[i]));
    }
    const max=Math.max(.001,...bins);
    canvas.width=732;canvas.height=104;
    const ctx=canvas.getContext('2d');
    ctx.fillStyle=getComputedStyle(canvas).color;
    bins.forEach((v,i)=>{
      const half=Math.max(1.5,Math.pow(v/max,.7)*51);
      ctx.fillRect(i*6,52-half,4,2*half);
    });
  }catch{canvas.hidden=true;}
}
function candidateRow(design,sample){
  const row=create('div','candidate');
  const slot=sample.slot;
  const path='designs/'+design.id+'/'+slot;
  const play=button('Play sample '+slot,'play',()=>hear('',play,path),'round');
  const title=create('strong','',slot);
  title.title='Seed '+sample.seed;
  const wave=create('div','miniWave'),canvas=create('canvas');
  canvas.setAttribute('aria-hidden','true');
  wave.append(canvas);
  const duration=create('span','takeTime',sample.seconds.toFixed(1)+' s');
  const saved=state.favorites.find(v=>v.design===design.id&&v.slot===slot);
  const save=button(saved?'Use '+saved.name:'Save sample '+slot,saved?'check':'heart',
    ()=>saved?useVoice(saved):saveVoice(design,sample),'btn small');
  save.append(create('span','',saved?'Use voice':'Save voice'));
  if(saved)save.classList.add('kept');
  row.append(title,play,wave,duration,save);
  sampleWave(canvas,path);
  return row;
}
function showDesigner(active=$('designHistory').value){
  audition.pause();
  const design=state.designs.find(d=>d.id===active)||state.designs[0];
  const history=$('designHistory');
  history.hidden=!design;
  $('designDetails').hidden=!design;
  if(design){
    history.replaceChildren(...state.designs.map((d,i)=>{
      const date=new Date(d.date).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
      return new Option(i?'Set '+(state.designs.length-i)+' · '+date:'Latest · '+date,d.id);
    }));
    history.value=design.id;
    $('candidates').replaceChildren(...design.samples.map(s=>candidateRow(design,s)));
    $('designQuote').textContent='“'+design.text+'”';
    $('designQuote').title=design.description;
    $('reuse').onclick=()=>{loadBrief(design);$('brief').focus();};
  }else{
    $('candidates').replaceChildren(create('p','waiting','Generate three voices to hear the same line read by each one. Save as many as you like.'));
  }
  $('favorites').replaceChildren(...state.favorites.map(savedRow));
  $('voiceCount').textContent=state.favorites.length;
  if(!state.favorites.length)$('favorites').append(create('p','','Save a sample above to use it on new scripts in Studio.'));
}
