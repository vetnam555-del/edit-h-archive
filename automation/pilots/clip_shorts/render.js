const { chromium } = require('playwright');
const FONT='file:///root/.cache/edit-h-fonts/PretendardVariable.woff2';
const css=`@font-face{font-family:'Pretendard';font-weight:45 920;font-style:normal;src:url('file:///root/.cache/edit-h-fonts/PretendardVariable.woff2') format('woff2-variations'),url('file:///root/.cache/edit-h-fonts/PretendardVariable.woff2') format('woff2');}
*{margin:0;padding:0;box-sizing:border-box}body{width:1080px;height:1920px;font-family:'Pretendard',sans-serif;color:#fff;word-break:keep-all}`;
const base=`<div style="position:absolute;inset:0;background:#0b0b0c"></div>
<div style="position:absolute;top:210px;left:0;right:0;text-align:center">
 <span style="display:inline-block;border:3px solid #ff4a2b;color:#ff4a2b;border-radius:40px;padding:10px 34px;font-size:34px;font-weight:800;letter-spacing:1px">● 청문회 현장</span>
 <div style="margin-top:44px;font-size:68px;font-weight:400;line-height:1.25">중국에 칩이 샜나,</div>
 <div style="font-size:84px;font-weight:900;line-height:1.25">젠슨 황의 대답은?</div>
 <div style="margin-top:28px;font-size:32px;color:#a9a9b0;font-weight:500">미국 상원 은행위원회 · 12월 3일(현지)</div>
</div>
<div style="position:absolute;top:1720px;left:0;right:0;text-align:center;font-size:28px;color:#77777f">영상 = 미국 상원 공식 중계 · 번역 = EDIT H</div>
<div style="position:absolute;top:1780px;left:0;right:0;text-align:center;font-size:34px;font-weight:900;letter-spacing:1px">EDIT H<span style="color:#ff4a2b">.</span></div>`;
const sub=(who,txt)=>`<div style="position:absolute;top:1300px;left:60px;right:60px;text-align:center">
 <div style="font-size:30px;color:#ffcf3f;font-weight:700;margin-bottom:16px">${who}</div>
 <div style="font-size:52px;font-weight:800;line-height:1.38">${txt}</div></div>`;
const end=`<div style="position:absolute;inset:0;background:#0b0b0c"></div>
<div style="position:absolute;top:640px;left:80px;right:80px;text-align:center">
 <div style="font-size:40px;color:#ff4a2b;font-weight:800">그리고</div>
 <div style="margin-top:30px;font-size:62px;font-weight:900;line-height:1.35">엔비디아는<br>분기보고서 제출도<br>미뤘어요</div>
 <div style="margin-top:40px;font-size:34px;color:#a9a9b0;line-height:1.5">'재무보고에 중대한 결함'이 이유예요</div>
 <div style="margin-top:120px;font-size:58px;font-weight:900">EDIT H<span style="color:#ff4a2b">.</span></div>
 <div style="margin-top:18px;font-size:36px;color:#d8d8de">바쁜 아침, 꼭 알아야 할 10가지 — 프로필 링크</div>
</div>`;
const subs=JSON.parse(require('fs').readFileSync('subs.json','utf8'));
(async()=>{
 const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
 const shot=async(html,file,transparent)=>{await p.setContent(`<html><head><style>${css}</style></head><body style="background:transparent;position:relative">${html}</body></html>`);await p.evaluate(()=>document.fonts.ready);await p.screenshot({path:file,omitBackground:!!transparent});};
 await shot(base,'base.png');await shot(end,'end.png');
 for(const [i,s] of subs.entries()) await shot(sub(s.who,s.txt),`sub${i}.png`,true);
 await b.close();})();
