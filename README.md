# QDII 限购额追踪

聚合纳斯达克 100 与标普 500 相关 QDII 基金的**每日申购限额**，每天推送一条到微信，
并生成一个可排序、可筛选、可导出 CSV 的网页。

覆盖 58 只份额（含 A/C/E/I/D 各类份额分开列），字段：申购状态、代销限额、直销限额、
费率、年化跟踪误差、近一年收益。

## 它解决什么问题

限额几乎天天变，而它散落在 30 多家基金公司的公告 PDF 里，措辞各不相同。这个项目每天
把公告抓下来、解析成结构化数字，和昨天对比，只把变化推给你。

## 快速开始

```bash
pip install -r requirements.txt   # 只有 pypdf，用于解析公告 PDF
python qdii/tracker.py            # 采集（约 40 秒）
python qdii/site.py --open        # 生成并打开 public/index.html
```

要推送，先配凭据：

```bash
cp config/notify.env.example config/notify.env   # 然后填入 PUSHPLUS_TOKEN
python qdii/daily.py --push
```

Windows 用户可以直接双击 `run_daily.bat`，它跑完整流程。测试用 `run_tests.bat`。

## 每天会自动跑

`.github/workflows/daily.yml` 在**周一至周五 21:30（北京时间）**自动采集、推送、
发布页面到 GitHub Pages。也可以在 Actions 页面手动触发（可选只采集前 N 只做验证）。

## 目录结构

```
qdii/          采集与分析代码
  pipeline.py    每日流水线，本机与 CI 共用同一个入口
  tracker.py     采集编排
  sources.py     数据源（天天基金 / 证监会披露平台）
  store.py       SQLite 存储与版本化迁移
  present.py     展示层口径（脚注、格式化只在这里维护）
  site.py        交互页 public/index.html
  mobile.py      微信推送用的纯 CSS 可筛选表
  daily.py       每日播报编排
  notify.py      推送通道
config/        渠道配置（CSV）与凭据模板
  platforms.csv  平台字典，含直销/代销类型
  channels.csv   份额 × 渠道的例外情况
data/          qdii.db（历史，入库）与各类生成物（不入库）
public/        GitHub Pages 发布物，每次运行重建
docs/          内部文档：架构说明与调研（不会公开）
tests/         解析回归夹具（来自真实公告）与测试
```

## 两个刻意的设计

**推送用纯 CSS 筛选，不用 JS。** PushPlus 会剥掉 `<script>`，但保留 `<style>` 和
`<input>`。于是用 `radio` + `:checked ~` 兄弟选择器做筛选。代价是不能排序（CSS 不能
重排 DOM），所以行序在生成时固定。排序和 CSV 导出在网页版里。

**`docs/` 永远不会成为 Pages 站点。** 发布物单独放在 `public/`，`docs/` 只存内部笔记。

## 文档

- [架构说明](docs/architecture.md)：分层、12 条口径规则、风险表、运维手册、变更记录
- [调研与可行性](docs/qdii-limit-tracker.md)：这份数据为什么难做，口径怎么定
- [渠道配置](config/README.md)：怎么新增平台或标注份额的渠道归属

## 免责

数据来源为天天基金与证监会基金披露平台，限额随时调整，**以基金公司最新公告为准**。
仅供参考，不构成投资建议，风险自负。
