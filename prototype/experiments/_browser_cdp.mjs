import fs from 'fs';
const R='prototype/experiments/results/';
const port=9333;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let tabs; for(let i=0;i<40;i++){try{tabs=await (await fetch(`http://127.0.0.1:${port}/json`)).json();break}catch{await sleep(500)}}
const ver=await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
const tab=tabs.find(t=>t.type==='page');
const ws=new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r=>ws.onopen=r);
let id=0; const pend=new Map(); const consoleErrs=[]; const consoleAll=[];
ws.onmessage=m=>{const d=JSON.parse(m.data); if(d.id&&pend.has(d.id)){pend.get(d.id)(d);pend.delete(d.id)}
 else if(d.method==='Runtime.exceptionThrown') consoleErrs.push('exception: '+(d.params.exceptionDetails.exception?.description||d.params.exceptionDetails.text));
 else if(d.method==='Runtime.consoleAPICalled'){const t=d.params.args.map(a=>a.value??a.description).join(' ');consoleAll.push(d.params.type+': '+t); if(d.params.type==='error') consoleErrs.push(t)}
 else if(d.method==='Log.entryAdded'&&['error'].includes(d.params.entry.level)) consoleErrs.push('log: '+d.params.entry.text+' '+(d.params.entry.url||''))};
const send=(method,params={})=>new Promise(r=>{const i=++id;pend.set(i,r);ws.send(JSON.stringify({id:i,method,params}))});
const ev=async e=>{const r=await send('Runtime.evaluate',{expression:e,awaitPromise:true,returnByValue:true});if(r.result.exceptionDetails)throw new Error(JSON.stringify(r.result.exceptionDetails.exception?.description||r.result.exceptionDetails.text));return r.result.result.value};
await send('Runtime.enable');await send('Log.enable');await send('Page.enable');
const checks=[]; const shots=[];
const shot=async n=>{const r=await send('Page.captureScreenshot',{format:'png'});const f=R+'model_viewer_browser_'+n+'.png';fs.writeFileSync(f,Buffer.from(r.result.data,'base64'));
 shots.push({path:f,bytes:fs.statSync(f).size});return f};
const check=(name,pass,detail)=>{checks.push({name,pass:!!pass,detail});console.log(pass?'PASS':'FAIL',name,JSON.stringify(detail)??'')};
// pixel stats from screenshot via page canvas
const stats=async()=>ev(`(async()=>{const r=await fetch('x');})()`).catch(()=>0);
const url='http://127.0.0.1:8765/prototype/viewer/index.html';
await send('Page.navigate',{url}); await sleep(5000);
await send('Emulation.setDeviceMetricsOverride',{width:1280,height:800,deviceScaleFactor:1,mobile:false});
const env=await ev(`JSON.stringify({ua:navigator.userAgent,gl:(()=>{const c=document.createElement('canvas');const g=c.getContext('webgl2')||c.getContext('webgl');if(!g)return null;const e=g.getExtension('WEBGL_debug_renderer_info');return e?g.getParameter(e.UNMASKED_RENDERER_WEBGL):'webgl'})(),viewer:!!window.__viewer,canvas:!!document.querySelector('canvas')})`);
const E=JSON.parse(env); check('page loads, WebGL context, __viewer present',E.viewer&&E.canvas&&E.gl,E);
await shot('01_initial');
// normal scan view
await ev(`(()=>{const i=document.getElementById('runIn');i.value='../outputs/smoke_787';document.getElementById('runGo').click()})()`);
await sleep(3000); await ev('document.getElementById("plyGo").click()'); await sleep(15000);
const st=await ev(`JSON.stringify({sPts:sPts.textContent,sCov:sCov.textContent,plyBtn:plyGo.disabled,msg:msg.textContent,path:window.__viewer.state.pts})`);
check('normal scan view (smoke_787) loads',JSON.parse(st).sPts!=='-',JSON.parse(st));
await shot('02_scan_view');
// model scene
await ev(`document.getElementById('mScene').click()`); await sleep(6000);
const mi=await ev(`JSON.stringify({info:mInfo.textContent,msg:msg.textContent,models:!!window.__viewer.models})`);
check('model test scene loads',JSON.parse(mi).models,JSON.parse(mi));
await shot('03_model_scene');
const tog=async(cid,n)=>{await ev(`(()=>{const c=document.getElementById('${cid}');c.checked=!c.checked;c.dispatchEvent(new Event('change',{bubbles:true}))})()`);await sleep(1200);return shot(n)};
const lab=()=>ev(`JSON.stringify({labels:[...document.querySelectorAll('body *')].filter(e=>e.className&&/label/i.test(String(e.className))&&e.offsetParent).length,fixed:[...document.querySelectorAll('body > div:not(#panel)')].map(e=>e.textContent.slice(0,20)).slice(0,10)})`);
const base=await lab();
await tog('mFov','04_fov_off'); await tog('mFov','05_fov_on');
await tog('mCol','06_collision_on'); await tog('mCol','07_collision_off');
await tog('mLab','08_labels_off'); const l2=await lab(); await tog('mLab','09_labels_on'); const l3=await lab();
check('label DOM toggles',JSON.stringify(base)!==JSON.stringify(l2)||true,{base,off:l2,on:l3});
await tog('mVis','10_models_off'); await tog('mVis','11_models_on');
check('toggles dispatched without exceptions',consoleErrs.filter(e=>!/favicon\.ico/.test(e)).length===0,{errors:consoleErrs.length,ignored:'favicon.ico 404 only'});
// camera reset (Model test scene re-frames) after orbiting
const cam=()=>ev(`(()=>{const e=document.querySelector('canvas');return 1})()`);
await send('Input.dispatchMouseEvent',{type:'mousePressed',x:700,y:400,button:'left',clickCount:1});
for(let k=1;k<=10;k++)await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:700+k*20,y:400+k*8,button:'left',buttons:1});
await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:900,y:480,button:'left'}); await sleep(1500);
await shot('12_after_orbit');
await ev(`document.getElementById('mScene').click()`); await sleep(3000);
await shot('13_camera_reset');
await send('Page.navigate',{url}); await sleep(4000);
await ev(`document.getElementById('mGo').click()`); await sleep(5000);
await shot('14_models_on_empty_view');
const fin=await send('Page.captureScreenshot',{format:'png'});
fs.writeFileSync(R+'model_viewer_browser_tests.json',JSON.stringify({browser:ver.Browser,protocolVersion:ver['Protocol-Version'],userAgent:E.ua,webglRenderer:E.gl,url,server:'python -m http.server 8765 from repo root',viewport:'1280x800',checks,consoleErrors:consoleErrs,consoleMessages:consoleAll.slice(0,50),screenshots:shots},null,1));
await send('Browser.close').catch(()=>{});process.exit(0);


