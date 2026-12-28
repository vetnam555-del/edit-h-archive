/* 신청 버튼을 누른 때를 우리 사이트 서버의 시계로 적는다(2026-12-28~). 첫 화면·구독 페이지·수신 거부 페이지에서 쓴다.
 * 기기 시계는 틀릴 수 있고 접수처 알림에는 분까지만 적혀서, 해지하고 곧바로 다시 구독하면 어느 쪽이 나중인지 알 수 없었다(automation/sync_subscribers.py 의 _order).
 * 페이지를 열 때 사이트가 응답에 적어 주는 지금 시각(Date)을 읽어 두고, 누를 때는 그 뒤로 흐른 시간만 더한다. 신청은 기다리지 않고 바로 나간다.
 * 누를 때까지 못 쟀거나 잰 값을 못 쓰게 됐으면 그때 다시 잰다. 이때만 길어야 2초 기다리고, 그래도 못 재거나 화면을 떠나면 빈 값으로 보낸다.
 * Date 는 초 단위라 한 번 읽으면 폭이 1초가 넘는다. 0.25초씩 띄워 네 번 읽고 겹치는 폭만 남긴다(보통 0.5초 남짓).
 * 값은 '이보다 이르지 않다/이보다 늦지 않다'. 폭이 뒤집히거나 1분 넘게 벌어지면 못 쓰는 값이다. 브라우저에는 아무것도 저장하지 않는다.
 * 더 잘게 적히는 x-timer 는 쓰지 않는다. 소수점 아래가 0.5 이상이면 초 자리가 1초 크게 적힌다(2026-12-28 에 150번 가운데 71번).
 */
(function (root) {
  // 서버 시각에서 기기 시각을 뺀 값이 들 수 있는 폭. 두 시계로 따로 잰다 — performance.now 는 기기가 잠든 사이 멈추고, Date.now 는 기기 시각을 다시 맞추면 튄다. 크게 어긋나면 못 쓰는 값이 된다
  var low, high, wait;   // wait: 다시 재는 동안 멈춰 둔 신청
  function clear() { low = [-Infinity, -Infinity]; high = [Infinity, Infinity]; }
  function now() { return [performance.now(), Date.now()]; }
  function ask() {
    var sent = now();
    fetch('manifest.json', { method: 'HEAD', cache: 'no-store', referrerPolicy: 'no-referrer' }).then(function (r) {
      var got = now(), date = Date.parse(r.headers.get('date'));
      for (var i = 0; date && i < 2; i++) {
        low[i] = Math.max(low[i], date - got[i]);
        high[i] = Math.min(high[i], date + 1000 - sent[i]);
      }
      if (date && wait) wait();
    }).catch(function () {});
  }
  function measure() { for (var i = 0; i < 4; i++) setTimeout(ask, i * 250); }   // 앞 답을 기다렸다 물으면, 답이 0.75초 걸릴 때 네 번 다 같은 자리를 읽는다
  clear();
  measure();
  document.addEventListener('visibilitychange', function () { if (!document.hidden) measure(); else if (wait) wait(); });   // 휴대폰이 잠들었다 깨면 다시 잰다. 기다리는 신청은 화면을 떠나는 순간 보낸다(뒤로 간 화면은 멈춘다)
  document.addEventListener('focusin', function () { if (low[0] === -Infinity) measure(); });   // 처음에 못 쟀으면 이메일 칸을 누를 때 한 번 더
  function write(t) {
    var iso = function (ms) { return new Date(ms).toISOString(); };   // 시계를 0.1초까지 뭉개는 브라우저가 있어 앞뒤로 그만큼 넉넉히 적는다
    var from = Math.min(t[0] + low[0], t[1] + low[1]) - 100, to = Math.max(t[0] + high[0], t[1] + high[1]) + 100;
    return from < to && to - from < 60000 ? iso(from) + '/' + iso(to) : '';
  }
  // 신청 버튼을 누르면 부른다. 누른 때를 적어 send 에 넘긴다. send 는 꼭 한 번 불린다
  root.EdithClock = function (send) {
    var t = now(), text = write(t);
    if (text) return send(text);
    wait = function () { wait = null; send(write(t)); };
    clear();
    measure();
    setTimeout(function () { if (wait) wait(); }, 2000);
  };
})(window);
