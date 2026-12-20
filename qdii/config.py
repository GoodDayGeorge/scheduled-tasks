"""渠道、平台与数据源配置：加载 config/*.csv / config/sources.env 并自检。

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


DEFAULT_LIMIT_SOURCES = ("eastmoney", "eid")


def _load_sources_env():
    """读 config/sources.env 的 LIMIT_SOURCES（KEY=VALUE），返回原始值。"""
    path = os.path.join(CONFIG_DIR, "sources.env")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == "LIMIT_SOURCES":
                    return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def load_limit_sources():
    """限额公告来源顺序：环境变量 LIMIT_SOURCES > config/sources.env > 默认。

    返回小写来源名列表；未知来源由 sources.fetch_limit 记录为失败项。
    """
    raw = (os.environ.get("LIMIT_SOURCES") or "").strip()
    if not raw:
        raw = _load_sources_env()
    names = [s.strip().lower() for s in raw.split(",") if s.strip()]
    return names or list(DEFAULT_LIMIT_SOURCES)


PLATFORMS = load_platforms()

PLATFORM_TYPES = load_platform_types()

CHANNEL_ROWS = load_channel_rows()

