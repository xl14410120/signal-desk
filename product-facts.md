# 产品事实核实

核实日期：2026-11-30

## GitHub Trending

- 日榜、周榜、月榜分别使用 `https://github.com/trending?since=daily|weekly|monthly`。
- 每个仓库条目可直接解析：`owner/name`、仓库链接、描述、主语言、总 Star、Fork、周期新增 Star。
- 页面条目数量不固定，本次实测日榜约 15 条；不能把 25 条当作稳定上限。
- GitHub 没有官方 Trending REST API。REST API 可用于补全仓库元数据，Search API 可用于扩展候选池。
- 仅用 `created:>YYYY-MM-DD sort:stars` 会偏向新仓库，不能直接等价于 Trending。需要与 Trending 候选取并集，并用历史 Star 快照做差计算周期增量。

## 参考实现

- `JaredNiu/github-rank-pages` 是纯静态站点，使用 GitHub Actions 定时更新。
- 其前 100 名口径：Search API 候选池 + Trending 候选池 + 每日快照做差；快照中不存在基线的仓库不猜测增量。
- 归档按日/周/月保存，前端可回看历史期次。
- 本项目只参考数据字段、榜单口径和归档思路，不复制其界面或实现代码。

## 本站口径

- 热榜：按周期新增 Star 降序。
- 总榜：按总 Star 降序。
- 默认展示前 20 条，可展开到 50；数据文件最多保留前 100。
- 分类由仓库名、描述、topics、语言和已有标签综合判定，可多选。
- 中文介绍优先使用仓库自带中文描述；英文描述进入中文摘要缓存，无法翻译时保留原文并明确标记，不编造介绍。

## 参考链接

- https://github.com/trending
- https://docs.github.com/rest/search
- https://github.com/JaredNiu/github-rank-pages
- https://my.oschina.net/u/9763067/blog/19790530
- https://my.oschina.net/u/9763067/blog/19792227
