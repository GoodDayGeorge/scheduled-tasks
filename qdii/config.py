"""渠道与平台配置：加载 config/*.csv 并自检。

维护方式见 config/README.md。
"""
from __future__ import annotations

import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONFIG_DIR = os.path.join(ROOT, "config")

def load_platforms():
    path = os.path.join(CONFIG_DIR, "platforms.csv")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                cid = (row.get("id") or "").strip()
                if cid:
                    out[cid] = (row.get("name") or cid).strip()
    return out or {"direct": "直销", "agency": "代销"}

def load_platform_types():
    """渠道类型：直销 / 代销。决定某个份额「代销额度」该不该显示。"""
    path = os.path.join(CONFIG_DIR, "platforms.csv")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                cid = (row.get("id") or "").strip()
                if cid:
                    out[cid] = (row.get("type") or "").strip() or (
                        "直销" if cid == "direct" else "代销")
    return out or {"direct": "直销", "agency": "代销"}

def load_channel_rows():
    """code -> [(channel, state, note)]"""
    path = os.path.join(CONFIG_DIR, "channels.csv")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                code = (row.get("code") or "").strip()
                ch = (row.get("channel") or "").strip()
                if not code or not ch:
                    continue
                out.setdefault(code, []).append(
                    (ch, (row.get("state") or "在售").strip(), (row.get("note") or "").strip()))
    return out

PLATFORMS = load_platforms()

PLATFORM_TYPES = load_platform_types()

CHANNEL_ROWS = load_channel_rows()

