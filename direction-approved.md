# 设计方向 Gate

状态：**用户已选择 A · Signal Desk / 信号台，进入正式实现。**

## 已展示的三个完整方向

### A · Signal Desk / 信号台

- 文件：`design-demos/dir-1.html`
- 桌面截图：`design-demos/dir-1.png`
- 移动端截图：`design-demos/dir-1-mobile.png`
- 设计逻辑：近白底、墨蓝文字、信号绿增长值；左侧分类轨道 + 高密度表格；每行用增长条强化“本期新增”。
- 适合：希望像专业数据终端一样快速扫完 20–50 个项目。

### B · Velocity / 速度场

- 文件：`design-demos/dir-2.html`
- 桌面截图：`design-demos/dir-2.png`
- 移动端截图：`design-demos/dir-2-mobile.png`
- 设计逻辑：深炭底、酸橙绿增长、冰蓝链接；Top 5 速度带 + 双列项目扫描；增长条是第一视觉焦点。
- 适合：偏爱深色、高对比、强调“谁涨得最快”的用户。

### C · Ticker / 涨势看板

- 文件：`design-demos/dir-3.html`
- 桌面截图：`design-demos/dir-3.png`
- 移动端截图：`design-demos/dir-3-mobile.png`
- 设计逻辑：白底、电蓝、信号黄、黑色硬边框；快照 ticker + 三张不对称前排项目卡 + 紧凑双列扫描。
- 适合：希望页面有编辑感、更强的榜单节奏和视觉记忆点。

## Form 来自内容的哪里

内容的核心不是“项目介绍”，而是“周期新增 Star 的差异”。因此三个方向分别用表格增长条、速度带、前排大数字来承载同一信息，而不是套用官网 hero 或功能卡片模板。

## 验证记录

- 三个方向均使用 `design-demos/snapshot.json` 的同一份真实快照数据。
- 已覆盖：日/周/月、热榜/总榜、Skills 专项、分类多选、历史切换、详情抽屉、移动端无横向溢出、控制台零错误。
- 初稿快照每期只有 20 条，因此“展开到 50 条”在数据不足时如实隐藏/禁用；正式版接入最多 100 条数据后会启用。
- `design_lint.py check/compare` 已尝试，但本机未安装 Python 版 Playwright，脚本按设计跳过；改用本机 Chrome + Playwright 做了实际渲染与交互验证。

## 用户选择

- 选择原话：**“我选A”**
- 选择方向：**A · Signal Desk / 信号台**
- 选择日期：**2026-11-30**

正式版以 `design-demos/dir-1.html` 为视觉与交互基线，接入完整数据、历史快照和离线单文件交付。
