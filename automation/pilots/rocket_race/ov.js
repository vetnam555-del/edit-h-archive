const {chromium}=require('playwright');(async()=>{const [html,dir,W0,...rs]=process.argv.slice(2),F=30,W=+W0;const br=await chromium.launch();const L=[];for(const r of rs){const [a,b]=r.split('-').map(Number);for(let i=Math.round(a*F);i<Math.round(b*F);i++)L.push(i)}
await Promise.all([...Array(W).keys()].map(async w=>{const p=await br.newPage({viewport:{width:1080,height:860}});await p.goto('file://'+html);await p.evaluate(()=>document.fonts.load('800 40px P'));
if(w==0){await p.evaluate(()=>drawCover());await p.screenshot({path:dir+'/cover.png',omitBackground:true})}
for(let k=w;k<L.length;k+=W){const i=L[k];await p.evaluate(t=>draw(t),i/F+1e-4);await p.screenshot({path:`${dir}/${String(i).padStart(5,'0')}.png`,omitBackground:true})}}));await br.close();console.log(L.length+'장')})()
