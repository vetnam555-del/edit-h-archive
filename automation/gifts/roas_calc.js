/* 광고비 손익 계산기(구독 선물 2027 마케터 판, 2026-12-23 운영자 '구독 페이지 고치기').
 * edith/gift_v2.py 가 이 파일을 선물 페이지에 그대로 넣고, selftest(t_roas_calc)가 node 로 손계산 사례와 맞춰 본다.
 * 바깥 사실은 쓰지 않는다 — 넣은 숫자로만 셈한다. 부가세율 10%(부가가치세법 제30조)만 고정값.
 * 가정: 일반과세자, 판매가·원가·배송비는 모두 부가세 포함 금액. 면세 상품·간이과세자·반품은 셈에 넣지 않는다(화면에 그렇게 적는다).
 *   left  = 결제액 - 원가 - 배송·포장비 - 결제액 × 수수료율      주문 한 건에서 광고 전에 남는 돈(부가세 포함)
 *   maxAd = left ÷ 1.1 (보고서 광고비가 부가세 별도) 또는 left (포함)  주문 한 건에 쓸 수 있는 광고비
 *   be    = 결제액 ÷ maxAd × 100                              본전 ROAS(%)
 */
(function (root) {
  var VAT = 1.1;

  function plan(s) {
    var pay = s.price * (1 - (s.coupon || 0) / 100);
    var fee = pay * (s.fee || 0) / 100;
    var left = pay - (s.cost || 0) - (s.ship || 0) - fee;
    var maxAd = left / (s.adVat === 'in' ? 1 : VAT);
    return { pay: pay, fee: fee, left: left, maxAd: maxAd > 0 ? maxAd : 0, be: maxAd > 0 && pay > 0 ? pay / maxAd * 100 : null };
  }

  // 이번 달 광고비(spend, 보고서 금액)와 보고서 ROAS(%)로 본 손익 — 부가세를 뺀 돈
  function month(s, spend, roas) {
    var p = plan(s);
    if (!(p.pay > 0)) return null;
    var sales = spend * roas / 100, orders = sales / p.pay;
    return { sales: sales, orders: orders, profit: (orders * p.left - spend * (s.adVat === 'in' ? 1 : VAT)) / VAT };
  }

  function coupons(s, list) {
    return list.map(function (c) {
      var x = {}; for (var k in s) x[k] = s[k];
      x.coupon = c;
      var p = plan(x);
      return { coupon: c, be: p.be, maxAd: p.maxAd };
    });
  }

  var api = { plan: plan, month: month, coupons: coupons };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.RoasCalc = api;
})(typeof window !== 'undefined' ? window : this);
