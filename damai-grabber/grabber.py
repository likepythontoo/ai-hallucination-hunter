#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大麦半自动抢票辅助工具（个人自用版，DrissionPage 实现）

流程：
  1. 打开真实 Chrome（持久化登录态），访问演出详情页
  2. 未登录则停下，等你手动登录（一次性）
  3. 开售前自动等待，开售前 3 秒刷新页面
  4. 开售瞬间自动：点"立即购买" -> 确认弹窗 -> 选观演人 -> 提交订单
  5. 停在支付页，响铃提醒你扫码支付（支付永远由人工完成）

合规边界：不逆向接口、不绕过验证、不伪造指纹、不自动支付。
浏览器是真实 Chrome + 你的真实登录态，支付环节由人工闭环。
"""
import json
import sys
import time
import winsound
from datetime import datetime, timedelta
from pathlib import Path

from DrissionPage import ChromiumPage, ChromiumOptions

CONFIG_PATH = Path(__file__).with_name("config.json")
LOG_DIR = Path(__file__).with_name("logs")
LOG_FILE = LOG_DIR / "grabber.log"
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
POLL_INTERVAL = 0.15  # 开售轮询间隔（秒）


def log(msg: str) -> None:
    line = f"[{datetime.now():%H:%M:%S.%f}] {msg}"
    print(line, flush=True)
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

BUY_TEXTS = ["立即购买", "立即预订", "立即预约", "立即抢购"]
CONFIRM_TEXTS = ["确认购买", "确认订单", "确认", "确定"]
SUBMIT_TEXTS = ["提交订单", "提交", "确认订单"]


def alert(msg: str) -> None:
    log("!! " + msg)
    try:
        winsound.Beep(1200, 500)
        winsound.Beep(1600, 500)
        winsound.Beep(2000, 800)
    except Exception:
        pass


def load_config(path: Path | None = None) -> dict:
    path = path or CONFIG_PATH
    if not path.exists():
        example = Path(__file__).with_name("config.example.json")
        raise SystemExit(
            f"找不到 {path.name}。请复制 config.example.json 为 config.json 并填写。\n模板：{example}"
        )
    cfg = json.loads(path.read_text(encoding="utf-8"))
    for key in ("show_url", "sale_time", "quantity"):
        if key not in cfg:
            raise SystemExit(f"config.json 缺少必填项：{key}")
    cfg["sale_dt"] = datetime.strptime(cfg["sale_time"], "%Y-%m-%d %H:%M:%S")
    cfg.setdefault("session", None)
    cfg.setdefault("tier", None)
    cfg.setdefault("viewers", [])
    cfg.setdefault("browser_profile", str(Path(__file__).parent / "chrome-profile"))
    cfg.setdefault("stop_before_payment", True)
    return cfg


SELFTEST = False


def wait_enter(prompt: str) -> bool:
    if SELFTEST:
        log(f"[selftest] {prompt} -> 自动继续")
        return True
    log(prompt)
    try:
        input(">>> 处理完成后按回车继续，输入 q 放弃：")
        return True
    except EOFError:
        return False


def find_ele(page, locator: str, timeout: float = 0.3):
    """安全查找元素：找不到返回 None，不抛异常。"""
    try:
        return page.ele(locator, timeout=timeout)
    except Exception:
        return None


class MockPage:
    """内存模拟大麦页面流（selftest 用，不需要浏览器/网络）。

    状态机：detail(按钮倒计时禁用) -> dialog(购买弹窗) -> order(订单页) -> pay(支付页)
    行为对齐 mock_damai.py 的模拟页。
    """

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.url = cfg["show_url"]
        self.state = "detail"
        self.qty = 1
        self._sale_passed = False

    def get(self, url: str):
        self.url = url
        self.state = "detail"
        self.qty = 1
        if datetime.now() >= self.cfg["sale_dt"]:
            self._sale_passed = True

    def refresh(self):
        # 模拟页面刷新：重新评估按钮是否已解禁
        if datetime.now() >= self.cfg["sale_dt"]:
            self._sale_passed = True

    def _body_text(self):
        if self.state == "detail":
            return "某歌手2026巡回演唱会\n12月25日 周五 19:30\n380 680 1280 1880"
        if self.state == "dialog":
            return f"场次：{self.cfg.get('session') or '12月25日 周五 19:30'}\n价格：{self.cfg.get('tier') or '1280'} 内场\n数量：1"
        if self.state == "order":
            names = "\n".join(self.cfg.get("viewers") or [])
            return f"场次：12月25日 周五 19:30 ｜ 价格：1280 内场\n数量：{self.qty}\n{self.cfg.get('viewers') or ''}"
        if self.state == "pay":
            return "订单提交成功\n订单金额：¥2560.00（2 张 x ¥1280）\n请使用支付宝扫码支付"
        return ""

    def run_js(self, script: str):
        return self._body_text()

    def ele(self, locator: str, timeout: float = 0.3):
        kind, _, text = locator.partition(":")
        if self.state == "detail":
            if kind == "text" and text in BUY_TEXTS:
                return MockElement(self, "buy")
            return None
        if self.state == "dialog":
            if kind == "text" and text in CONFIRM_TEXTS:
                return MockElement(self, "confirm")
            return None
        if self.state == "order":
            if kind == "css" and text == "#plus":
                return MockElement(self, "plus")
            if kind == "text" and text in SUBMIT_TEXTS:
                return MockElement(self, "submit")
            if kind == "text" and text in (self.cfg.get("viewers") or []):
                return MockElement(self, "viewer")
            return None
        return None

    def get_screenshot(self, path: str):
        pass


class MockElement:
    def __init__(self, page: MockPage, kind: str):
        self.page = page
        self.kind = kind

    @property
    def attr(self):
        page = self.page

        class _A:
            def __init__(self, page, kind):
                self.page = page
                self.kind = kind

            def __call__(self, name):
                # 购买按钮在开售前禁用，开售时刻自动解禁（对齐真实页面的 JS 定时行为）
                if self.kind == "buy":
                    return "true" if page.state == "detail" and datetime.now() < page.cfg["sale_dt"] else None
                return None

        return _A(page, self.kind)

    def click(self):
        p = self.page
        if self.kind == "buy":
            if datetime.now() >= p.cfg["sale_dt"]:
                p.state = "dialog"
        elif self.kind == "confirm":
            p.state = "order"
        elif self.kind == "plus":
            p.qty += 1
        elif self.kind == "viewer":
            pass
        elif self.kind == "submit":
            p.state = "pay"


class Grabber:
    def __init__(self, cfg: dict, selftest: bool = False):
        self.cfg = cfg
        self.selftest = selftest
        if selftest:
            self.page = MockPage(cfg)
            return
        co = ChromiumOptions()
        co.set_browser_path(CHROME_PATH)
        co.set_user_data_path(cfg["browser_profile"])
        co.set_local_port(9222)
        co.set_timeouts(base=2)
        self.page = ChromiumPage(co)

    # ---------- 主流程 ----------
    def run(self):
        LOG_DIR.mkdir(exist_ok=True)
        try:
            self.step_open_and_login()
            self.step_wait_sale()
            self.step_buy()
            self.step_order()
            self.step_payment_hold()
            log("流程结束：订单已提交，请在浏览器中完成支付。")
        except Exception as e:
            self.screenshot("error")
            alert(f"流程中断：{e}")
            log("浏览器保持打开，可人工接管；按回车退出脚本。")
            try:
                input(">>> 按回车退出：")
            except EOFError:
                pass
        finally:
            log("脚本退出，浏览器保留打开状态供你操作。")

    # ---------- 步骤 ----------
    def step_open_and_login(self):
        cfg = self.cfg
        log(f"打开演出页：{cfg['show_url']}")
        self.page.get(cfg["show_url"])
        time.sleep(2)
        if "passport" in self.page.url or "login" in self.page.url:
            alert("未登录：请在浏览器中手动登录大麦（滑块验证需要真实拖动）")
            if not wait_enter("登录完成后按回车继续"):
                raise RuntimeError("用户放弃登录")
            self.page.get(cfg["show_url"])
            time.sleep(2)
        log("登录状态正常")

    def step_wait_sale(self):
        cfg = self.cfg
        sale = cfg["sale_dt"]
        now = datetime.now()
        if now >= sale:
            log("已到开售时间，直接进入抢票流程")
            return
        wait_s = (sale - now).total_seconds()
        log(f"距开售 {wait_s:.0f} 秒，页面保持打开，脚本后台等待…")
        while datetime.now() < sale - timedelta(seconds=3):
            time.sleep(0.5)
        try:
            self.page.refresh()
            log("开售前已刷新页面")
        except Exception as e:
            log(f"刷新失败（{e}），继续等待按钮状态变化")

    def step_buy(self):
        cfg = self.cfg
        deadline = cfg["sale_dt"] + timedelta(seconds=60)
        log("开始轮询购买按钮…")
        clicked = False
        while datetime.now() < deadline:
            for text in BUY_TEXTS:
                btn = find_ele(self.page, f"text:{text}", timeout=0.2)
                if btn is None:
                    continue
                if btn.attr("disabled") is None:
                    log(f"找到可用按钮「{text}」，点击！")
                    btn.click()
                    clicked = True
                    break
            if clicked:
                break
            time.sleep(POLL_INTERVAL)
        if not clicked:
            raise RuntimeError("60 秒内未等到可用的购买按钮，请人工接管")
        time.sleep(1.5)
        # 核对弹窗内容
        if cfg["session"] or cfg["tier"]:
            self._verify_dialog(cfg)
        for text in CONFIRM_TEXTS:
            btn = find_ele(self.page, f"text:{text}", timeout=0.5)
            if btn is not None:
                log(f"点击弹窗按钮：{text}")
                btn.click()
                break
        time.sleep(2)
        log("已进入订单页")

    def _verify_dialog(self, cfg):
        try:
            body = self.page.run_js("return document.body.innerText")
        except Exception:
            return
        if cfg["session"] and cfg["session"] not in body:
            alert(f"弹窗场次与配置不符：期望「{cfg['session']}」，请人工核对！")
        if cfg["tier"] and cfg["tier"] not in body:
            alert(f"弹窗价格档与配置不符：期望「{cfg['tier']}」，请人工核对！")

    def step_order(self):
        cfg = self.cfg
        page = self.page
        # 数量
        if cfg["quantity"] > 1:
            plus = None
            for loc in ("css:#plus", "text:+"):
                plus = find_ele(page, loc, timeout=0.3)
                if plus is not None:
                    break
            if plus is not None:
                for _ in range(cfg["quantity"] - 1):
                    try:
                        plus.click()
                        time.sleep(0.2)
                    except Exception:
                        break
                log(f"数量已调到 {cfg['quantity']}")
            else:
                alert("未找到数量加号按钮，请人工调整数量！")
        # 观演人
        for viewer in cfg["viewers"]:
            card = find_ele(page, f"text:{viewer}", timeout=0.5)
            if card is not None:
                try:
                    card.click()
                    log(f"已选观演人：{viewer}")
                    time.sleep(0.3)
                except Exception:
                    alert(f"观演人「{viewer}」点击失败，请人工选择！")
            else:
                alert(f"未找到观演人「{viewer}」，请人工选择！")
        # 提交订单
        for text in SUBMIT_TEXTS:
            btn = find_ele(page, f"text:{text}", timeout=0.5)
            if btn is not None:
                log(f"点击：{text}")
                btn.click()
                time.sleep(2)
                return
        raise RuntimeError("未找到提交订单按钮，请人工接管")

    def step_payment_hold(self):
        cfg = self.cfg
        deadline = datetime.now() + timedelta(seconds=30)
        paid_page = False
        while datetime.now() < deadline:
            try:
                body = self.page.run_js("return document.body.innerText")
            except Exception:
                body = ""
            if any(k in body for k in ("扫码支付", "收银台", "支付宝", "微信支付", "支付金额")):
                paid_page = True
                break
            time.sleep(0.5)
        if cfg.get("stop_before_payment", True):
            alert("已到支付页！请立即在浏览器中扫码/确认支付！脚本不再自动操作。")
            wait_enter("支付完成后按回车结束脚本")
        elif paid_page:
            log("配置为不停留支付页，已跳过")

    # ---------- 工具 ----------
    def screenshot(self, tag: str):
        try:
            path = LOG_DIR / f"{tag}_{datetime.now():%Y%m%d_%H%M%S}.png"
            self.page.get_screenshot(str(path))
            log(f"截图已保存：{path}")
        except Exception as e:
            log(f"截图失败：{e}")


def main():
    global SELFTEST
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    selftest = "--selftest" in sys.argv
    SELFTEST = selftest
    cfg_path = Path(args[0]) if args else None
    cfg = load_config(cfg_path)
    log("=" * 56)
    log("大麦半自动抢票工具启动" + ("（selftest 模式）" if selftest else ""))
    log(f"演出页：{cfg['show_url']}")
    log(f"开售时间：{cfg['sale_time']}")
    log(f"票数：{cfg['quantity']}  观演人：{cfg.get('viewers') or '（人工选择）'}")
    log("=" * 56)
    Grabber(cfg, selftest=selftest).run()


if __name__ == "__main__":
    main()
