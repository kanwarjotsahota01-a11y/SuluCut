/* V5: time math shared by the Reels editor and regression tests. */
"use strict";
const ReelsTimeline = (() => {
  const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
  function fps(value){
    const [n,d=1]=String(value).split("/").map(Number), rate=n/d;
    return Number.isFinite(rate)&&rate>0&&rate<=240?rate:null;
  }
  function frameStep(time,rate,direction,duration){
    if(!rate)return null;
    const frame=time*rate, next=direction>0?Math.floor(frame+1e-6)+1:Math.ceil(frame-1e-6)-1;
    return clamp(next/rate,0,duration);
  }
  function range(start,end,duration,lower=0,upper=duration){
    if(![start,end,duration,lower,upper].every(Number.isFinite)||duration<=0)
      throw Error("Enter valid start and end times.");
    const s=Math.round(start*1000)/1000, e=Math.round(end*1000)/1000;
    if(s<Math.max(0,lower)-1e-6||e>Math.min(duration,upper)+1e-6||e-s<.001-1e-8)
      throw Error("Choose a positive time range inside the video, without overlapping adjacent captions.");
    return {s,e};
  }
  function items(project){
    const duration=project.meta.duration;
    return [
      {label:"Source video",items:[{kind:"video",id:"video",s:0,e:duration,label:"Full recording"}]},
      {label:"Captions",items:project.words.map((w,i)=>({kind:"word",id:i,s:w.s,e:w.e,label:w.w}))},
      ...project.scene.texts.map(t=>({label:t.name,items:[{kind:"text",id:t.id,s:t.start,e:t.end||duration,label:t.text}]}))
    ];
  }
  function align(box,mode){
    const hw=Math.min(50,box.w/2),hh=Math.min(50,box.h/2);
    if(mode==="left")return {x:hw};
    if(mode==="center")return {x:50};
    if(mode==="right")return {x:100-hw};
    if(mode==="top")return {y:hh};
    if(mode==="middle")return {y:50};
    if(mode==="bottom")return {y:100-hh};
    throw Error("Unknown alignment.");
  }
  return {fps,frameStep,range,items,align};
})();
if(typeof module!=="undefined")module.exports=ReelsTimeline;
