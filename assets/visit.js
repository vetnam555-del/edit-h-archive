/* 구독 길 방문 수(2026-12-23 운영자 '구독 페이지 고치기') — 첫 화면(index.html)·구독 페이지(subscribe.html)에서만 쓴다.
 * <meta name="visit-counter" content="사이트코드"> 가 비어 있으면 아무 데도 요청하지 않는다. 켜고 끄기는 automation/visit_counter.py.
 * 세는 것은 셋뿐: visit(들어옴, 들어온 길별) → start(이메일 칸을 누름) → done(신청 접수). 이메일·이름은 보내지 않는다.
 * GoatCounter 의 /count 를 그림처럼 한 번 부르는 방식이라 바깥 스크립트를 싣지 않는다(쿠키 없음).
 */
(function (root) {
  // 들어온 길(ref)을 정해진 몇 가지로 — 주소에 누가 무엇을 적어도 이 이름만 나간다
  function channel(ref) {
    ref = String(ref || '').toLowerCase();
    if (/littly/.test(ref)) return 'littly';
    if (/^ig/.test(ref)) return 'ig';
    if (/^letter/.test(ref)) return 'letter';
    if (/^share/.test(ref)) return 'share';
    if (/^(gift|calc|quiz)/.test(ref)) return 'gift';
    if (/^(search|threads|web|direct)/.test(ref)) return ref.match(/^(search|threads|web|direct)/)[1];
    return 'etc';
  }

  // 이전 페이지 주소로 들어온 길을 짐작한다(?ref= 가 없을 때)
  function guess(referrer, fallback) {
    if (/instagram\.com/.test(referrer)) return 'ig';
    if (/\/\/(?:[a-z0-9-]+\.)*litt\.ly(?:[\/:]|$)/.test(referrer)) return 'littly';
    if (/\/\/(?:[a-z0-9-]+\.)*(?:google|naver|bing|daum)\./.test(referrer)) return 'search';
    if (referrer.indexOf('edit-h-archive') >= 0) return 'web';
    return fallback;
  }

  function counter(page, ref) {
    var meta = document.querySelector('meta[name="visit-counter"]'), code = ((meta && meta.content) || '').trim(), seen = {};
    var on = /^[a-z0-9-]{2,50}$/.test(code) && location.hostname === 'vetnam555-del.github.io' && !navigator.webdriver;
    var note = document.getElementById('visitNote');
    if (note && code) note.hidden = false;
    return function (step) {
      if (!on || seen[step]) return;
      seen[step] = true;
      new Image().src = 'https://' + code + '.goatcounter.com/count?p=' +
        encodeURIComponent('/' + page + '/' + step + (step === 'visit' ? '/' + channel(ref) : '')) + '&rnd=' + Math.random().toString(36).slice(2);
    };
  }

  var api = { channel: channel, guess: guess, counter: counter };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.EdithVisit = api;
})(typeof window !== 'undefined' ? window : this);
