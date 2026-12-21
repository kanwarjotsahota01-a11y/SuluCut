"use strict";
const $=id=>document.getElementById(id), api="/api/instagram", copy=x=>JSON.parse(JSON.stringify(x));
let project=null,presets=[],selection=new Set(),past=[],future=[],dirty=false,saving=null,timer=null,poll=null,xhr=null,loading=false;
const busy=p=>p&&["queued","processing","exporting","uploading"].includes(p.status);
const path=()=>api+"/projects/"+project.id;
async function request(url,method="GET",body){
  const res=await fetch(url,{method,headers:body?{"Content-Type":"application/json"}:{},body:body?JSON.stringify(body):undefined});
  if(!res.ok){let error;try{error=(await res.json()).detail}catch{}throw Error(typeof error==="string"?error:"Request failed ("+res.status+")")}
  return res.json();
}
function message(text,error=false){$("status").textContent=text;$("status").classList.toggle("error",error)}
function time(s){return Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0")}
function button(id,enabled){$(id).disabled=!enabled}
function snapshot(){return copy(payload())}
function checkpoint(){past.push(snapshot());if(past.length>35)past.shift();future=[]}
function mark(){v5Refresh();updateScene();groupWords=null;lastCaptionKey="";dirty=true;project.exported=false;$("saved").textContent="Unsaved changes";editButtons();$("download").hidden=true;clearTimeout(timer);timer=setTimeout(()=>save().catch(e=>message(e.message,true)),950)}
async function save(){
  clearTimeout(timer);
  if(!project||!dirty||busy(project))return;
  if(saving){await saving;return save()}
  const id=project.id, snap=JSON.stringify(payload());
  $("saved").textContent="Saving…";
  saving=request(path(),"PUT",JSON.parse(snap));
  try{
    const p=await saving;
    if(project?.id===id&&JSON.stringify(payload())===snap){dirty=false;project=p;ensureScene();syncSettings();updateScene();$("saved").textContent="Saved";}
  }catch(e){$("saved").textContent="Not saved";throw e}
  finally{saving=null}
}
function payload(){return {words:project.words,style:project.style,ratio:project.ratio,resolution:project.resolution,fps:project.fps,scene:project.scene,name:project.name}}
async function list(){
  const rows=await request(api+"/projects");
  const container=$("projects");container.replaceChildren();
  for(const p of rows){let b=document.createElement("button");b.className="project"+(p.id===project?.id?" active":"");let title=document.createElement("b"),sub=document.createElement("small");title.textContent=p.name;sub.textContent=p.status+" · "+p.stage;b.append(title,sub);b.onclick=()=>open(p.id).catch(e=>message(e.message,true));container.append(b)}
  if(!rows.length){const p=document.createElement("p");p.textContent="No projects yet.";container.append(p)}
}
async function open(id){
  await save();clearTimeout(poll);loading=true;
  try{project=await request(api+"/projects/"+id);ensureScene();selectedLayer="video";lastCaptionKey="";past=[];future=[];selection.clear();dirty=false;draw(true);await list();schedule()}finally{loading=false}
}
function schedule(){
  clearTimeout(poll);
  if(!busy(project))return;
  const id=project.id;
  poll=setTimeout(async()=>{try{if(project?.id!==id)return;project=await request(api+"/projects/"+id);draw(!busy(project));if(!busy(project))await list();schedule()}catch(e){message(e.message,true);schedule()}},1200);
}
function syncSettings(){
  for(const el of document.querySelectorAll("[data-k]")){const v=project.style[el.dataset.k];if(el.type==="checkbox")el.checked=!!v;else if(el.type==="color")el.value="#"+v;else el.value=v}
  ensureScene();$("projectName").value=project.name;$("customCanvas").hidden=project.ratio!=="custom";$("canvasWidth").value=project.scene.custom_width;$("canvasHeight").value=project.scene.custom_height;
  $("ratio").value=project.ratio;$("resolution").value=project.resolution;$("fps").value=project.fps;
  for(const el of $("styles").children)el.classList.toggle("active",Number(el.dataset.id)===project.style.id)
}
function draw(rebuild){
  if(!project)return;
  ensureScene();const active=busy(project),ready=!active&&!!project.meta&&!!project.preview;
  $("projectTitle").textContent=project.name;
  const url=path()+"/video/preview";
  if(project.preview&&$("video").getAttribute("src")!==url){$("video").src=url}
  if(!project.preview){$("video").removeAttribute("src");$("video").load()}
  $("previewBlank").hidden=!!project.preview;
  $("guide").hidden=!project.preview||!$("guides").checked;
  message(project.stage+(project.error?" — "+project.error:"")+(project.model?" · "+project.model+" / "+project.device.toUpperCase()+" · Language: "+project.detected:""),project.status==="error");
  $("progress").hidden=!active; if(project.percent==null)$("progress").removeAttribute("value");else $("progress").value=project.percent;
  button("cancel",active);button("delete",!active);button("retry",!active&&project.meta?.audio!==false);
  button("full",!!project.preview);button("export",ready);
  $("editor").hidden=!ready;$("emptyEditor").hidden=ready;
  for(const el of $("custom").querySelectorAll("input,select"))el.disabled=!ready;
  for(const el of $("styles").children)el.disabled=!ready;
  for(const id of ["ratio","resolution","fps"])button(id,ready);
  $("download").hidden=!project.exported;$("download").href=path()+"/video/export";$("download").download="SuluCut-Instagram.mp4";
  for(const id of ["srt","vtt","txt"]){$(id).hidden=!ready;$(id).href=path()+"/transcript/"+id;$(id).download="Instagram-captions."+id}
  $("timeline").max=project.meta?.duration||1;
  for(const id of ["layerTools","templateTools","projectTools"])$(id).hidden=!ready;
  button("play",!!project.preview);button("mute",!!project.preview);
  if(project.meta)$("metaInfo").textContent=`${project.meta.width} × ${project.meta.height} · ${time(project.meta.duration)} · ${project.meta.fps} fps (source) · ${project.meta.audio===false?"No audio":"Audio track"}`;
  if(rebuild&&ready){syncSettings();words();layerPanel();loadTemplates().catch(e=>message(e.message,true));}
  updateScene();
  drawWave();renderCaption();v5Refresh();
}
function words(){
  const list=$("wordList");list.replaceChildren();
  let uncertain=0;
  project.words.forEach((word,i)=>{
    const row=document.createElement("div");row.className="word"+(word.uncertain?" uncertain":"");row.dataset.index=i;
    const c=document.createElement("input");c.type="checkbox";c.checked=selection.has(i);c.setAttribute("aria-label","Select word "+(i+1));c.onchange=()=>{c.checked?selection.add(i):selection.delete(i);editButtons()};row.append(c);
    for(const k of ["w","s","e"]){const input=document.createElement("input");input.type=k==="w"?"text":"number";input.dir="auto";input.value=word[k];input.setAttribute("aria-label",k==="w"?"Caption word":k==="s"?"Start seconds":"End seconds");if(k!=="w"){input.min=0;input.max=project.meta.duration;input.step=.01}
      input.onchange=()=>{checkpoint();word[k]=k==="w"?input.value:Number(input.value);if(k==="w"){word.uncertain=false;row.classList.remove("uncertain")}mark();review();renderCaption()};row.append(input)}
    row.ondblclick=()=>{$("video").currentTime=word.s};list.append(row)
  });review();editButtons();
}
function review(){$("review").textContent=project.words.filter(w=>w.uncertain).length+" uncertain / "+project.words.length+" words"}
function editButtons(){button("undo",past.length);button("redo",future.length);button("split",selection.size===1);button("merge",selection.size>=2);button("remove",selection.size>0);button("regenSelected",selection.size>0)}
function mutate(fn){checkpoint();fn();selection.clear();words();mark();renderCaption()}
function groups(words,n){const result=[];let group=[];for(const w of words){if(group.length&&(group.length>=n||w.s-group.at(-1).e>.7||group.reduce((a,b)=>a+b.w.length,0)+w.w.length>48)){result.push(group);group=[]}group.push(w)}if(group.length)result.push(group);return result}
let lastCaptionKey="",groupWords=null,groupCount=0,groupCache=[];
function renderCaption(){
  if(!project?.preview||!$("captionsOn").checked){$("captionText").textContent="";return}
  const t=$("video").currentTime,st=project.style;
  if(groupWords!==project.words||groupCount!==st.per){groupWords=project.words;groupCount=st.per;groupCache=groups(project.words,st.per*(st.per>1?2:1))}
  let lo=0,hi=groupCache.length-1,group;
  while(lo<=hi){const m=(lo+hi)>>1,g=groupCache[m];if(t<g[0].s)hi=m-1;else if(t>=g.at(-1).e)lo=m+1;else{group=g;break}}
  const i=group?.findIndex((w,n)=>t>=w.s&&t<Math.max(w.e,(group[n+1]?.s-w.e<.22?group[n+1].s:w.e)));
  const box=$("captionText");const key=JSON.stringify([group?.[0]?.s,i,st,project.scene?.caption,$("captionsOn").checked,$("previewFrame").clientWidth,$("previewFrame").clientHeight]);
  if(key===lastCaptionKey)return;lastCaptionKey=key;box.replaceChildren();
  if(!group||i<0)return;
  const width=$("canvasStage").clientWidth,height=$("canvasStage").clientHeight,scale=Math.min(width,height)/1080;
  Object.assign(box.style,{fontSize:st.size*scale+"px",fontFamily:st.font+", sans-serif",fontWeight:st.weight,lineHeight:st.line_spacing,letterSpacing:st.spacing*scale+"px",textAlign:st.align,opacity:st.opacity/100,background:st.background?"#"+st.bg_color:"transparent"});
  group.forEach((w,n)=>{if(st.anim==="type"&&n>i)return;if(n>0&&n%st.per===0)box.append(document.createElement("br"));let span=document.createElement("span");span.textContent=w.w+(n===group.length-1?"":" ");span.style.fontFamily=/[\u0600-\u06FF]/.test(w.w)?"Noto Sans Arabic":/[\u0A00-\u0A7F]/.test(w.w)?"Noto Sans Gurmukhi":/[\u0900-\u097F]/.test(w.w)?"Noto Sans Devanagari":st.font;span.style.color="#"+(n===i||st.anim==="karaoke"&&n<=i?st.highlight:st.color);if(st.outline)span.style.webkitTextStroke=Math.min(1.5,st.outline*width/1080*.35)+"px #101010";if(st.shadow)span.style.textShadow="0 2px 3px #101010";box.append(span)});
  if(["pop","bounce","impact","zoom","fade","slide"].includes(st.anim)&&box.animate&&!(matchMedia("(prefers-reduced-motion: reduce)").matches)){let motion=st.anim==="fade"?[{opacity:.2},{opacity:1}]:st.anim==="slide"?[{transform:"translateY(20%)"},{transform:"translateY(0)"}]:[{transform:"translateY(0) scale(.85)"},{transform:"translateY(0) scale("+ (1+.08*st.intensity)+")"},{transform:"translateY(0) scale(1)"}];box.animate(motion,{duration:200/st.speed})}
}
function drawWave(){const c=$("wave"),g=c.getContext("2d"),a=project?.waveform||[],duration=project?.meta?.duration||1,t=$("video").currentTime,span=duration/zoom;viewStart=Math.min(Math.max(0,t-span/2),duration-span);viewEnd=viewStart+span;g.clearRect(0,0,c.width,c.height);g.fillStyle=getComputedStyle(document.documentElement).getPropertyValue("--dim");a.forEach((v,i)=>{const at=i/a.length*duration;if(at<viewStart||at>viewEnd)return;let h=Math.max(2,v*c.height);g.fillRect((at-viewStart)/span*c.width,(c.height-h)/2,Math.max(1,c.width/a.length*zoom-1),h)});g.fillStyle=getComputedStyle(document.documentElement).getPropertyValue("--brand");g.fillRect((t-viewStart)/span*c.width,0,2,c.height)}
function tick(){if(project?.preview){let t=$("video").currentTime;$("timeline").value=t;updateTimedTexts(t);$("time").textContent=time(t)+" / "+time(project.meta.duration);renderCaption();drawWave();v5Paint()}requestAnimationFrame(tick)}
async function action(fn){try{await fn()}catch(e){message(e.message,true)}}
$("upload").onsubmit=e=>{e.preventDefault();action(async()=>{await save();const form=new FormData();form.append("file",$("file").files[0]);form.append("mode",$("mode").value);form.append("language",$("language").value);form.append("transcribe_now",String($("autoListen").checked));xhr=new XMLHttpRequest();xhr.open("POST",api+"/upload");$("abortUpload").hidden=false;$("uploadProgress").hidden=false;button("uploadBtn",false);
xhr.upload.onprogress=e=>{if(e.lengthComputable)$("uploadProgress").value=e.loaded/e.total*100};xhr.onload=()=>action(async()=>{const status=xhr.status;let data=JSON.parse(xhr.responseText);finishUpload();if(status>=400)throw Error(data.detail||"Upload failed");await open(data.id)});xhr.onerror=()=>{finishUpload();message("Upload failed. Retry with the same file.",true)};xhr.onabort=()=>{finishUpload();message("Upload cancelled.")};xhr.send(form)})}
function finishUpload(){xhr=null;button("uploadBtn",true);$("abortUpload").hidden=true;$("uploadProgress").hidden=true}
$("abortUpload").onclick=()=>xhr?.abort();
$("refresh").onclick=()=>action(list);
$("cancel").onclick=()=>action(async()=>{await request(path()+"/cancel","POST",{});message("Cancellation requested. Wait for processing to stop.")});
$("retry").onclick=()=>action(async()=>{if(!confirm("Replace this project's captions with a new transcription?"))return;await save();project=await request(path()+"/transcribe","POST",{mode:$("mode").value,language:$("language").value});draw(true);schedule()});
$("regenSelected").onclick=()=>action(async()=>{const ws=[...selection].map(i=>project.words[i]);if(!ws.length)return;const region=[Math.min(...ws.map(w=>w.s)),Math.max(...ws.map(w=>w.e))];if(!confirm("Recheck the selected audio range? Surrounding captions will be kept."))return;await save();project=await request(path()+"/transcribe","POST",{mode:$("mode").value,language:$("language").value,region});draw(true);schedule()});
$("delete").onclick=()=>action(async()=>{if(!confirm("Delete this Instagram project and its video and export?"))return;await request(path(),"DELETE");location.reload()});
$("export").onclick=()=>action(async()=>{await save();project=await request(path()+"/export","POST",{});draw(true);schedule()});
$("save").onclick=()=>action(save);
$("undo").onclick=()=>{if(!past.length)return;future.push(snapshot());Object.assign(project,past.pop());selection.clear();words();syncSettings();layerPanel();mark()};
$("redo").onclick=()=>{if(!future.length)return;past.push(snapshot());Object.assign(project,future.pop());selection.clear();words();syncSettings();layerPanel();mark()};
$("split").onclick=()=>{const i=[...selection][0],w=project.words[i],text=w.w.trim().split(/\s+/);const split=text.length>1?text.shift():Array.from(w.w).slice(0,Math.floor(Array.from(w.w).length/2)).join("");const rest=text.length?text.join(" "):w.w.slice(split.length).trim();if(!split||!rest)return;mutate(()=>{const mid=(w.s+w.e)/2;project.words.splice(i,1,{...w,w:split,e:mid},{...w,w:rest,s:mid})})};
$("merge").onclick=()=>{const ids=[...selection].sort((a,b)=>a-b);if(ids.some((v,i)=>i&&v!==ids[i-1]+1)){message("Select consecutive words to merge.",true);return}mutate(()=>{const a=project.words.slice(ids[0],ids.at(-1)+1);project.words.splice(ids[0],a.length,{...a[0],w:a.map(w=>w.w).join(" "),e:a.at(-1).e,uncertain:a.some(w=>w.uncertain)})})};
$("add").onclick=()=>mutate(()=>{const t=Math.min($("video").currentTime,project.meta.duration-.2);project.words.push({w:"New word",s:t,e:Math.min(project.meta.duration,t+.4),p:0,uncertain:true});project.words.sort((a,b)=>a.s-b.s)});
$("remove").onclick=()=>mutate(()=>{project.words=project.words.filter((w,i)=>!selection.has(i))});
$("replaceAll").onclick=()=>{if(!$("find").value)return;mutate(()=>{project.words.forEach(w=>{w.w=w.w.split($("find").value).join($("replace").value)})})};
$("roman").onclick=()=>action(async()=>{if(!confirm("Transliterate the current words to Roman letters? You can undo this."))return;await save();checkpoint();project=await request(path(),"PUT",{...payload(),roman:true});words();draw(true)});
for(const id of ["ratio","resolution","fps"])$(id).onchange=()=>{checkpoint();project[id]=id==="resolution"?Number($(id).value):$(id).value;syncSettings();mark()};
for(const el of $("custom").querySelectorAll("[data-k]"))el.onchange=()=>{checkpoint();let v=el.type==="checkbox"?el.checked:el.type==="color"?el.value.slice(1).toUpperCase():["number","range"].includes(el.type)||el.dataset.k==="weight"?Number(el.value):el.value;project.style[el.dataset.k]=v;mark();editButtons();renderCaption()};
$("full").onclick=()=>{const f=$("previewFrame");if(f.requestFullscreen)f.requestFullscreen().catch(e=>message("Full-screen preview is not supported on this device.",true));else if($("video").webkitEnterFullscreen)$("video").webkitEnterFullscreen()};
$("guides").onchange=()=>{$("guide").hidden=!$("guides").checked||!project?.preview};
$("captionsOn").onchange=()=>{lastCaptionKey="";renderCaption()};
$("timeline").oninput=()=>{$("video").currentTime=Number($("timeline").value)};
$("wave").onclick=e=>{if(project?.meta){const r=$("wave").getBoundingClientRect();$("video").currentTime=viewStart+(e.clientX-r.left)/r.width*(viewEnd-viewStart)}};
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=""}});
async function init(){
 const data=await request(api+"/presets");presets=data.presets;$("limits").textContent=data.max_mb+" MB · "+Math.round(data.max_seconds/60)+" minute upload limit";
 for(const f of data.fonts){const o=new Option(f,f);$("font").add(o)}
 for(const a of [...new Set(presets.map(x=>x.anim))])$("animation").add(new Option(a,a));
 for(const p of presets){const b=document.createElement("button");b.dataset.id=p.id;b.className="preset";b.disabled=true;const sample=document.createElement("b");sample.textContent="Aa  "+p.name;sample.style.color="#"+p.highlight;b.append(sample);b.onclick=()=>{checkpoint();project.style=copy(p);syncSettings();mark();renderCaption();editButtons()};$("styles").append(b)}
 await list();tick();
}
// V4: independent canvas, transform controls and reusable layout templates.
let selectedLayer="video",savedTemplates=[],drag=null,lastLayoutKey="",zoom=1,viewStart=0,viewEnd=0;
const defaultScene=()=>({version:1,background:{color:"000000",color2:"000000",kind:"solid",fit:"fill",x:50,y:50,w:100,h:100,blur:0,brightness:100,opacity:100,darken:0},video:{x:50,y:50,w:100,h:100,rotation:0,opacity:100,fit:"fit",border:0,border_color:"FFFFFF",visible:true,locked:false,name:"Original video"},caption:{w:84,h:30,rotation:0,visible:true,locked:false,name:"Captions"},texts:[],order:["video","caption"],custom_width:1080,custom_height:1920});
function ensureScene(){if(project&&!project.scene)project.scene=defaultScene()}
function currentLayer(id=selectedLayer){return id==="background"?project.scene.background:id==="caption"?project.scene.caption:id==="video"?project.scene.video:project.scene.texts.find(t=>t.id===id)}
function boxGeom(id=selectedLayer){let t=currentLayer(id);if(!t)return null;return id==="caption"?{...t,x:project.style.x,y:project.style.y}:t}
function scriptFont(text,base){return /[\u0600-\u077f]/.test(text)?"Noto Sans Arabic":/[\u0a00-\u0a7f]/.test(text)?"Noto Sans Gurmukhi":/[\u0900-\u097f]/.test(text)?"Noto Sans Devanagari":base}
function boxStyle(el,t){Object.assign(el.style,{left:t.x+"%",top:t.y+"%",width:t.w+"%",height:t.h+"%",transform:`translate(-50%,-50%) rotate(${t.rotation||0}deg)`})}
function updateScene(){if(!project?.meta)return;ensureScene();const s=project.scene,f=$("previewFrame"),stage=$("canvasStage"),m=project.meta,ar=project.ratio==="custom"?s.custom_width/s.custom_height:({"9:16":9/16,"4:5":4/5,"1:1":1,"16:9":16/9}[project.ratio]||m.width/m.height);const h=Math.min(f.clientHeight-16,(f.clientWidth-16)/ar),w=h*ar;if(w<=0||h<=0)return;
 const key=JSON.stringify([s,project.style.x,project.style.y,project.wallpaper_revision,project.id,w,h,selectedLayer,$("moveCaption").checked,busy(project)]);if(key===lastLayoutKey)return;lastLayoutKey=key;lastCaptionKey="";stage.style.width=w+"px";stage.style.height=h+"px";
 const b=s.background,v=s.video,c=s.caption;stage.style.background=b.kind==="gradient"?`linear-gradient(#${b.color},#${b.color2})`:"#"+b.color;
 const wall=$("wallpaper");wall.hidden=b.kind!=="image"||!project.wallpaper;if(!wall.hidden){const url=path()+"/wallpaper.png?v="+project.wallpaper_revision;if(wall.getAttribute("src")!==url)wall.src=url;boxStyle(wall,b);Object.assign(wall.style,{objectFit:{fit:"contain",fill:"cover",stretch:"fill"}[b.fit],opacity:b.opacity/100,filter:`brightness(${b.brightness}%) blur(${b.blur*Math.min(w,h)/1080}px)`})}
 $("darkOverlay").style.background=`rgba(0,0,0,${b.darken/100})`;$("darkOverlay").style.zIndex="1";const order=id=>String(2+s.order.indexOf(id));
 boxStyle($("video"),v);Object.assign($("video").style,{visibility:v.visible?"visible":"hidden",objectFit:{fit:"contain",fill:"cover",stretch:"fill"}[v.fit],opacity:v.opacity/100,border:v.border*Math.min(w,h)/1080+"px solid #"+v.border_color,zIndex:order("video")});
 const caption=$("caption");boxStyle(caption,{...c,x:project.style.x,y:project.style.y});caption.style.visibility=c.visible?"visible":"hidden";caption.style.zIndex=order("caption");
 const container=$("overlayTexts");container.replaceChildren();for(const t of s.texts){const node=document.createElement("div");node.id=t.id;node.className="reelText";node.dir="auto";node.textContent=t.text;boxStyle(node,t);Object.assign(node.style,{color:"#"+t.color,fontFamily:scriptFont(t.text,t.font),fontSize:t.size*Math.min(w,h)/1080+"px",textAlign:t.align,justifyContent:t.align==="left"?"flex-start":t.align==="right"?"flex-end":"center",opacity:t.opacity/100,background:t.background?"#"+t.bg_color:"transparent",webkitTextStroke:t.outline*Math.min(w,h)/1080*.35+"px #"+t.outline_color,textShadow:t.shadow?"0 2px 3px #101010":"none",zIndex:order(t.id)});container.append(node)}
 updateTimedTexts($("video").currentTime);const guide=$("guide");Object.assign(guide.style,{inset:"9% 13% 17% 6%",width:"auto",height:"auto"});const geo=boxGeom();const sel=$("selectionBox");sel.hidden=!project.preview||busy(project)||!$("moveCaption").checked||!geo||geo.locked||geo.visible===false;if(!sel.hidden)boxStyle(sel,geo);renderCaption();}
function updateTimedTexts(time){if(!project?.scene)return;for(const t of project.scene.texts){let n=$(t.id);if(!n)continue;let end=t.end||project.meta.duration;n.hidden=!t.visible||time<t.start||time>=end;if(t.animation==="fade")n.style.opacity=t.opacity/100*Math.max(0,Math.min(1,(time-t.start)/.2,(end-time)/.2));}}
function changeLayer(id){selectedLayer=id;layerPanel();lastLayoutKey="";updateScene()}
function addText(kind){if(!project||project.scene.texts.length>=12)return message("Up to 12 text layers.",true);checkpoint();const id="text-"+Math.random().toString(36).slice(2);project.scene.texts.push({id,name:kind,text:kind==="Creator name"?"@kanwar.edit":"HEADLINE",x:50,y:kind==="Creator name"?88:12,w:88,h:14,rotation:0,opacity:100,size:kind==="Creator name"?48:70,font:"Poppins ExtraBold",color:"FFFFFF",outline_color:"101010",outline:3,shadow:false,background:false,bg_color:"101010",align:"center",start:0,end:0,animation:"none",visible:true,locked:false});project.scene.order.push(id);changeLayer(id);mark();editButtons()}
function property(parent,label,key,type,opts={}){let wrap=document.createElement("label"),input=document.createElement(type==="select"?"select":type==="textarea"?"textarea":"input");wrap.textContent=label;if(type!=="select"&&type!=="textarea")input.type=type;if(opts.wide)wrap.className="wide";if(type==="select")for(const val of opts.values)input.add(new Option(val,val));if(type==="number"){input.min=opts.min;input.max=opts.max;input.step=opts.step||1}const target=selectedLayer==="caption"&&["x","y"].includes(key)?project.style:currentLayer();let v=target[key];if(type==="checkbox")input.checked=!!v;else input.value=type==="color"?"#"+v:v;input.disabled=!!currentLayer().locked&&key!=="locked";input.onchange=()=>{checkpoint();let value=type==="checkbox"?input.checked:type==="number"?Math.max(+opts.min,Math.min(+opts.max,Number(input.value))):type==="color"?input.value.slice(1).toUpperCase():input.value;target[key]=value;mark();layerPanel();editButtons();};wrap.append(input);parent.append(wrap)}
function layerPanel(){if(!project?.scene)return;const s=project.scene,container=$("layers");container.replaceChildren();if(!currentLayer())selectedLayer="video";for(const id of [...s.order].reverse().concat("background")){const t=currentLayer(id),r=document.createElement("div");r.className="layerRow";const b=document.createElement("button");b.textContent=id==="background"?"Wallpaper":t.name;b.classList.toggle("active",id===selectedLayer);b.onclick=()=>changeLayer(id);r.append(b);if(id!=="background")for(const [key,on,off] of [["visible","Hide","Show"],["locked","Unlock","Lock"]]){const bt=document.createElement("button");bt.textContent=t[key]?on:off;bt.setAttribute("aria-pressed",String(!!t[key]));bt.onclick=()=>{checkpoint();t[key]=!t[key];mark();layerPanel();editButtons()};r.append(bt)}container.append(r)}
 const t=currentLayer(),p=$("properties");for(const b of $("v5Align").querySelectorAll("button"))b.disabled=!!t.locked;p.replaceChildren();$("propertyTitle").textContent=selectedLayer==="background"?"Wallpaper properties":t.name;const num=(label,key,min,max,step=1)=>property(p,label,key,"number",{min,max,step});const sel=(label,key,values)=>property(p,label,key,"select",{values});const color=(label,key)=>property(p,label,key,"color");const check=(label,key)=>property(p,label,key,"checkbox");
 if(selectedLayer!=="background")property(p,"Layer name","name","text",{wide:true});if(selectedLayer==="background"){sel("Background","kind",["solid","gradient","image"]);color("Color","color");color("Gradient end","color2");sel("Image fit","fit",["fit","fill","stretch"]);num("Blur","blur",0,40);num("Brightness %","brightness",10,200);num("Dark overlay %","darken",0,100);$("wallpaperUploadRow").hidden=false}else{$("wallpaperUploadRow").hidden=true;num("Rotation °","rotation",-180,180)}
 num("X %","x",0,100,.1);num("Y %","y",0,100,.1);num("Width %","w",1,selectedLayer==="caption"?100:200,.1);num("Height %","h",1,selectedLayer==="caption"?100:200,.1);if(selectedLayer!=="caption")num("Opacity %","opacity",0,100);
 if(selectedLayer==="video"){sel("Fit","fit",["fit","fill","stretch"]);num("Border","border",0,30);color("Border color","border_color")}
 if(selectedLayer.startsWith("text-")){property(p,"Text","text","textarea",{wide:true});sel("Font","font",[...$("font").options].map(o=>o.value));num("Font size","size",12,200);color("Text color","color");num("Outline","outline",0,12);color("Outline color","outline_color");sel("Alignment","align",["left","center","right"]);check("Shadow","shadow");check("Background box","background");color("Box color","bg_color");num("Start seconds","start",0,project.meta.duration,.1);num("End seconds (0 = full)","end",0,project.meta.duration,.1);sel("Animation","animation",["none","fade"])}
 let idx=s.order.indexOf(selectedLayer);button("upLayer",idx>=0&&idx<s.order.length-1);button("downLayer",idx>0);button("removeLayer",selectedLayer.startsWith("text-"));button("duplicateLayer",selectedLayer.startsWith("text-"));$("lockAspectRow").hidden=selectedLayer==="caption";}
$("addHeadline").onclick=()=>addText("Headline");$("addName").onclick=()=>addText("Creator name");for(const [id,delta] of [["upLayer",1],["downLayer",-1]])$(id).onclick=()=>{checkpoint();let a=project.scene.order,i=a.indexOf(selectedLayer);[a[i],a[i+delta]]=[a[i+delta],a[i]];mark();layerPanel();editButtons()};
$("removeLayer").onclick=()=>{checkpoint();project.scene.texts=project.scene.texts.filter(t=>t.id!==selectedLayer);project.scene.order=project.scene.order.filter(t=>t!==selectedLayer);changeLayer("video");mark();editButtons()};
$("duplicateLayer").onclick=()=>{if(project.scene.texts.length>=12)return message("Up to 12 text layers.",true);checkpoint();const t=copy(currentLayer());t.id="text-"+Math.random().toString(36).slice(2);t.name+=" copy";project.scene.texts.push(t);project.scene.order.push(t.id);changeLayer(t.id);mark();editButtons()};
$("moveCaption").onchange=()=>{lastLayoutKey="";updateScene()};
$("selectionBox").onpointerdown=e=>{const t=boxGeom();if(!t||t.locked||busy(project))return;checkpoint();drag={x:e.clientX,y:e.clientY,geom:copy(t),resize:e.target===$("resizeHandle"),rect:$("canvasStage").getBoundingClientRect()};$("selectionBox").setPointerCapture(e.pointerId);e.preventDefault()};
$("selectionBox").onpointermove=e=>{if(!drag)return;const t=currentLayer(),dx=(e.clientX-drag.x)/drag.rect.width*100,dy=(e.clientY-drag.y)/drag.rect.height*100,clamp=(x,l,h)=>Math.max(l,Math.min(h,x));if(drag.resize){const max=selectedLayer==="caption"?100:200;t.w=clamp(drag.geom.w+dx*2,1,max);t.h=clamp($("lockAspect").checked&&selectedLayer!=="caption"?drag.geom.h*t.w/drag.geom.w:drag.geom.h+dy*2,1,max)}else{const pos=selectedLayer==="caption"?project.style:t;pos.x=clamp(drag.geom.x+dx,0,100);pos.y=clamp(drag.geom.y+dy,0,100);if(Math.abs(pos.x-50)<1.5)pos.x=50;if(Math.abs(pos.y-50)<1.5)pos.y=50;$("centerX").hidden=pos.x!==50;$("centerY").hidden=pos.y!==50}lastLayoutKey="";updateScene()};
$("selectionBox").onpointerup=$("selectionBox").onpointercancel=()=>{if(!drag)return;drag=null;$("centerX").hidden=$("centerY").hidden=true;syncSettings();layerPanel();mark();editButtons()};
$("wallpaperUpload").onchange=()=>action(async()=>{await save();const file=$("wallpaperUpload").files[0];if(!file)return;const id=project.id,fd=new FormData();fd.append("file",file);message("Uploading wallpaper…");const res=await fetch(path()+"/wallpaper",{method:"POST",body:fd});const data=await res.json();if(!res.ok)throw Error(data.detail||"Wallpaper upload failed");if(project?.id!==id)return;project=data;draw(true);changeLayer("background");$("wallpaperUpload").value=""});
$("projectName").onchange=()=>{checkpoint();project.name=$("projectName").value;mark();$("projectTitle").textContent=project.name;editButtons()};$("duplicateProject").onclick=()=>action(async()=>{await save();const p=await request(path()+"/duplicate","POST",{});await open(p.id)});
for(const [id,k] of [["canvasWidth","custom_width"],["canvasHeight","custom_height"]])$(id).onchange=()=>{checkpoint();project.scene[k]=Math.max(320,Math.min(3840,2*Math.round(Number($(id).value)/2)));mark();editButtons()};
$("play").onclick=()=>action(async()=>{let v=$("video");if(v.paused)await v.play();else v.pause()});$("video").onplay=()=>$("play").textContent="Pause";$("video").onpause=()=>$("play").textContent="Play";$("mute").onclick=()=>{let v=$("video");v.muted=!v.muted;$("mute").textContent=v.muted?"Unmute":"Mute"};
const starterNames=["Punjabi Podcast","Hindi Podcast","Urdu Podcast","English Podcast","Gaming Reel","Motivational Reel","Educational Reel","Clean Minimal Reel","Cinematic Reel","Interview Reel"];
for(const n of starterNames)$("starterList").add(new Option(n,n));function templateData(name){return {name,version:1,scene:copy(project.scene),style:copy(project.style),ratio:project.ratio,resolution:project.resolution,fps:project.fps}}
function applyTemplate(t){checkpoint();const {scene,style,ratio,resolution,fps}=copy(t);Object.assign(project,{scene,style,ratio,resolution,fps});if(project.scene.background.kind==="image"&&!project.wallpaper)project.scene.background.kind="solid";changeLayer("video");syncSettings();mark();editButtons()}
$("applyStarter").onclick=()=>{let i=starterNames.indexOf($("starterList").value),s=defaultScene(),style=copy(presets[[12,12,12,12,13,1,28,11,9,12][i]]);if(i<4||i===9){Object.assign(s.video,{y:35,w:94,h:50});style.y=73;style.x=50;s.background.kind="gradient";s.background.color="121212";s.background.color2="303030"}applyTemplate({scene:s,style,ratio:"9:16",resolution:1080,fps:"30"})};
async function loadTemplates(){savedTemplates=await request(api+"/templates");const el=$("templatesList"),previous=el.value;el.replaceChildren(new Option("Choose template", ""));for(const t of savedTemplates)el.add(new Option(t.name,t.id));el.value=previous;}
function chosen(){let t=savedTemplates.find(t=>t.id===$("templatesList").value);if(!t)throw Error("Choose a saved template first.");return t}
$("applyTemplate").onclick=()=>action(async()=>applyTemplate(chosen()));$("duplicateTemplate").onclick=()=>action(async()=>{const t=copy(chosen());delete t.id;t.name+=" copy";await request(api+"/templates","POST",t);await loadTemplates();message("Template duplicated.")});$("saveTemplate").onclick=()=>action(async()=>{await request(api+"/templates","POST",templateData($("templateName").value));await loadTemplates();message("Template saved.")});$("updateTemplate").onclick=()=>action(async()=>{let t=chosen();await request(api+"/templates","POST",{...templateData($("templateName").value||t.name),id:t.id});await loadTemplates();message("Template updated.")});$("deleteTemplate").onclick=()=>action(async()=>{let t=chosen();if(!confirm("Delete template "+t.name+"?"))return;await request(api+"/templates/"+t.id,"DELETE");await loadTemplates()});$("exportTemplate").onclick=()=>action(async()=>{let t=copy(chosen());delete t.id;const url=URL.createObjectURL(new Blob([JSON.stringify(t,null,2)],{type:"application/json"}));let a=document.createElement("a");a.href=url;a.download="SuluCut-template.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});$("importTemplate").onchange=()=>action(async()=>{let f=$("importTemplate").files[0];if(!f||f.size>256*1024)throw Error("Choose a valid template JSON file up to 256 KB.");let t=JSON.parse(await f.text());delete t.id;await request(api+"/templates","POST",t);await loadTemplates();$("importTemplate").value="";message("Template imported.")});
$("dropZone").ondragover=e=>{e.preventDefault();$("dropZone").classList.add("over")};$("dropZone").ondragleave=()=>$("dropZone").classList.remove("over");$("dropZone").ondrop=e=>{e.preventDefault();$("dropZone").classList.remove("over");if(e.dataTransfer.files.length){const dt=new DataTransfer();dt.items.add(e.dataTransfer.files[0]);$("file").files=dt.files}};
new ResizeObserver(()=>{if(project){lastLayoutKey="";updateScene()}}).observe($("previewFrame"));
$("zoomTimeline").oninput=()=>{zoom=Number($("zoomTimeline").value);drawWave()};
window.addEventListener("keydown",e=>{if(!project||busy(project)||["INPUT","TEXTAREA","SELECT","BUTTON"].includes(document.activeElement?.tagName))return;if(e.code==="Space"){e.preventDefault();$("play").click()}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){e.preventDefault();$(e.shiftKey?"redo":"undo").click()}});
// V5 timeline: same saved word/text data and same V4 export path.
let v5Rows=[],v5Key="",v5LastPaint=0,v5ProjectId=null;
function v5Selected(){
  const value=$("v5Target").value;
  if(value.startsWith("word:")){
    const i=Number(value.slice(5)),w=project.words[i];return w?{kind:"word",id:i,s:w.s,e:w.e}:null;
  }
  const t=project.scene.texts.find(t=>t.id===value);
  return t?{kind:"text",id:t.id,s:t.start,e:t.end||project.meta.duration,locked:t.locked}:null;
}
function v5Fields(){
  const t=v5Selected(), enabled=!!t&&!t.locked;
  $("v5Start").value=t?t.s:"";$("v5End").value=t?t.e:"";
  for(const k of ["v5Apply","v5Start","v5End"])button(k,enabled);
}
function v5Refresh(){
  const ready=!!project?.meta&&project.preview&&!busy(project);
  $("v5Timeline").hidden=!ready;
  if(!ready)return;
  const target=$("v5Target"),old=v5ProjectId===project.id?target.value:"";
  v5ProjectId=project.id;v5Rows=ReelsTimeline.items(project);
  target.replaceChildren(new Option("Select a caption or text layer",""));
  // The dropdown provides keyboard access to the same segments as the visual tracks.
  const captionOptions=document.createElement("optgroup");captionOptions.label="Captions";
  project.words.forEach((w,i)=>captionOptions.append(new Option((i+1)+". "+w.w,"word:"+i)));
  target.append(captionOptions);
  const textOptions=document.createElement("optgroup");textOptions.label="Text layers";
  project.scene.texts.forEach(t=>textOptions.append(new Option(t.name,t.id)));target.append(textOptions);
  target.value=old;v5Fields();
  const rate=ReelsTimeline.fps(project.meta.fps);button("v5Prev",!!rate);button("v5Next",!!rate);
  v5Key="";v5Paint(true);
}
function v5Paint(force=false){
  if($("v5Timeline").hidden||!project?.meta)return;
  const now=performance.now();if(!force&&now-v5LastPaint<100)return;v5LastPaint=now;
  const c=$("v5Tracks"),g=c.getContext("2d"),css=getComputedStyle(document.documentElement),left=160,rowH=32,
    span=Math.max(.001,viewEnd-viewStart),w=c.width-left,t=$("video").currentTime;
  const key=JSON.stringify([viewStart,viewEnd,t,$("v5Target").value,project.id]);
  if(key===v5Key&&!force)return;v5Key=key;
  c.height=Math.max(32,v5Rows.length*rowH);
  const x=s=>left+(s-viewStart)/span*w, color=k=>css.getPropertyValue(k).trim();
  g.font="14px system-ui";g.textBaseline="middle";
  v5Rows.forEach((row,i)=>{
    const y=i*rowH;
    g.fillStyle=color("--card");g.fillRect(0,y,left-3,rowH-1);
    g.fillStyle=color("--text");g.fillText(row.label.slice(0,20),8,y+rowH/2,left-16);
    for(const item of row.items){
      if(item.e<=viewStart||item.s>=viewEnd)continue;
      const a=Math.max(left,x(item.s)),b=Math.min(c.width,x(item.e));
      const id=item.kind==="word"?"word:"+item.id:item.id;
      g.fillStyle=color(id===$("v5Target").value?"--accent":"--solid-hi");
      g.fillRect(a,y+4,Math.max(1,b-a-1),rowH-8);
      if(b-a>35){g.save();g.beginPath();g.rect(a+3,y,b-a-6,rowH);g.clip();g.fillStyle=color(id===$("v5Target").value?"--frame":"--text");g.fillText(item.label,a+5,y+rowH/2);g.restore();}
    }
  });
  g.fillStyle=color("--brand");g.fillRect(Math.max(left,Math.min(c.width-2,x(t))),0,2,c.height);
  $("v5Viewport").textContent=time(viewStart)+" – "+time(viewEnd)+" · "+v5Rows.length+" tracks";
}
$("v5Target").onchange=()=>{v5Fields();const t=v5Selected();if(t)$("video").currentTime=t.s;v5Paint(true)};
$("v5Tracks").onclick=e=>{
  if(!project||busy(project))return;
  const c=$("v5Tracks"),r=c.getBoundingClientRect(),px=(e.clientX-r.left)/r.width*c.width,py=(e.clientY-r.top)/r.height*c.height;
  if(px<160)return;
  const t=viewStart+(px-160)/(c.width-160)*(viewEnd-viewStart),row=v5Rows[Math.floor(py/32)];
  $("video").currentTime=Math.max(0,Math.min(project.meta.duration,t));
  const item=row?.items.find(i=>i.s<=t&&i.e>t);
  if(item&&item.kind!=="video"){$("v5Target").value=item.kind==="word"?"word:"+item.id:item.id;v5Fields();}
  v5Paint(true);
};
$("v5Apply").onclick=()=>action(async()=>{
  const item=v5Selected();if(!item||item.locked||busy(project))return;
  if($("v5Start").value===""||$("v5End").value==="")throw Error("Enter both timing values.");
  const duration=project.meta.duration,start=Number($("v5Start").value),end=Number($("v5End").value);
  const lower=item.kind==="word"?(project.words[item.id-1]?.e||0):0,
    upper=item.kind==="word"?(project.words[item.id+1]?.s??duration):duration;
  const r=ReelsTimeline.range(start,end,duration,lower,upper);
  checkpoint();
  if(item.kind==="word")Object.assign(project.words[item.id],r);
  else Object.assign(currentLayer(item.id),{start:r.s,end:r.e});
  words();layerPanel();mark();renderCaption();message("Timing updated.");
});
for(const [id,dir] of [["v5Prev",-1],["v5Next",1]])$(id).onclick=()=>{
  if(!project?.meta||busy(project))return;const v=$("video");v.pause();
  const t=ReelsTimeline.frameStep(v.currentTime,ReelsTimeline.fps(project.meta.fps),dir,project.meta.duration);if(t!==null)v.currentTime=t;
};
for(const b of $("v5Align").querySelectorAll("button"))b.onclick=()=>{
  if(!project?.meta||busy(project))return;
  const geom=boxGeom();if(!geom||geom.locked)return;
  const pos=selectedLayer==="caption"?project.style:currentLayer();
  const mode=b.dataset.align,xy=ReelsTimeline.align(geom,mode);
  checkpoint();Object.assign(pos,xy);syncSettings();layerPanel();mark();
};
action(init);
