// 게임에 얹는 종이·아이콘을 투명 그림으로 만든다
const {chromium}=require('playwright'); const fs=require('fs');
const F=fs.readFileSync('/root/.cache/edit-h-fonts/PretendardVariable.woff2').toString('base64');
const css=`@font-face{font-family:P;font-weight:45 920;src:url(data:font/woff2;base64,${F}) format('woff2-variations')}*{margin:0;box-sizing:border-box}html,body{background:transparent;font-family:P;letter-spacing:-.03em}
.box{display:inline-block;padding:40px}.c{display:inline-block;background:#FFF7E6;border-radius:26px;padding:26px 40px 30px;transform:rotate(-4deg);box-shadow:0 12px 34px rgba(0,0,0,.5);color:#161513;text-align:center;border:6px solid #FF5233}
.t{font-weight:800;font-size:40px;color:#E03A1C;line-height:1}.b{font-weight:900;font-size:118px;line-height:1.12}.s{font-weight:700;font-size:44px;line-height:1.25;white-space:nowrap}`;
const card=(b,s,x='')=>`<div class=box><div class=c><div class=t>잡았다!</div><div class=b>${b}</div><div class=s style="${x}">${s}</div></div></div>`;
const items={c1:card('일복','부르지 않아도<br>일이 와요'),c2:card('먹을 복','가는 맛집마다<br>자리가 있어요'),c3:card('돈복','월급이 통장에<br>오래 머물러요'),
 c0:card('돈복','월급이 통장에<br>오래 머물러요','filter:blur(13px)'),
 star:`<div class=box style="padding:16px"><div style="font-size:92px;line-height:1;color:#FFD93B;text-shadow:0 0 22px rgba(255,217,59,.85),0 2px 6px #000">★</div></div>`,
 pause:`<div class=box style="padding:20px"><div style="width:190px;height:190px;border-radius:95px;background:rgba(0,0,0,.55);display:flex;gap:26px;align-items:center;justify-content:center"><i style="width:26px;height:84px;background:#fff;border-radius:8px"></i><i style="width:26px;height:84px;background:#fff;border-radius:8px"></i></div></div>`};
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:900,height:700}});
for(const [k,h] of Object.entries(items)){await p.setContent(`<style>${css}</style>${h}`);await p.evaluate(()=>document.fonts.ready);await p.locator('.box').screenshot({path:k+'.png',omitBackground:true});}
await b.close()})();
