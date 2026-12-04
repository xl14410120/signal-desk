# Signal Desk / 信号台

[![Update GitHub rankings](https://github.com/xl14410120/signal-desk/actions/workflows/update-rank.yml/badge.svg)](https://github.com/xl14410120/signal-desk/actions/workflows/update-rank.yml)
[![GitHub Pages](https://img.shields.io/website?url=https%3A%2F%2Fxl14410120.github.io%2Fsignal-desk%2F&label=live)](https://xl14410120.github.io/signal-desk/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)

> 把 GitHub Trending 的日榜、周榜、月榜整理成可筛选、可搜索、可看详情、可回看历史的项目热榜。  
> 核心问题只有一个：**现在什么项目在涨，它是干什么的，值不值得点开。**

[在线演示](https://xl14410120.github.io/signal-desk/) · [技术方案](./技术方案.md) · [产品事实](./product-facts.md) · [避坑记录](./避坑记录.md)

---

## 一眼看懂

<table>
  <tr>
    <td width="68%" align="center"><b>桌面端 · 1440px</b><br><img src="./docs/screenshots/preview-desktop-1440.png" alt="Signal Desk 桌面端榜单截图" width="100%"></td>
    <td width="32%" align="center"><b>移动端 · 390px</b><br><img src="./docs/screenshots/preview-mobile-390.png" alt="Signal Desk 移动端卡片截图" width="100%"></td>
  </tr>
</table>

左侧是固定分类轨道和项目状态筛选，主区是高密度榜单；手机上表格会重排成卡片，分类和状态变成横向滚动轨道。

---

## 它解决什么问题

GitHub Trending 官方页只展示少量项目，且“官方新增”和“累计 Star”混在一个页面里，不适合快速判断趋势。

Signal Desk 做的是二次整理：

1. 合并 Trending、Search API、历史快照，形成更大的候选池；
2. 用服务端快照计算本期新增 Star，按统一口径排序；
3. 把热榜和总榜拆开，避免把“总 Star 高”误当成“涨得快”；
4. 加上分类、状态、搜索、详情、历史快照和移动端布局。

---

## 核心能力

### 1. 两套榜单口径

| 榜单 | 排序依据 | 回答的问题 |
| --- | --- | --- |
| 热榜 | `periodStars` 降序 | 本期谁涨得最快 |
| 总榜 | `stars` 降序 | 谁累计影响力最大 |

第一名不同是正常结果，不是 bug。

### 2. 三个时间周期

- **日榜**：近 24 小时。
- **周榜**：近 7 天滚动窗口。
- **月榜**：自然月口径，支持切换历史月份；数据不足的月份会明确标注，不用当前数据冒充历史。

### 3. 可筛选，可搜索

- 左侧分类轨道：多选，取并集。
- 项目状态：新项目爆发、持续上升、生产可用、新手友好。
- Skills 专项：只看 Skills / MCP 工具分类。
- 搜索：项目名、简介、语言、分类、 topics、功能标签。

### 4. 实时校验与本地缓存

刷新按钮会一次拉取日 / 周 / 月三份快照，并用 GitNova、OSS Radar 做交集校验：

- 服务端 `rank` 和 `periodStars` 始终权威，前端不重算增量。
- 第三方 Star 低于本地时整条跳过，避免旧数据把排名拉低。
- 刷新结果写入带版本号的 localStorage，F5 后继续保留。
- 头像读取统一走 `avatar || ownerAvatar || 默认图`，避免刷新后变默认头像。

### 5. 移动端不是缩放

移动端在 `720px` 断点单独重排：

- 表格隐藏表头，改成卡片；
- 分类、状态改成横向滚动轨道；
- 刷新按钮变成 44×44 图标按钮，和历史 / 月份同行；
- 卡片内排名、指标、简介、元信息左边界一致，增长条、变化值、详情按钮右边界一致；
- 桌面端样式不受影响。

---

## 页面导览

### 桌面端榜单

<img src="./docs/screenshots/preview-desktop-1440.png" alt="桌面端完整榜单" width="100%">

桌面端适合扫读：排名、项目、语言、总 Star、本期新增、分类、年龄、License、变化、详情按钮在同一张表里对齐。

### 移动端卡片

<img src="./docs/screenshots/preview-mobile-long.png" alt="移动端长图" width="360">

移动端每张卡保留关键信号：排名、头像、项目名、中文简介、语言、总 Star、增长强度、分类、项目状态和详情入口。

---

## 排名口径

| 维度 | 规则 |
| --- | --- |
| 候选池 | Trending 页 + Search API + 历史快照，按项目全名合并去重 |
| 热榜 | 按本期新增 Star 降序，同分再按总 Star 降序 |
| 总榜 | 按累计 Star 降序 |
| 基线缺失 | 显示“未收录”，不猜 `+0` |
| 历史快照 | 只有日期匹配才展示，不用当前数据冒充历史 |
| 月榜 | 按自然月；11 月因缺少 11-01 基线，使用滚动 30 天归档并标注 |

详细算法见 [技术方案.md](./技术方案.md) 和页面内“算法说明”。

---

## 数据流

```mermaid
flowchart LR
    A[GitHub Trending HTML] --> F[scripts/fetch_rank.py]
    B[GitHub Search API] --> F
    C[历史 snapshots / archive] --> F
    F --> D[data/daily.json]
    F --> E[data/weekly.json]
    F --> G[data/monthly.json]
    F --> H[data/history + snapshots]
    H --> I[data/translations.json]
    D --> BP[scripts/build_pages.py]
    E --> BP
    G --> BP
    H --> BP
    S[design-demos/dir-1.html] --> BP
    BP --> P[dist-pages/index.html + data.json]
    P --> GH[GitHub Pages]
    P --> U[浏览器]
    LV[GitNova / OSS Radar] --> U
```

运行时页面本身是无后端静态页；第三方榜单只在用户点刷新时参与校验。

---

## 目录结构

```text
.
├── design-demos/
│   ├── dir-1.html              # 页面源模板：布局、样式、交互
│   └── preview-*.png           # 本地预览截图
├── docs/
│   └── screenshots/            # README 使用的桌面 / 移动截图
├── scripts/
│   ├── fetch_rank.py           # 抓取与排名计算
│   ├── build_site.py           # 构建本地离线单文件 index.html
│   ├── build_pages.py          # 构建 GitHub Pages 版本
│   ├── translate_summaries.py  # 中文摘要缓存
│   └── test_*.py               # 单元测试
├── data/
│   ├── daily.json              # 日榜 100 条
│   ├── weekly.json             # 周榜 100 条
│   ├── monthly.json            # 月榜 100 条
│   ├── meta.json               # 更新时间与分类计数
│   ├── history/                # 历史日榜
│   ├── snapshots/              # Star 基线快照
│   └── translations.json       # 中文摘要
├── assets/
│   ├── github-mark.png
│   └── avatars/                # owner 头像缓存
├── .github/workflows/
│   └── update-rank.yml         # 每天 09:00 刷新 + 前端改动自动发布
├── 避坑记录.md                  # 长期维护的问题档案
├── 技术方案.md                  # 架构与算法细节
└── README.md
```

`index.html` 和 `dist-pages/` 是构建产物，不入库；线上由 Actions 现场生成。

---

## 本地运行

需要 Python 3.12+，无第三方 Python 依赖。

```bash
# 更新榜单数据
python3 scripts/fetch_rank.py --force

# 构建本地离线单文件（数据、头像、favicon 全部内嵌）
python3 scripts/build_site.py

# 本地预览
python3 -m http.server 4173
# 打开 http://127.0.0.1:4173/index.html
```

构建 GitHub Pages 版本：

```bash
python3 scripts/build_pages.py
# 产物在 dist-pages/
```

单元测试：

```bash
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

> 改页面请改 `design-demos/dir-1.html`，不要直接改构建产物。

---

## 自动更新与发布

`.github/workflows/update-rank.yml` 负责三件事：

1. 每天 09:00（UTC+8）强制刷新榜单数据，提交 `data/`；
2. 前端文件变化时自动构建并发布；
3. 手动触发 `Run workflow` 可立即发布。

发布目标分支是 `gh-pages`，站点地址：

<https://xl14410120.github.io/signal-desk/>

---

## 文档索引

- [技术方案.md](./技术方案.md)：架构、字段、算法、测试清单。
- [product-facts.md](./product-facts.md)：数据源事实与口径依据。
- [design-spec.md](./design-spec.md)：设计与交互约束。
- [brand-spec.md](./brand-spec.md)：GitHub Mark 使用边界。
- [directions.md](./directions.md)：设计方向探索。
- [direction-approved.md](./direction-approved.md)：最终方向选择。
- [避坑记录.md](./避坑记录.md)：长期维护的问题、原因、解决方案与复发检查。

---

## 当前边界

- 不是 GitHub 官方产品，也不保证 Trending 页面结构永久稳定。
- 不做登录、收藏、评论、通知和用户系统。
- 默认展示 20 条，可展开到 50 条；数据文件每期保留 100 条。
- 没有基线快照时不会伪造新增 Star。
- 移动端已在 390px 窄视口实测，真机浏览器差异仍以实际设备为准。

---

**Signal Desk / 信号台** — 把开源项目的变化，压缩成一屏能读完的信号。
