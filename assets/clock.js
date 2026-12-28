/* 신청 버튼을 누른 때를 우리 사이트 서버의 시계로 적는다(2026-12-28~). 첫 화면·구독 페이지·수신 거부 페이지에서 쓴다.
 * 기기 시계는 틀릴 수 있고 접수처 알림에는 분까지만 적혀서, 해지하고 곧바로 다시 구독하면 어느 쪽이 나중인지 알 수 없었다(automation/sync_subscribers.py 의 _order).
 * 페이지를 열 때 사이트가 응답에 적어 주는 지금 시각(Date, 초 단위)을 한 번 읽어 두고, 누를 때는 그 뒤로 흐른 시간만 더한다. 신청은 기다리지 않고 바로 나간다.
 * 값은 '이보다 이르지 않다/이보다 늦지 않다'. 아직 못 읽었거나 실패하면 빈 값이고, 신청은 그대로 간다. 브라우저에는 아무것도 저장하지 않는다.
 */
(function (root) {
  var date, asked, got;
  // 흐른 시간은 두 시계로 잰다 — performance.now 는 기기가 잠든 사이 멈추고, Date.now 는 기기 시각을 다시 맞추면 튄다. 어긋나면 폭이 넓어져 반영 스크립트가 쓰지 않는다
  function now() { return [performance.now(), Date.now()]; }
  try {
    asked = now();
    fetch('manifest.json', { method: 'HEAD', cache: 'no-store', referrerPolicy: 'no-referrer' })
      .then(function (r) { got = now(); date = Date.parse(r.headers.get('date')); }).catch(function () {});
  } catch (e) {}
  root.EdithClock = function () {
    if (!date) return '';
    var t = now(), iso = function (ms) { return new Date(ms).toISOString(); };
    try {
      // 글자로 적으면 1000분의 1초 아래가 버려지니 늦은 쪽은 올려서 적는다
      return iso(date + Math.min(t[0] - got[0], t[1] - got[1])) + '/' + iso(Math.ceil(date + 1000 + Math.max(t[0] - asked[0], t[1] - asked[1])));
    } catch (e) { return ''; }
  };
})(window);
