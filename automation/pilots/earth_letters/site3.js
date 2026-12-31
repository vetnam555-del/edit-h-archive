// 나사 사이트에 KIM 을 치고, 첫 글자를 톡 쳐서 땅 이름을 보는 화면(첫 글자가 영상에 나온 그 빙하일 때까지 다시 친다)
const {chromium,devices}=require('playwright');const fs=require('fs');(async()=>{const br=await chromium.launch();
for(let tr=0;tr<9;tr++){const c=await br.newContext({viewport:{width:540,height:430},deviceScaleFactor:2,isMobile:true,hasTouch:true,userAgent:devices['iPhone 14'].userAgent});const p=await c.newPage();
await p.goto('https://science.nasa.gov/specials/your-name-in-landsat/',{waitUntil:'load',timeout:30000});await p.waitForTimeout(700);
let F=[];const s=async()=>F.push(await p.screenshot());await s();await p.click('#nameInput');for(const ch of 'KIM'){await p.keyboard.type(ch);await s()}
await p.click('#enterButton');const t0=Date.now(),T=[];while(Date.now()-t0<2300){T.push([Date.now()-t0,F.length]);await s()}
const alt=await p.$$eval('#nameBoxes img',b=>b.map(x=>x.alt).join(' '));if(!alt.startsWith('k_0')){await c.close();continue}
const im=p.locator('#nameBoxes img').first(),bb=await im.boundingBox();const n0=F.length;await im.tap();for(let i=0;i<9;i++){await s();await p.waitForTimeout(50)}
fs.mkdirSync('site/k',{recursive:true});F.forEach((b,i)=>fs.writeFileSync(`site/k/${String(i).padStart(3,'0')}.png`,b));fs.writeFileSync('site/k/t.json',JSON.stringify({alt,T,n0,bb,n:F.length}));console.log(tr,alt,F.length,'톡 치기 전',n0,JSON.stringify(bb));break}
await br.close()})().catch(e=>{console.error(String(e).slice(0,300));process.exit(1)})
