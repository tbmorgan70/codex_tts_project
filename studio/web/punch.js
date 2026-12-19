'use strict';

const punchUI=(()=>{
  const panel=$('punchPanel'), graph=$('cutGraph'), area=$('cutArea');
  const start=$('cutStart'), end=$('cutEnd'), editor=$('cutText');
  let take,sheet,index=0,source,ctx,playing,frame,active,chosen,working=false,saving=false;
  let version=0,previewId=0,clips=new Map();
  const range=()=>[+start.value,+end.value];
  const seconds=n=>(n/sheet.rate).toFixed(3)+' s';
  const line=()=>sheet.lines[index];
  const path=(draft,slot)=>'punch/'+draft.take+'/'+draft.batch+'/'+slot;
  function failure(err){
    if(!panel.open)return notify(err.message);
    $('cutError').textContent=err.message;
    $('cutError').hidden=false;
  }
  function stop(){
    previewId++;
    const restoreWave=$('original').classList.contains('listening');
    cancelAnimationFrame(frame);
    if(playing){playing.onended=null;playing.stop();playing=null;}
    $('cutHead').hidden=true;
    for(const b of panel.querySelectorAll('.listening')){
      b.classList.remove('listening');
      b.querySelector('svg').outerHTML=icon('play');
    }
    if(restoreWave)draw();
  }
  async function decode(endpoint){
    const res=await fetch('/api/'+endpoint);
    if(!res.ok)throw Error('Audio unavailable. Reopen Punch In.');
    audioContext??=new OfflineAudioContext(1,1,24000);
    return (await audioContext.decodeAudioData(await res.arrayBuffer())).getChannelData(0);
  }
  function draw(){
    if(!panel.open||!source||!graph.clientWidth)return;
    const canvas=$('cutWave'),w=graph.clientWidth,h=graph.clientHeight,ratio=window.devicePixelRatio||1;
    canvas.width=w*ratio;canvas.height=h*ratio;
    const g=canvas.getContext('2d');
    g.scale(ratio,ratio);
    const [a,b]=range(),replacement=!$('original').classList.contains('listening')&&clips.get(chosen);
    const mid=(h-18)/2;
    area.style.left=100*a/source.length+'%';
    area.style.width=100*(b-a)/source.length+'%';
    g.font='11px Consolas, monospace';g.textAlign='left';
    const step=[.25,.5,1,2,5,10,20,30,60,120,300,600].find(s=>s*w*sheet.rate/source.length>55)||1200;
    for(let s=0;s*sheet.rate<source.length;s+=step){
      const x=Math.round(w*s*sheet.rate/source.length);
      g.fillStyle='#ffffff1d';g.fillRect(x,0,1,h-17);
      g.fillStyle='#abb9d8';
      if(x<w-24)g.fillText(s%1?s+'s':time(s),x,h-2);
    }
    const count=Math.floor(w/2.8);
    for(let k=0;k<count;k++){
      const from=Math.floor(k*source.length/count),to=Math.floor((k+1)*source.length/count);
      let peak=0;
      for(let j=from;j<to;j++){
        const v=replacement&&j>=a&&j<b?replacement[j-a]:source[j];
        peak=Math.max(peak,Math.abs(v));
      }
      const size=Math.max(1,peak**.58*(mid-2));
      g.fillStyle=from>=a&&from<b?(replacement?'#6ce1ce':'#8ab6ff'):'#7384a9';
      g.fillRect(k*w/count,mid-size,1.8,2*size);
    }
  }
  new ResizeObserver(draw).observe(graph);
  function fits(draft){
    return draft&&draft.take===take.id&&draft.revision===sheet.revision&&draft.index===index&&
      draft.start===+start.value&&draft.end===+end.value&&draft.text===editor.value.trim();
  }
  function controls(){
    const locked=working||saving;
    for(const el of [start,end,editor,$('resetCut'),...$('cutLines').children])el.disabled=locked;
    $('readings').hidden=working;
    $('readings').disabled=locked||Boolean(job)||!editor.value.trim();
    $('cutOptions').hidden=working;
    $('commitCut').disabled=locked||!chosen||!fits(active)||!clips.has(chosen);
    $('punchClose').disabled=saving;
    $('cutProgress').hidden=!working;
    $('cutSummary').textContent=chosen?'Reading '+chosen+' selected · Original kept in Library':'Your original take stays in Library.';
  }
  function buttons(){
    const options=$('cutOptions');
    options.replaceChildren();
    if(!fits(active)){
      $('cutHint').textContent=line().estimated?'Estimated timing. Play Original and adjust the boundaries before generating.':'Each reading uses the original voice and fits the selected time.';
      $('readings').lastChild.textContent='Generate 3 readings';
      return;
    }
    $('readings').lastChild.textContent='Generate 3 more';
    for(const opt of active.options){
      const btn=button('Play and select reading '+opt.slot,'play',()=>play(btn,opt.slot),'cutOption');
      const name=create('span','','Reading '+opt.slot);
      const speed=opt.error?(opt.error.startsWith('Too long')?'Too long':'Unavailable'):opt.speed.toFixed(2)+'×';
      name.append(create('small','',speed));
      btn.append(name);
      btn.title=opt.error||('Original length '+opt.seconds.toFixed(2)+' s · Seed '+opt.seed);
      btn.disabled=Boolean(opt.error);
      btn.dataset.slot=opt.slot;
      btn.setAttribute('aria-pressed',String(chosen===opt.slot));
      options.append(btn);
    }
    const errors=active.options.find(o=>o.error);
    $('cutHint').textContent=errors?errors.slot+' · '+errors.error:
      'Play a reading to select it. The speed shown fits it to the original timing.';
  }
  function changed(){
    stop();chosen=null;
    $('cutError').hidden=true;
    const [a,b]=range();
    fillRange(start);fillRange(end);
    $('startTime').value=seconds(a);$('endTime').value=seconds(b);
    start.setAttribute('aria-valuetext',seconds(a));
    end.setAttribute('aria-valuetext',seconds(b));
    $('cutLength').textContent=seconds(b-a);
    $('cutTiming').textContent=(a!==line().start||b!==line().end)?'Adjusted timing':line().estimated?'Estimated timing':'Exact timing';
    buttons();controls();draw();
  }
  function bounds(a,b){
    [start.min,end.max]=line().limits;
    start.max=b-sheet.minimum;end.min=a+sheet.minimum;
    start.value=a;end.value=b;
    changed();
  }
  function select(i){
    index=i;
    const draft=sheet.draft?.index===i?sheet.draft:null;
    active=draft;
    editor.value=draft?.text??line().text;
    [...$('cutLines').children].forEach((b,n)=>b.setAttribute('aria-pressed',String(n===i)));
    bounds(draft?.start??line().start,draft?.end??line().end);
    $('cutLines').children[i].scrollIntoView({block:'nearest'});
  }
  start.oninput=()=>{end.min=+start.value+sheet.minimum;changed();};
  end.oninput=()=>{start.max=+end.value-sheet.minimum;changed();};
  editor.oninput=changed;
  $('resetCut').onclick=()=>bounds(line().start,line().end);
  $('original').onclick=()=>play($('original'));
  $('context').onclick=()=>{
    stop();
    $('context').setAttribute('aria-pressed',String($('context').getAttribute('aria-pressed')!=='true'));
  };
  graph.onclick=e=>{
    if(working||saving||!source)return;
    const pos=(e.clientX-graph.getBoundingClientRect().left)/graph.clientWidth*source.length;
    const next=sheet.lines.findIndex(l=>l.start<=pos&&l.end>pos);
    if(next>=0&&next!==index)select(next);
  };
  async function play(btn,slot){
    const pause=btn.classList.contains('listening');
    stop();
    if(pause)return;
    const id=previewId;
    try{
      ctx??=new AudioContext();
      await ctx.resume();
      if(id!==previewId)return;
      const [a,b]=range();
      let replacement;
      if(slot){
        replacement=clips.get(slot)||await decode(path(active,slot));
        if(id!==previewId)return;
        if(replacement.length!==b-a)throw Error('Length mismatch. Generate again.');
        clips.set(slot,replacement);chosen=slot;
        for(const option of $('cutOptions').children)option.setAttribute('aria-pressed',String(option===btn));
        controls();draw();
      }
      const extra=$('context').getAttribute('aria-pressed')==='true'?Math.round(sheet.rate*1.25):0;
      const left=Math.max(0,a-extra),right=Math.min(source.length,b+extra);
      const clip=ctx.createBuffer(1,right-left,sheet.rate);
      clip.copyToChannel(source.subarray(left,right),0);
      if(replacement)clip.copyToChannel(replacement,0,a-left);
      playing=ctx.createBufferSource();playing.buffer=clip;
      const gain=ctx.createGain(),now=ctx.currentTime,level=audio.muted?0:audio.volume;
      gain.gain.setValueAtTime(0,now);
      gain.gain.linearRampToValueAtTime(level,now+.005);
      gain.gain.setValueAtTime(level,now+clip.duration-.005);
      gain.gain.linearRampToValueAtTime(0,now+clip.duration);
      playing.connect(gain).connect(ctx.destination);
      playing.onended=()=>{if(id===previewId)stop();};
      playing.start(now);
      btn.classList.add('listening');btn.querySelector('svg').outerHTML=icon('pause');
      if(!slot)draw();
      $('cutHead').hidden=false;
      function move(){
        $('cutHead').style.left=100*Math.min(right,left+(ctx.currentTime-now)*sheet.rate)/source.length+'%';
        frame=requestAnimationFrame(move);
      }
      move();
    }catch(err){stop();failure(err);}
  }
  async function open(item){
    audio.pause();audition.pause();stop();
    const serial=++version;
    take=item;source=null;sheet=null;active=null;clips.clear();chosen=null;
    $('punchVoice').textContent=displayVoice(take.voice)+' · '+take.style;
    $('cutError').hidden=$('punchBody').hidden=true;
    $('punchLoad').hidden=false;
    panel.showModal();
    try{
      const [info,data]=await Promise.all([api('punch/'+take.id),decode('audio/'+take.id)]);
      if(serial!==version)return;
      if(data.length!==info.frames)throw Error('This recording changed. Reopen Punch In.');
      source=data;sheet=info;
      $('cutLines').replaceChildren(...sheet.lines.map((row,i)=>{
        const b=create('button','cutLine');
        b.append(create('span','',String(i+1).padStart(2,'0')),create('span','',row.text));
        b.onclick=()=>select(i);
        return b;
      }));
      $('punchBody').hidden=false;
      const pos=selected?.id===take.id?audio.currentTime*sheet.rate:0;
      const current=sheet.lines.findIndex(row=>row.start<=pos&&pos<row.end);
      select(sheet.draft?.index??Math.max(0,current));
      progress(job);
    }catch(err){if(serial===version)failure(err);}
    finally{if(serial===version)$('punchLoad').hidden=true;}
  }
  function progress(value){
    if(!panel.open||!sheet)return;
    working=value?.engine==='punch'&&take.id===value.source;
    if(working){
      $('cutStage').textContent=value.stage;
      $('cutCancel').disabled=value.state==='stopping';
    }
    controls();
  }
  function ready(value){
    if(panel.open&&sheet&&take.id===value.source){
      sheet.draft=value.draft;clips.clear();
      select(value.draft.index);
    }else notify('Readings ready. Reopen Punch In on the original take.');
  }
  $('readings').onclick=async()=>{
    if(job||starting||saving||working)return;
    stop();
    const [a,b]=range();
    const payload={take:take.id,revision:sheet.revision,index,start:a,end:b,text:editor.value.trim(),device};
    $('cutError').hidden=true;
    starting=working=true;
    $('cutStage').textContent='Starting render';
    controls();counts();
    try{
      const next=await api('punch',payload);
      starting=false;
      await watch(next);
    }catch(err){failure(err);}
    finally{starting=working=false;controls();counts();}
  };
  $('cutCancel').onclick=()=>$('cancel').click();
  $('commitCut').onclick=async()=>{
    if(saving||working||!fits(active)||!chosen)return;
    stop();saving=true;controls();
    try{
      const result=await api(path(active,chosen),{});
      state.takes=await api('takes');
      const edited=state.takes.find(t=>t.id===result.take);
      if(!edited)throw Error('Refresh Library to find the edited copy.');
      if($('text').value===take.settings.text){$('text').value=edited.settings.text;counts();}
      setTake(edited);recent();
      panel.close();
      location.hash='studio';
      requestAnimationFrame(()=>$('player').scrollIntoView({block:'center'}));
      notify('Edited take saved · Original kept in Library');
    }catch(err){failure(err);}
    finally{saving=false;controls();}
  };
  panel.oncancel=e=>{if(saving)e.preventDefault();};
  panel.onclose=()=>{version++;stop();source=null;sheet=null;clips.clear();};
  $('punchClose').onclick=()=>panel.close();
  $('punch').onclick=()=>open(selected);
  return {open,progress,ready,failure};
})();
