#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大麦流程模拟页（仅用于测试 grabber.py，勿用于真实抢票）
模拟：详情页(倒计时按钮) -> 购买弹窗 -> 订单页(数量/观演人) -> 支付页
启动：python mock_damai.py   然后访问 http://127.0.0.1:8765/detail.html?sale_in=8
sale_in=N 表示页面加载 N 秒后按钮启用（模拟开售）
"""
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

SALE_DEMO_TEXT = "即将开售 倒计时"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/detail.html":
            qs = parse_qs(parsed.query)
            sale_in = int(qs.get("sale_in", ["8"])[0])
            html = DETAIL_PAGE.replace("__SALE_TEXT__", "即将开售")
            self._send(html)
        elif parsed.path == "/order.html":
            self._send(ORDER_PAGE)
        elif parsed.path == "/pay.html":
            self._send(PAY_PAGE)
        else:
            self._send("<h1>mock damai</h1><p><a href='/detail.html?sale_in=8'>detail</a></p>")

    def _send(self, body: str):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


DETAIL_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>演唱会详情（模拟）</title></head>
<body>
<h1>某歌手2026巡回演唱会</h1>
<div class="sessions">
  <button class="session-tab">12月24日 周四 19:30</button>
  <button class="session-tab selected">12月25日 周五 19:30</button>
  <button class="session-tab">12月26日 周六 19:30</button>
</div>
<div class="tiers">
  <div class="tier">380 看台</div>
  <div class="tier">680 看台</div>
  <div class="tier">1280 内场</div>
  <div class="tier">1880 VIP</div>
</div>
<button id="buy-btn" disabled>__SALE_TEXT__</button>
<script>
  const btn = document.getElementById('buy-btn');
  const params = new URLSearchParams(location.search);
  const saleIn = parseInt(params.get('sale_in') || '8', 10);
  setTimeout(() => {
    btn.disabled = false;
    btn.textContent = '立即购买';
  }, saleIn * 1000);
  btn.addEventListener('click', () => {
    if (btn.disabled) return;
    document.body.insertAdjacentHTML('beforeend',
      `<div id="dlg" style="position:fixed;top:0;left:0;background:#fff;border:2px solid red;padding:16px">
        <p>场次：12月25日 周五 19:30</p>
        <p>价格：1280 内场</p>
        <p>数量：1</p>
        <button id="dlg-ok">确认购买</button>
      </div>`);
    document.getElementById('dlg-ok').addEventListener('click', () => {
        location.href = '/order.html';
      });
  });
</script>
</body></html>"""


ORDER_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>确认订单（模拟）</title></head>
<body>
<h1>确认订单</h1>
<div>场次：12月25日 周五 19:30 ｜ 价格：1280 内场</div>
<div class="qty">
  <button id="minus">-</button>
  <span id="qty-num">1</span>
  <button id="plus" aria-label="+">+</button>
</div>
<div class="viewers">
  <div class="viewer-card">我的名字</div>
  <div class="viewer-card">朋友的名字</div>
  <div class="viewer-card">另一个观演人</div>
</div>
<button id="submit">提交订单</button>
<script>
  const num = document.getElementById('qty-num');
  document.getElementById('plus').addEventListener('click', () => {
    num.textContent = String(parseInt(num.textContent, 10) + 1);
  });
  document.querySelectorAll('.viewer-card').forEach(c => {
    c.addEventListener('click', () => c.classList.add('selected'));
  });
  document.getElementById('submit').addEventListener('click', () => {
    location.href = '/pay.html';
  });
</script>
</body></html>"""


PAY_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>支付（模拟）</title></head>
<body>
<h1>订单提交成功</h1>
<p>订单金额：¥2560.00（2 张 x ¥1280）</p>
<h2>请使用支付宝扫码支付</h2>
<div style="width:180px;height:180px;background:#eee">[二维码]</div>
<p>支付完成后请在大麦 App 内查看订单状态</p>
</body></html>"""


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"mock damai serving on http://127.0.0.1:{port}/detail.html?sale_in=8")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
