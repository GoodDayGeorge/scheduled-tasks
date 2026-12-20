# 渠道配置说明

这两张表决定「哪只份额在哪个平台卖」，改完直接重跑 `run_daily.bat` 即可生效，不用改代码。

## platforms.csv —— 渠道字典

```csv
id,name,type
direct,直销,直销
agency,代销,代销
licaitong,腾讯理财通,代销
```

| 字段 | 说明 |
|---|---|
| `id` | 内部标识，英文，出现在 `channels.csv` 和页面 URL 之外的地方，别随便改 |
| `name` | 页面上显示的名字 |
| `type` | `直销` 或 `代销`。决定这个平台算不算“代销渠道”——`代销` 类型的平台只要有任意一家在售，该份额就显示代销额度 |

**新增一个平台**（比如支付宝）：加一行 `alipay,支付宝,代销`，保存。

## channels.csv —— 份额 × 渠道

```csv
code,channel,state,note
022525,licaitong,在售,D类为腾讯理财通专属份额
```

| 字段 | 说明 |
|---|---|
| `code` | 基金代码（6 位） |
| `channel` | 必须是 `platforms.csv` 里定义过的 `id` |
| `state` | `在售` / `暂停` / `未售` / `未知` |
| `note` | 备注，会显示在表格脚注 |

### 默认规则

每只基金**自动**生成两条：`direct`（直销）和 `agency`（代销），状态取自当日申购状态。

`agency` 这一条不是无条件的：采集时会看天天基金有没有开通该份额的代销（费率页写“该基金尚未开通天天基金代销”就是没开通）。没开通就记 `未售`，页面显示「不代销」——I 类、理财通专属 D 类就是这样。

`direct` 默认是在售，但**渠道专属份额会连直销都没有**（天弘 D 类只在财付通卖），这类在 `channels.csv` 里覆盖成 `未售`，页面显示「不直销」：

```csv
022525,direct,未售,
```

所以 **`channels.csv` 只需要写“额外信息”**，不用把 58 只基金都列一遍。

### 三种常见维护场景

**1. 某份额只在特定平台卖**

```csv
022525,licaitong,在售,D类为财付通（理财通）独家份额
022525,direct,未售,
```

第一行让它出现在理财通渠道下；第二行去掉默认的直销（独家份额官网不卖）。页面会打 `*` 并在脚注里说明；渠道筛选选“腾讯理财通”能筛出来。

**2. 某份额在某个平台停售**

```csv
023422,licaitong,未售,
```

`未售` 的行不会出现在渠道筛选结果里（等于“不从这个平台卖”）。

**3. 覆盖默认状态**

比如某份额直销已停但公告还没更新：

```csv
016452,direct,暂停,直销已停止申购
```

同 `code + channel` 后写覆盖先写（后加载的行生效）。

## 自检

每次采集会先检查配置，有问题会打印警告但不中断：

```
[配置警告] channels.csv 里的基金代码 999999 不在跟踪清单里
[配置警告] channels.csv 用了未定义渠道 'foo'（999999），请先加到 platforms.csv
```

## 数据源配置（sources.env）

申购限额公告默认按 `config/sources.env` 的顺序获取：

```bash
LIMIT_SOURCES=eastmoney,eid
```

- `eastmoney`：天天基金公告 API + 公告 PDF，带发布日期；GitHub Actions 可访问
- `eid`：证监会基金披露平台；部分海外/CDN 节点会 405 或超时
- 只有来源网络/接口/PDF 读取失败时才回退下一个来源
- 公告正常但没有额度（如暂停申购）视为正常结果，不触发回退
- 临时切换可直接设环境变量 `LIMIT_SOURCES=eid,eastmoney`，优先级高于文件

## 推送配置（notify.env）

把 `notify.env.example` 复制成 `notify.env`，填其中一个即可：

```bash
# 方案 A：企业微信群机器人（推荐）
WECOM_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxxxxxx

# 方案 B：PushPlus（纯微信）
PUSHPLUS_TOKEN=xxxxxxxx
PUSHPLUS_TOPIC=xxxxxxxx      # 可选：群组编码，填了发群组，不填只发自己
```

- 两个都填时**优先企业微信**
- 都不填时只打印到终端，不会报错
- 也可用系统环境变量，优先级高于本文件
- PushPlus 单条内容上限 **2 万字**，超了会返回 `code=999 发送内容过大`（推送版已有压缩与降级）

配好后验证：

```
python qdii\daily.py --push      # 推一条日报
python qdii\tracker.py --alert   # 推一条告警（会先跑一次采集）
```

`run_daily.bat` 每次跑完会自动推日报；采集失败（failed）时会额外推告警。

## 推送里的网页版链接（DASHBOARD_URL）

默认**不推链接**。局域网地址只有在「手机和电脑同一 Wi-Fi + Windows 防火墙放行 + `serve.py` 在跑」时才能打开，
这三条在电脑本机都验证不了，所以不做自动判断。

想加上，先自己验证一次：

```
python qdii\serve.py     # 记下打印的地址，用手机浏览器打开
```

手机能打开，再把地址填进 `notify.env`：

```bash
DASHBOARD_URL=http://192.168.1.212:8848/
```

手机打不开时按顺序查：① 是不是同一 Wi-Fi（别用流量/访客网络）② 防火墙——

```powershell
# 管理员 PowerShell 跑一次
netsh advfirewall firewall add rule name="QDII dashboard" dir=in action=allow protocol=TCP localport=8848
```

③ 路由器「AP 隔离」会让同一 Wi-Fi 的设备互相看不见，关掉。

## 注意

- 代码必须用 UTF-8 保存（Excel 另存为「CSV UTF-8」）。
- `state` 只影响页面上的渠道标记和筛选，**不影响额度数值**——额度始终来自基金公告。
- 平台页面的真实额度可能和公告口径不同，这张表只表达“在不在这个平台卖”，不表达“这个平台给多少额度”。
