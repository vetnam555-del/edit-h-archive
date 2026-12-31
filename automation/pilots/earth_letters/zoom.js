// 우주에서 한 곳으로 내려가는 화면을 만들 재료: 같은 자리를 확대 단계마다 한 장씩
const {chromium}=require('playwright');const [out,...sp]=process.argv.slice(2);(async()=>{
const br=await chromium.launch({args:['--use-gl=swiftshader','--enable-webgl','--ignore-gpu-blocklist']});
await Promise.all(sp.map(async s=>{const [name,lat,lng,z0,z1]=s.split(',').map((v,i)=>i?+v:v);
 const p=await (await br.newContext({viewport:{width:1080,height:860},locale:'ko-KR'})).newPage();
 await p.goto(`https://earthengine.google.com/timelapse/#v=${lat},${lng},${z1},latLng&t=0`,{waitUntil:'domcontentloaded',timeout:30000});await p.waitForTimeout(5000);
 await p.addStyleTag({content:'iframe{position:fixed!important;top:0!important;left:0!important;width:1080px!important;height:860px!important;z-index:2147483000!important;border:0!important}'});
 const f=p.frames().find(x=>x.url().includes('timelapse_player'));if(!f)throw new Error(name+' 화면이 안 열림');
 await f.addStyleTag({content:'body *{visibility:hidden!important} canvas,video{visibility:visible!important} [id*=scaleBar],[class*=scaleBar]{visibility:hidden!important}'});
 await f.evaluate(()=>window.dispatchEvent(new Event('resize')));await p.waitForTimeout(700);
 await f.evaluate(()=>{timelapse.pause();timelapse.seekToFrame(38)});
 for(let z=z1;z>=z0-1e-9;z-=1){await f.evaluate(([lat,lng,zoom])=>{timelapse.pause();timelapse.setNewView({center:{lat,lng},zoom},true)},[lat,lng,z]);await p.waitForTimeout(z===z1?3800:2300);await f.evaluate(()=>{timelapse.pause();timelapse.seekToFrame(38)});await p.waitForTimeout(700);
  await p.screenshot({path:`${out}/${name}_${z.toFixed(1)}.png`})}
 console.log(name,await f.evaluate(()=>timelapse.getCurrentCaptureTime()))}));
await br.close()})().catch(e=>{console.error(String(e.message||e).split('\n')[0]);process.exit(1)})
