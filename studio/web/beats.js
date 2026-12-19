'use strict';
(() => {
  const panel=$('beats');
  const controls=['bpm','bars','meter','fit','rate','lead'];
  const canvas=$('beatWave');
  let take, params, clip, synced, ticks, ctx, sources=[], bus, tickGain;
  let rev=0, timer, controller, frame, origin=0, cursor=0;
  let loop=true, metronome=false, busy=false;
  const isPlaying=()=>sources.length>0;
  const duration=()=>params.bars * Number(params.meter[0]) * 4 / Number(params.meter[2]) * 60 / params.bpm;
  const beatCount=()=>params.bars * Number(params.meter[0]);

  function disable(value){
    for(const id of ['dragBeat','saveBeat','beatSeek','beatPlay','beatStart'])$(id).disabled=value;
  }
  function error(message){
    $('beatError').textContent=message;
    $('beatError').hidden=!message;
  }
  function moveCursor(){
    $('beatHead').style.left=100*cursor+'%';
    $('beatSeek').value=cursor;
    const total=duration();
    $('beatTime').textContent=Number.isFinite(total)?(cursor*total).toFixed(2)+' / '+total.toFixed(3)+' s':'';
  }
  function update(){
    if(!isPlaying())return;
    const fraction=(ctx.currentTime-origin)/synced.duration;
    cursor=loop?Math.max(0,fraction)%1:Math.min(1,Math.max(0,fraction));
    moveCursor();
    frame=requestAnimationFrame(update);
  }
  function stop(rewind=false){
    for(const source of sources){
      source.onended=null;
      source.stop();
      source.disconnect();
    }
    sources=[];
    cancelAnimationFrame(frame);
    if(rewind)cursor=0;
    $('beatPlay').innerHTML=icon('play');
    $('beatPlay').setAttribute('aria-label','Play preview');
    if(params)moveCursor();
  }
  function gains(){
    if(!bus)return;
    bus.gain.value=audio.muted?0:audio.volume*(metronome ? .76 : 1);
    tickGain.gain.value=metronome ? .24 : 0;
  }
  // Construct a separate, sample-locked metronome. Only the dry preview goes to disk.
  function makeClick(){
    const buffer=ctx.createBuffer(1,synced.length,synced.sampleRate);
    const samples=buffer.getChannelData(0), hz=buffer.sampleRate;
    for(let i=0;i<beatCount();i++){
      const at=Math.round(i*samples.length/beatCount());
      const accent=i%Number(params.meter[0])===0;
      for(let n=0;n<hz*.045 && at+n<samples.length;n++){
        const t=n/hz;
        samples[at+n]=(accent?1:.66)*Math.sin(2*Math.PI*(accent?1560:1040)*t)*Math.exp(-110*t);
      }
    }
    return buffer;
  }
  async function play(){
    if(!synced||isPlaying()||!panel.open)return;
    audio.pause();audition.pause();
    if(!ctx){
      ctx=new AudioContext();
      bus=ctx.createGain();bus.connect(ctx.destination);
      tickGain=ctx.createGain();tickGain.connect(bus);
    }
    const version=rev;
    await ctx.resume();
    if(version!==rev||isPlaying()||!panel.open)return;
    ticks??=makeClick();
    if(cursor>=.99999)cursor=0;
    const start=ctx.currentTime+.02, offset=cursor*synced.duration;
    origin=start-offset;
    gains();
    for(const buffer of [synced,ticks]){
      const node=ctx.createBufferSource();
      node.buffer=buffer;node.loop=loop;
      node.connect(buffer===ticks?tickGain:bus);
      node.start(start,offset);
      sources.push(node);
    }
    sources[0].onended=()=>{cursor=1;stop();};
    $('beatPlay').innerHTML=icon('pause');
    $('beatPlay').setAttribute('aria-label','Pause preview');
    update();
  }
  function jump(value){
    const resume=isPlaying();
    stop();cursor=value;moveCursor();
    if(resume)play();
  }
  $('beatPlay').onclick=()=>isPlaying()?stop():play();
  $('beatStart').onclick=()=>jump(0);
  $('beatSeek').oninput=()=>jump(+$('beatSeek').value);
  $('beatLoop').onclick=()=>{
    loop=!loop;
    $('beatLoop').setAttribute('aria-pressed',String(loop));
    if(isPlaying())jump(cursor);
  };
  $('clickTrack').onclick=()=>{
    metronome=!metronome;
    $('clickTrack').setAttribute('aria-pressed',String(metronome));
    gains();
  };
  panel.addEventListener('keydown',e=>{
    if(e.code==='Space'&&!['INPUT','SELECT','BUTTON','A'].includes(e.target.tagName)){
      e.preventDefault();$('beatPlay').click();
    }
  });

  function paint(){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!synced||!w||!h)return;
    const scale=window.devicePixelRatio||1;
    canvas.width=w*scale;canvas.height=h*scale;
    const c=canvas.getContext('2d');
    c.scale(scale,scale);
    const mid=(h+20)/2, bars=params.bars, beats=beatCount();
    c.font='11px "Cascadia Mono", monospace';
    const stride=2**Math.max(0,Math.ceil(Math.log2(bars*32/w)));
    for(let i=0;i<bars;i++){
      const x=i*w/bars;
      if(!(i%stride)){
        c.fillStyle='#c5d6ff';c.fillText(String(i+1),x+4,12);
      }
      if(!(i%2)){
        c.fillStyle='#ffffff06';c.fillRect(x,20,w/bars,h-20);
      }
    }
    for(let i=0;i<beats;i++){
      const bar=i%Number(params.meter[0])===0;
      if(!bar&&w/beats<5)continue;
      c.fillStyle=bar?'#bad0ff73':'#b2caff30';
      c.fillRect(Math.round(i*w/beats),20,1,h-20);
    }
    c.fillStyle='#bad0ff73';c.fillRect(w-1,20,1,h-20);c.fillRect(0,mid,w,1);
    const lead=params.lead*60/params.bpm/duration()*w;
    if(lead>0){
      c.fillStyle='#6194ff29';c.fillRect(0,20,lead,h-20);
      c.fillStyle='#83adff';c.fillRect(lead,20,2,h-20);
    }
    const samples=synced.getChannelData(0), count=Math.ceil(w/2.6);
    const peaks=new Float32Array(count);
    let max=.001;
    for(let i=0;i<samples.length;i++){
      const k=Math.floor(i*count/samples.length);
      const v=Math.abs(samples[i]);
      peaks[k]=Math.max(peaks[k],v);max=Math.max(max,v);
    }
    const grad=c.createLinearGradient(0,0,w,0);
    grad.addColorStop(0,'#978aff');grad.addColorStop(.5,'#63c1ff');grad.addColorStop(1,'#9586ff');
    c.fillStyle=grad;
    peaks.forEach((peak,i)=>{
      const a=Math.pow(peak/max,.67)*(mid-24);
      if(a>.2)c.fillRect(i*w/count,mid-a,1.9,2*a);
    });
  }
  new ResizeObserver(paint).observe(canvas);

  function showMessage(text){
    $('beatMessage').textContent=text;
    $('beatMessage').hidden=!text;
  }
  function schedule(){
    const version=++rev;
    clearTimeout(timer);controller?.abort();
    disable(true);stop(true);error('');
    clip=synced=ticks=null;
    canvas.width=canvas.width;
    $('beatSaved').hidden=true;
    $('beatHint').textContent='Drag to Live saves the dry WAV and opens a floating window. Drag its blue strip to an audio track.';
    $('beatRatio').textContent='';
    $('beatExplanation').textContent='The click is only in the preview. Your original take stays unchanged.';
    $('beatRatio').parentElement.classList.remove('warning');
    $('beatTime').textContent='';
    if(!$('bpm').value||!$('bpm').checkValidity())return showMessage('Set a tempo from 30 to 300 BPM, with up to two decimal places.');
    if(!$('bars').value||!$('bars').checkValidity())return showMessage('Set a whole number of bars from 1 to 64.');
    params={take:take.id,bpm:+$('bpm').value,bars:+$('bars').value,meter:$('meter').value,
      rate:+$('rate').value,fit:$('fit').value};
    $('lead').max=beatCount()*4/Number(params.meter[2])-.25;
    params.lead=+$('lead').value;
    $('leadAmount').value=params.lead+(params.lead===1?' beat':' beats');
    $('lead').setAttribute('aria-valuetext',$('leadAmount').value);
    fillRange($('lead'));moveCursor();
    try{localStorage.setItem('formant-grid',JSON.stringify(params));}catch{}
    showMessage('Fitting vocal…');
    timer=setTimeout(()=>prepare(version),240);
  }
  async function prepare(version){
    controller=new AbortController();
    try{
      const res=await fetch('/api/beats/preview',{method:'POST',signal:controller.signal,
        headers:{'Content-Type':'application/json','X-Formant':'1'},body:JSON.stringify(params)});
      if(!res.ok){
        const detail=(await res.json()).detail;
        throw Error(typeof detail==='string'?detail:'Check the BPM, bars and start position.');
      }
      const bytes=await res.arrayBuffer();
      if(version!==rev)return;
      const info=name=>res.headers.get('X-Beat-'+name);
      const decoded=await new OfflineAudioContext(1,1,params.rate).decodeAudioData(bytes);
      if(version!==rev)return;
      if(decoded.length!==Number(info('Frames')))throw Error('The preview length did not match the exported WAV.');
      synced=decoded;
      clip={token:info('Id'),name:info('Name')};
      const speed=+info('Speed'),silence=+info('Tail')/params.rate;
      const warning=Math.abs(speed-1)>.2;
      $('beatRatio').textContent=speed.toFixed(2)+'×';
      $('beatRatio').parentElement.classList.toggle('warning',warning);
      const fit=silence>.001?('Original speed with '+silence.toFixed(2)+' s of silence at the end.'):
        (Math.abs(speed-1)<.0001?'Your take already fits.':'Pitch preserved. '+(warning?'Large time change. Listen for artifacts.':'The full vocal fits the grid.'));
      $('beatExplanation').textContent=fit+(params.meter==='6/8'?' BPM and start use quarter notes. Click counts eighths.':'');
      showMessage('');paint();disable(false);
    }catch(err){
      if(version!==rev||err.name==='AbortError')return;
      showMessage(err.message);disable(true);
    }
  }

  async function save(drag){
    if(!clip||busy)return;
    busy=true;error('');
    const version=rev;
    const token=clip.token;
    $('dragBeat').disabled=$('saveBeat').disabled=true;
    controls.forEach(id=>$(id).disabled=true);
    try{
      const result=await api('beats/'+token+'/save',{});
      if(version!==rev)return;
      $('beatName').textContent=result.filename;
      $('getBeat').href='/api/beats/'+token+'/wav';
      $('getBeat').download=result.filename;
      $('beatSaved').hidden=false;
      $('beatHint').textContent='Saved in output/formant/beat-sync. Match Live to '+params.bpm+' BPM and turn Warp off for the exact timing.';
      if(drag){
        stop(true);
        await api('beats/'+token+'/drag',{});
      }
    }catch(err){if(version===rev)error(err.message);}
    finally{
      busy=false;controls.forEach(id=>$(id).disabled=false);
      $('dragBeat').disabled=$('saveBeat').disabled=!clip;
    }
  }
  $('saveBeat').onclick=()=>save(false);
  $('dragBeat').onclick=()=>save(true);
  $('showBeat').onclick=async()=>{
    if(clip)try{await api('beats/'+clip.token+'/show',{});}catch(err){error(err.message);}
  };
  controls.forEach(id=>$(id).oninput=schedule);
  $('lead').ondblclick=()=>{$('lead').value=0;schedule();};
  $('beatClose').onclick=()=>panel.close();
  panel.onclose=()=>{
    ++rev;controller?.abort();clearTimeout(timer);stop(true);
    synced=ticks=clip=null;
    if(ctx){ctx.close();ctx=bus=tickGain=null;}
  };
  $('sync').onclick=()=>{
    if(!selected||busy)return;
    audio.pause();audition.pause();take=selected;
    $('beatSource').textContent=[displayVoice(take.voice),take.style,take.seconds.toFixed(2)+' s'].filter(Boolean).join(' · ');
    $('beatSource').title=take.filename;
    let last;
    try{last=JSON.parse(localStorage.getItem('formant-grid'));}catch{}
    if(last){
      for(const key of ['bpm','bars','meter','rate'])$(key).value=last[key];
    }
    $('lead').max=448;
    $('lead').value=last?.take===take.id?last.lead:0;
    $('fit').value=last?.take===take.id?last.fit:'auto';
    panel.showModal();panel.scrollTop=0;schedule();
  };
})();
