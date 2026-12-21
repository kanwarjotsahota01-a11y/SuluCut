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
function checkpoint(){past.push(copy({words:project.words,style:project.style}));if(past.length>35)past.shift();future=[]}
function mark(){groupWords=null;lastCaptionKey="";dirty=true;project.exported=false;$("saved").textContent="Unsaved changes";$("download").hidden=true;clearTimeout(timer);timer=setTimeout(()=>save().catch(e=>message(e.message,true)),950)}
async function save(){
  clearTimeout(timer);
  if(!project||!dirty||busy(project))return;
  if(saving){await saving;return save()}
  const id=project.id, snap=JSON.stringify(payload());
  $("saved").textContent="Saving…";
  saving=request(path(),"PUT",JSON.parse(snap));
  try{
    const p=await saving;
    if(project?.id===id&&JSON.stringify(payload())===snap){dirty=false;project=p;words();syncSettings();$("saved").textContent="Saved";}
  }catch(e){$("saved").textContent="Not saved";throw e}
  finally{saving=null}
}
function payload(){return {words:project.words,style:project.style,ratio:project.ratio,resolution:project.resolution,fps:project.fps}}
async function list(){
  const rows=await request(api+"/projects");
  const container=$("projects");container.replaceChildren();
  for(const p of rows){let b=document.createElement("button");b.className="project"+(p.id===project?.id?" active":"");let title=document.createElement("b"),sub=document.createElement("small");title.textContent=p.name;sub.textContent=p.status+" · "+p.stage;b.append(title,sub);b.onclick=()=>open(p.id).catch(e=>message(e.message,true));container.append(b)}
  if(!rows.length){const p=document.createElement("p");p.textContent="No projects yet.";container.append(p)}
}
async function open(id){
  await save();clearTimeout(poll);loading=true;
  try{project=await request(api+"/projects/"+id);lastCaptionKey="";past=[];future=[];selection.clear();dirty=false;draw(true);await list();schedule()}finally{loading=false}
}
function schedule(){
  clearTimeout(poll);
  if(!busy(project))return;
  const id=project.id;
  poll=setTimeout(async()=>{try{if(project?.id!==id)return;project=await request(api+"/projects/"+id);draw(!busy(project));if(!busy(project))await list();schedule()}catch(e){message(e.message,true);schedule()}},1200);
}
function syncSettings(){
  for(const el of document.querySelectorAll("[data-k]")){const v=project.style[el.dataset.k];if(el.type==="checkbox")el.checked=!!v;else if(el.type==="color")el.value="#"+v;else el.value=v}
  $("ratio").value=project.ratio;$("resolution").value=project.resolution;$("fps").value=project.fps;
  for(const el of $("styles").children)el.classList.toggle("active",Number(el.dataset.id)===project.style.id)
}
function draw(rebuild){
  if(!project)return;
  const active=busy(project),ready=!active&&!!project.meta&&!!project.preview;
  $("projectTitle").textContent=project.name;
  const url=path()+"/video/preview";
  if(project.preview&&$("video").getAttribute("src")!==url){$("video").src=url}
  if(!project.preview){$("video").removeAttribute("src");$("video").load()}
  $("previewBlank").hidden=!!project.preview;
  $("guide").hidden=!project.preview||!$("guides").checked;
  message(project.stage+(project.error?" — "+project.error:"")+(project.model?" · "+project.model+" / "+project.device.toUpperCase()+" · Language: "+project.detected:""),project.status==="error");
  $("progress").hidden=!active; if(project.percent==null)$("progress").removeAttribute("value");else $("progress").value=project.percent;
  button("cancel",active);button("delete",!active);button("retry",!active);
  button("full",!!project.preview);button("export",ready);
  $("editor").hidden=!ready;$("emptyEditor").hidden=ready;
  for(const el of $("custom").querySelectorAll("input,select"))el.disabled=!ready;
  for(const el of $("styles").children)el.disabled=!ready;
  for(const id of ["ratio","resolution","fps"])button(id,ready);
  $("download").hidden=!project.exported;$("download").href=path()+"/video/export";$("download").download="SuluCut-Instagram.mp4";
  for(const id of ["srt","vtt","txt"]){$(id).hidden=!ready;$(id).href=path()+"/transcript/"+id;$(id).download="Instagram-captions."+id}
  $("timeline").max=project.meta?.duration||1;
  if(rebuild&&ready){syncSettings();words();}
  drawWave();renderCaption();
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
  if(!project?.preview||!$("captionsOn").checked){$("caption").textContent="";return}
  const t=$("video").currentTime,st=project.style;
  if(groupWords!==project.words||groupCount!==st.per){groupWords=project.words;groupCount=st.per;groupCache=groups(project.words,st.per*(st.per>1?2:1))}
  let lo=0,hi=groupCache.length-1,group;
  while(lo<=hi){const m=(lo+hi)>>1,g=groupCache[m];if(t<g[0].s)hi=m-1;else if(t>=g.at(-1).e)lo=m+1;else{group=g;break}}
  const i=group?.findIndex((w,n)=>t>=w.s&&t<Math.max(w.e,(group[n+1]?.s-w.e<.22?group[n+1].s:w.e)));
  const box=$("caption");const key=JSON.stringify([group?.[0]?.s,i,st,$("captionsOn").checked,$("previewFrame").clientWidth,$("previewFrame").clientHeight]);
  if(key===lastCaptionKey)return;lastCaptionKey=key;box.replaceChildren();
  if(!group||i<0)return;
  const frame=$("previewFrame");
  const v=$("video"),rates={"9:16":9/16,"4:5":4/5,"1:1":1,"16:9":16/9};const ar=rates[project.ratio]||project.meta.width/project.meta.height,vh=1920,vw=vh*ar;
  const scale=Math.min(frame.clientWidth/vw,frame.clientHeight/vh),width=vw*scale,height=vh*scale;v.style.width=width+"px";v.style.height=height+"px";Object.assign($("guide").style,{inset:"auto",left:(frame.clientWidth-width)/2+width*.06+"px",top:(frame.clientHeight-height)/2+height*.09+"px",width:width*.81+"px",height:height*.74+"px"});
  Object.assign(box.style,{left:(frame.clientWidth-width)/2+width*st.x/100+"px",top:(frame.clientHeight-height)/2+height*st.y/100+"px",maxWidth:width*.84+"px",fontSize:Math.max(11,st.size*Math.min(width,height)/1080)+"px",fontFamily:st.font+", sans-serif",fontWeight:st.weight,lineHeight:st.line_spacing,letterSpacing:st.spacing*width/1080+"px",textAlign:st.align,opacity:st.opacity/100,background:st.background?"#"+st.bg_color:"transparent"});
  group.forEach((w,n)=>{if(st.anim==="type"&&n>i)return;if(n>0&&n%st.per===0)box.append(document.createElement("br"));let span=document.createElement("span");span.textContent=w.w+(n===group.length-1?"":" ");span.style.fontFamily=/[\u0600-\u06FF]/.test(w.w)?"Noto Sans Arabic":/[\u0A00-\u0A7F]/.test(w.w)?"Noto Sans Gurmukhi":/[\u0900-\u097F]/.test(w.w)?"Noto Sans Devanagari":st.font;span.style.color="#"+(n===i||st.anim==="karaoke"&&n<=i?st.highlight:st.color);if(st.outline)span.style.webkitTextStroke=Math.min(1.5,st.outline*width/1080*.35)+"px #101010";if(st.shadow)span.style.textShadow="0 2px 3px #101010";box.append(span)});
  if(["pop","bounce","impact","zoom","fade","slide"].includes(st.anim)&&box.animate&&!(matchMedia("(prefers-reduced-motion: reduce)").matches)){let motion=st.anim==="fade"?[{opacity:.2},{opacity:1}]:st.anim==="slide"?[{transform:"translate(-50%, -30%)"},{transform:"translate(-50%, -50%)"}]:[{transform:"translate(-50%, -50%) scale(.85)"},{transform:"translate(-50%, -50%) scale("+ (1+.08*st.intensity)+")"},{transform:"translate(-50%, -50%) scale(1)"}];box.animate(motion,{duration:200/st.speed})}
}
function drawWave(){const c=$("wave"),g=c.getContext("2d"),a=project?.waveform||[];g.clearRect(0,0,c.width,c.height);g.fillStyle=getComputedStyle(document.documentElement).getPropertyValue("--dim");a.forEach((v,i)=>{let h=Math.max(2,v*c.height);g.fillRect(i*c.width/a.length,(c.height-h)/2,Math.max(1,c.width/a.length-1),h)});g.fillStyle=getComputedStyle(document.documentElement).getPropertyValue("--brand");g.fillRect(($("video").currentTime/(project?.meta?.duration||1))*c.width,0,2,c.height)}
function tick(){if(project?.preview){let t=$("video").currentTime;$("timeline").value=t;$("time").textContent=time(t)+" / "+time(project.meta.duration);renderCaption();drawWave()}requestAnimationFrame(tick)}
async function action(fn){try{await fn()}catch(e){message(e.message,true)}}
$("upload").onsubmit=e=>{e.preventDefault();action(async()=>{await save();const form=new FormData();form.append("file",$("file").files[0]);form.append("mode",$("mode").value);form.append("language",$("language").value);xhr=new XMLHttpRequest();xhr.open("POST",api+"/upload");$("abortUpload").hidden=false;$("uploadProgress").hidden=false;button("uploadBtn",false);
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
$("undo").onclick=()=>{if(!past.length)return;future.push(copy({words:project.words,style:project.style}));Object.assign(project,past.pop());selection.clear();words();syncSettings();mark()};
$("redo").onclick=()=>{if(!future.length)return;past.push(copy({words:project.words,style:project.style}));Object.assign(project,future.pop());selection.clear();words();syncSettings();mark()};
$("split").onclick=()=>{const i=[...selection][0],w=project.words[i],text=w.w.trim().split(/\s+/);const split=text.length>1?text.shift():Array.from(w.w).slice(0,Math.floor(Array.from(w.w).length/2)).join("");const rest=text.length?text.join(" "):w.w.slice(split.length).trim();if(!split||!rest)return;mutate(()=>{const mid=(w.s+w.e)/2;project.words.splice(i,1,{...w,w:split,e:mid},{...w,w:rest,s:mid})})};
$("merge").onclick=()=>{const ids=[...selection].sort((a,b)=>a-b);if(ids.some((v,i)=>i&&v!==ids[i-1]+1)){message("Select consecutive words to merge.",true);return}mutate(()=>{const a=project.words.slice(ids[0],ids.at(-1)+1);project.words.splice(ids[0],a.length,{...a[0],w:a.map(w=>w.w).join(" "),e:a.at(-1).e,uncertain:a.some(w=>w.uncertain)})})};
$("add").onclick=()=>mutate(()=>{const t=Math.min($("video").currentTime,project.meta.duration-.2);project.words.push({w:"New word",s:t,e:Math.min(project.meta.duration,t+.4),p:0,uncertain:true});project.words.sort((a,b)=>a.s-b.s)});
$("remove").onclick=()=>mutate(()=>{project.words=project.words.filter((w,i)=>!selection.has(i))});
$("replaceAll").onclick=()=>{if(!$("find").value)return;mutate(()=>{project.words.forEach(w=>{w.w=w.w.split($("find").value).join($("replace").value)})})};
$("roman").onclick=()=>action(async()=>{if(!confirm("Transliterate the current words to Roman letters? You can undo this."))return;await save();checkpoint();project=await request(path(),"PUT",{...payload(),roman:true});words();draw(true)});
for(const id of ["ratio","resolution","fps"])$(id).onchange=()=>{project[id]=id==="resolution"?Number($(id).value):$(id).value;mark()};
for(const el of $("custom").querySelectorAll("[data-k]"))el.onchange=()=>{checkpoint();let v=el.type==="checkbox"?el.checked:el.type==="color"?el.value.slice(1).toUpperCase():["number","range"].includes(el.type)||el.dataset.k==="weight"?Number(el.value):el.value;project.style[el.dataset.k]=v;mark();editButtons();renderCaption()};
$("full").onclick=()=>{const f=$("previewFrame");if(f.requestFullscreen)f.requestFullscreen().catch(e=>message("Full-screen preview is not supported on this device.",true));else if($("video").webkitEnterFullscreen)$("video").webkitEnterFullscreen()};
let drag=null;
$("moveCaption").onchange=()=>{$("caption").style.pointerEvents=$("moveCaption").checked?"auto":"none";$("caption").style.cursor=$("moveCaption").checked?"move":"default";$("caption").style.touchAction=$("moveCaption").checked?"none":"auto"};
$("caption").onpointerdown=e=>{if(!$("moveCaption").checked||!project||busy(project))return;checkpoint();drag={x:e.clientX,y:e.clientY,sx:project.style.x,sy:project.style.y};$("caption").setPointerCapture(e.pointerId)};
$("caption").onpointermove=e=>{if(!drag)return;const v=$("video");project.style.x=Math.max(10,Math.min(85,drag.sx+(e.clientX-drag.x)/v.clientWidth*100));project.style.y=Math.max(10,Math.min(88,drag.sy+(e.clientY-drag.y)/v.clientHeight*100));lastCaptionKey="";renderCaption()};
$("caption").onpointerup=$("caption").onpointercancel=()=>{if(drag){drag=null;syncSettings();mark();editButtons()}};
$("guides").onchange=()=>{$("guide").hidden=!$("guides").checked||!project?.preview};
$("captionsOn").onchange=()=>{lastCaptionKey="";renderCaption()};
$("timeline").oninput=()=>{$("video").currentTime=Number($("timeline").value)};
$("wave").onclick=e=>{if(project?.meta){const r=$("wave").getBoundingClientRect();$("video").currentTime=(e.clientX-r.left)/r.width*project.meta.duration}};
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=""}});
async function init(){
 const data=await request(api+"/presets");presets=data.presets;$("limits").textContent=data.max_mb+" MB · "+Math.round(data.max_seconds/60)+" minute upload limit";
 for(const f of data.fonts){const o=new Option(f,f);$("font").add(o)}
 for(const a of [...new Set(presets.map(x=>x.anim))])$("animation").add(new Option(a,a));
 for(const p of presets){const b=document.createElement("button");b.dataset.id=p.id;b.className="preset";b.disabled=true;const sample=document.createElement("b");sample.textContent="Aa  "+p.name;sample.style.color="#"+p.highlight;b.append(sample);b.onclick=()=>{checkpoint();project.style=copy(p);syncSettings();mark();renderCaption();editButtons()};$("styles").append(b)}
 await list();tick();
}
action(init);
