# 大麦半自动抢票工具（个人自用）

在你手动完成登录、选好场次和票档之后，程序在开售时刻自动帮你点掉
"选票 → 确认 → 选观演人 → 提交订单"这串动作，然后停在支付页等你扫码支付。

## 为什么只做半自动

- 大麦（阿里系）风控极强：滑块验证、接口加密、设备指纹、IP 信誉、行为分析。
- 全自动方案需要逆向加密接口，成本高、易失效、且违反用户协议，有封号风险。
- 抢票的胜负手在服务端排队，客户端省下的零点几秒意义有限。
- 半自动方案不碰任何风控红线，只消除"开售瞬间手忙脚乱点错"的人为失误。

## 使用步骤

1. **一次性准备**（在浏览器里手动完成）：
   - 登录大麦，录入观演人实名信息，绑定支付方式
   - 确认目标演出的详情页 URL（形如 `https://detail.damai.cn/item.htm?id=xxx`）
   - 记下开售时间、场次文本、价格档文本
2. 复制 `config.example.json` 为 `config.json`，填入上面信息
3. 运行：`python grabber.py`
4. 程序自动打开 Chrome → 等待开售 → 自动选票下单 → 响铃提醒你支付
5. 支付永远由你人工完成

## 配置项

| 字段 | 必填 | 说明 |
|---|---|---|
| `show_url` | 是 | 演出详情页 URL |
| `sale_time` | 是 | 开售时间 `YYYY-MM-DD HH:MM:SS` |
| `quantity` | 是 | 购买张数 |
| `session` | 否 | 场次文本，用于核对（如 `12月25日 周五 19:30`） |
| `tier` | 否 | 价格档文本，用于核对（如 `1280`） |
| `viewers` | 否 | 观演人姓名列表，程序自动勾选；留空则人工选 |
| `browser_profile` | 否 | Chrome 登录态目录，默认 `./chrome-profile` |
| `stop_before_payment` | 否 | 是否停在支付页等人工支付，默认 true |

## 运行环境

- Windows + 真实 Chrome（`C:\Program Files\Google\Chrome\Application\chrome.exe`）
- Python 3.10+，依赖 DrissionPage（`python -m pip install DrissionPage`，本机装到了 `D:\DSH\pylibs`，运行时加 `PYTHONPATH=D:\DSH\pylibs`）

## 自测

逻辑自测（不需要浏览器和联网，内存模拟页面流）：

```powershell
# 1. 复制配置并把 sale_time 改成 10 秒后
python grabber.py test-config.json --selftest
```

会完整跑通：等待开售 → 点击购买 → 确认弹窗 → 调数量 → 选观演人 → 提交订单 → 检测支付页 → 响铃。

浏览器级自测（可选，需要本机能跑起 Chrome）：

```powershell
python mock_damai.py 8765          # 启动模拟页（8 秒后按钮启用，模拟开售）
python grabber.py test-config.json # show_url 指向 http://127.0.0.1:8765/detail.html?sale_in=5
```

## 合规边界（写在这里，别越线）

- 只给自己抢，不倒卖、不批量注册、不多账号牟利
- 不逆向接口、不绕过滑块、不伪造设备指纹
- 支付环节永远人工闭环
