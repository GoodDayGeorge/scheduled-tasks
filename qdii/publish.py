"""把 public/index.html 传到 GitHub 仓库，用 GitHub Pages 提供公网地址。

微信消息里只能放静态内容（PushPlus 会剥掉 <script> 和表单控件），
想在手机上有筛选/排序，页面必须挂在公网上——本机 serve.py 那条路要同 Wi-Fi + 防火墙放行。

GitHub Actions 里不需要本脚本：workflow 自己 commit + push，Pages 从仓库发布。

配置（config/notify.env）：
    GH_TOKEN=github_pat_xxx     # fine-grained token，只给这一个仓库 Contents: Read and write
    GH_REPO=用户名/仓库名        # 公开仓库（私有仓库的 Pages 要付费）
    GH_BRANCH=main              # 可选，默认 main
    GH_PATH=public/index.html   # 可选，仓库里的路径

用法：
    python qdii/publish.py          # 上传并打印网址
    python qdii/publish.py --check  # 只验证 token / 仓库，不上传
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import notify  # noqa: F401  —— 导入即加载 config/notify.env

API = "https://api.github.com"
SRC = os.path.join(ROOT, "public", "index.html")


def cfg(name, default=""):
    return (os.environ.get(name) or default).strip()


def _request(url, method="GET", payload=None, token=None):
    data = None
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "qdii-limit-tracker"}
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
            return r.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, {"raw": body.decode("utf-8", "replace")[:300]}


def page_url(repo, branch):
    owner, name = repo.split("/", 1)
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner}.github.io/"
    return f"https://{owner}.github.io/{name}/"


def main():
    token, repo = cfg("GH_TOKEN"), cfg("GH_REPO")
    branch, path = cfg("GH_BRANCH", "main"), cfg("GH_PATH", "public/index.html")
    check_only = "--check" in sys.argv

    if not token or not repo:
        print("未配置 GitHub 上传，跳过。要做的话在 config/notify.env 里填：")
        print("  GH_TOKEN=github_pat_xxx      # 只给这个仓库 Contents: Read and write")
        print("  GH_REPO=你的用户名/仓库名     # 公开仓库")
        return 0
    if "/" not in repo:
        print(f"GH_REPO 格式应为 用户名/仓库名，当前是 {repo!r}")
        return 1
    if not os.path.exists(SRC):
        print("public/index.html 不存在，先跑 python qdii/site.py")
        return 1

    api_path = urllib.parse.quote(path)
    url = f"{API}/repos/{repo}/contents/{api_path}"

    # 先探仓库：404 说明仓库名错或 token 没勾这个仓库（两种都表现为 Not Found）
    status, meta = _request(f"{API}/repos/{repo}", token=token)
    if status == 401:
        print("token 无效或已过期（401）。重新生成 fine-grained token，权限勾 Contents: Read and write。")
        return 1
    if status == 404:
        print(f"仓库 {repo} 访问不到：名字拼错了，或者 token 没授权这个仓库。")
        return 1
    if status != 200:
        print(f"访问仓库失败 {status}: {meta.get('message')}")
        return 1

    # 再探文件：404 只代表"还没传过"，不算错
    status, meta = _request(f"{url}?ref={branch}", token=token)
    if status == 404:
        if "no commit found" in json.dumps(meta, ensure_ascii=False).lower():
            print(f"分支 {branch} 不存在。Pages 默认用 main，确认一下仓库的默认分支名。")
            return 1
        sha = None
    elif status == 200:
        sha = meta.get("sha")
    else:
        print(f"读取 {path} 失败 {status}: {meta.get('message')}")
        return 1

    if check_only:
        print(f"token 可用 · 仓库 {repo} · 分支 {branch} · "
              f"文件 {'已存在' if sha else '尚不存在（首次上传会新建）'}")
        print("网址:", page_url(repo, branch))
        return 0

    with open(SRC, "rb") as fh:
        content = base64.b64encode(fh.read()).decode()

    payload = {"message": f"qdii: 更新限购表 {time.strftime('%Y-%m-%d %H:%M')}",
               "content": content, "branch": branch}
    if sha:
        payload["sha"] = sha
    status, meta = _request(url, method="PUT", payload=payload, token=token)
    if status in (200, 201):
        print(f"已上传 {path} → {repo}@{branch}（{len(content)//1024}KB base64）")
        print("网址:", page_url(repo, branch))
        print("首次生效可能要等 1-2 分钟（Pages 构建）")
        return 0

    print(f"上传失败 {status}: {meta.get('message')}")
    if status == 409:
        print("  并发冲突，过几秒重跑一次")
    if status == 422:
        print("  常见原因：token 没有 Contents 写权限，或分支受保护")
    return 1


if __name__ == "__main__":
    sys.exit(main())
