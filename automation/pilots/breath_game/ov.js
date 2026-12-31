const {chromium}=require('playwright');(async()=>{const [a,b,fps,dir]=process.argv.slice(2),A=+a,B=+b,F=+fps;const br=await chromium.launch();
const W=4;await Promise.all([...Array(W).keys()].map(async w=>{const p=await br.newPage({viewport:{width:1080,height:860}});await p.goto('file://'+__dirname+'/ov.html');await p.evaluate(()=>document.fonts.load('800 40px P'));
for(let i=Math.round(A*F)+w;i<Math.round(B*F);i+=W){await p.evaluate(t=>draw(t),i/F+1e-4);await p.screenshot({path:`${dir}/${String(i).padStart(5,'0')}.png`,omitBackground:true})}}));await br.close()})()
