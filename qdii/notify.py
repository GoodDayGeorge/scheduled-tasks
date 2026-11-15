"""推送通道：企业微信群机器人 / PushPlus。

配置优先级：环境变量 > config/notify.env
  WECOM_WEBHOOK   企业微信群机器人 webhook
  PUSHPLUS_TOKEN  pushplus 令牌

两者都没配时只打印到终端，不影响采集。
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(ROOT, "config", "notify.env")


def _load_env_file():
    """读 config/notify.env（KEY=VALUE 每行一条），不覆盖已有环境变量。"""
    if not os.path.exists(ENV_FILE):
        return
    try:
        with open(ENV_FILE, encoding="utf-8-sig") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and not os.environ.get(k):
                    os.environ[k] = v
    except OSError:
        pass


_load_env_file()


def configured() -> str | None:
    if os.environ.get("WECOM_WEBHOOK"):
        return "wecom"
    if os.environ.get("PUSHPLUS_TOKEN"):
        return "pushplus"
    return None


def _wecom(text: str) -> bool:
    url = os.environ["WECOM_WEBHOOK"]
    body = json.dumps({"msgtype": "markdown", "markdown": {"content": text}}).encode()
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        ok = b'"errcode":0' in r.read()
    return ok


def _pushplus(title: str, text: str) -> bool:
    """PushPlus 的 html 模板是按网页渲染的：传 HTML 才有加粗/缩进，
    传 `**加粗**` 会原样显示星号。

    配了 PUSHPLUS_TOPIC（群组编码）就发到群组（一对多），否则只发给自己。
    """
    params = {"token": os.environ["PUSHPLUS_TOKEN"], "title": title,
              "content": text, "template": "html"}
    topic = (os.environ.get("PUSHPLUS_TOPIC") or "").strip()
    if topic:
        params["topic"] = topic
    body = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request("https://www.pushplus.plus/send", data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", "replace")
    try:
        j = json.loads(raw)
    except ValueError:
        print(f"[pushplus 返回异常] {raw[:200]}")
        return False
    if j.get("code") == 200:
        return True
    # 常见：999 发送内容过大（>2 万字）、903 token 错误、905 群组不存在
    print(f"[pushplus 失败] code={j.get('code')} "
          f"{j.get('msg') or j.get('data') or ''}")
    return False


def target() -> str:
    """当前会推到哪儿，打印用。"""
    ch = configured()
    if ch == "wecom":
        return "企业微信机器人"
    if ch == "pushplus":
        topic = (os.environ.get("PUSHPLUS_TOPIC") or "").strip()
        return f"pushplus 群组 {topic}" if topic else "pushplus 仅自己"
    return "未配置"


def send(text: str, title: str = "QDII 采集告警", html: str | None = None) -> bool:
    """企业微信走 Markdown，PushPlus 走 HTML（没给 html 就把纯文本换行转 <br>）。"""
    ch = configured()
    if ch is None:
        print("[未配置推送通道，仅打印]")
        return False
    try:
        if ch == "wecom":
            ok = _wecom(text)
        else:
            ok = _pushplus(title, html or text.replace("\n", "<br>"))
        print(f"[推送 {target()}] {'成功' if ok else '失败'}")
        return ok
    except Exception as e:
        print(f"[推送 {target()} 失败] {type(e).__name__}: {e}")
        return False
