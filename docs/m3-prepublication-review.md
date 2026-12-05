# M3 发布前审批 — Auckland Bus Reliability

> **当前审核对象：夜间到站牌 v2。** 本文前面的浅色版截图、Source Serif 4
> 字体和体积记录仅为历史设计过程；请以末尾“夜间到站牌 v2 发布前检查”为准。

**审批范围：本地静态站点及数据文件。** 尚未上传 S3/CloudFront；没有新增
AWS 资源、后端、付费服务或 Terraform 变更。站点英文，运行时仅地图瓦片
可能访问 OpenStreetMap；Leaflet 1.9.4 已固定版本随站点打包，BSD 2-Clause
许可见 `site/vendor/leaflet-1.9.4/LICENSE`。图表为原生 HTML/CSS，数据有表格
和文字；地图不可用时搜索、线路和站点列表仍可用。

## PM 条件批准项核对

- 317 个 S 开头、归档 GTFS 中不存在的 route ID 单列为 **Not in archived
  timetable**。2026-12-03 从 AT 官方 GTFS 下载的版本
  `VDV_EOD_119_4_D_341.08584054030228886245215037270CU02` 也无 S 开头线路。
  无可靠名称映射，展示源 ID，如 **Service S001 (not in archived timetable)**，
  不猜测服务类型。来源和许可见 [设计说明](m3-design-review.md)。
- 此类服务的 coverage 均为 **Cannot be calculated**；首页覆盖率和证据不足
  比例、地图延误颜色及排行均排除。线路与站点页在单独标注下保留严格实测
  次数；只有 fixed gold 判为有证据的组才出现延误值。其站序标为近似。
- 排行仅有时刻表、至少 100 次严格实测且覆盖率至少 50% 的线路：**11 条**，
  全部按本项目准点率排序，逐条显示覆盖率和样本量，没有前 N／后 N 截断。
- 首页加白话结论、NZDT 测量窗口、白话延误和间隔、How it was built。
  线路标题使用“线路号 · 起讫点”；含站台、方向、遮蔽与终点站提前到站说明。
- fixed gold 仍为 **47,728 组**，归一化 SHA-256
  `7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`。
  数据分组、遮蔽规则和哈希未改。

## 首页数字：旧版与本版

| 指标 | 旧首页/设计 | 本版首页 | 本版分母及范围 |
|---|---:|---:|---|
| 采集可用率 | 98.9% | **98.9%** | 9,972 个原始对象 / 10,080 个计划分钟；对象数代理值 |
| 严格到站覆盖率 | 37.732% | **37.3885%** | 1,108,766 次确认 / 2,965,527 次应到；仅归档时刻表中的 218 条线路 |
| 证据不足分组 | 76.152% | **82.4593%** | 33,349 / 40,443 个有时刻表的线路×方向×站点×时段组 |
| 准点率（本项目定义，−60 至 +300 秒） | 59.932% | **59.932%** | 674,324 / 1,125,142 次严格实测；包含 16,376 次 S 类（1.4555%） |
| AM / 平峰 / PM / 夜间准点率 | 59.214% / 62.836% / 54.527% / 63.070% | **不变** | 各时段严格实测 207,416 / 394,055 / 308,813 / 214,858 次 |
| 严格实测延误中位数 | +17 秒 | **+17 秒** | 全部 1,125,142 次严格实测 |
| 代表性头车间隔 | 26.0 分钟 | **28.2 分钟** | 有时刻表且可显示的 6,865 个组的中位间隔再取中位数；旧值混入 S 类 |
| 达到排行门槛的线路 | 35 条 | **11 条** | 仅有时刻表；每条至少 100 次严格实测且覆盖率至少 50% |

旧版的 37.732% 与 76.152% 受 S 类事件生成的不可信 eligible 分母影响；
[测量周报告](measurement-week-report.md)已加入更正说明。上述数字只代表确认到站
的样本，未观测部分可能导致偏差。

## 数据构建与传输

`scripts/build_m3_site_data.py` 从已批准 fixed gold、169 个已验证事件文件和
归档 GTFS 确定性地生成 `site/data/`，`manifest.json` 记录每个文件的大小和
SHA-256。manifest SHA-256：
`838c7b281bce4f1feeb972fa9272b2e8a0807c5775177b83c05b69716b72eccf`。
`site/data/` 原始文件合计 11,537,291 字节，含 535 个线路文件、线路索引、
4 个站点索引分片、摘要和 manifest。路线最大文件 **9,945 B gzip**，
站点索引最大分片 **54,424 B gzip**，分别低于 100 KB、80 KB 限额。

首页只请求 HTML、CSS、JS、`summary.json`、`route-index.json`，gzip 后分别
为 **789、2,148、9,263、1,474、12,180 B**，总计 **25,854 B**，
不含地图瓦片，远低于 500 KB 限额。首页不请求旧 26.9 MB 的 `metrics.json`。
本地 nginx 已开启 gzip；这组数字是对实际站点文件用 gzip level 9、固定 mtime
计算的体积。CloudFront 发布后的传输体积仍需在发布验收时复核。

## 本地验收

- Docker Compose 的 nginx 使用同一个 `site/` 目录，绑定 127.0.0.1；首页、
  脚本、样式、摘要、线路数据和 vendored Leaflet 均返回 HTTP 200。
- 自动测试 **63 通过**；Ruff、核心代码依赖边界、敏感信息扫描通过；
  本地与 AWS 契约 replay 哈希一致。
- 测试核查 535 个线路文件的分组总数 = **47,728**；全部证据不足分组在
  公开文件中没有四项延误／间隔值；抽样 40 个组与 gold 一致；抽样站点
  与线路链接一致；路线 101、Point Chevalier 搜索可命中。
- Edge 无头浏览器通过本地 nginx 渲染 **10 个视图 × 1280/375 px**，
  无页面横向溢出和脚本错误；键盘向下箭头和 Enter 可从搜索结果进入线路。
  地图瓦片加载实测成功，且瓦片未预取。文本颜色抽测对比度：正文 13.92:1、
  链接 7.28:1、辅助文字 7.63:1、导航 11.62:1，均超过 WCAG AA 正常文字 4.5:1。
- 站点的宽表在手机上**表格区域内**横向滚动，页面本身无横向溢出。

## 截图（均为本地站点完整页面）

| 视图 | 1280 px 桌面 | 375 px 手机 |
|---|---|---|
| 首页 | [桌面](evidence/m3-home-desktop.png) | [手机](evidence/m3-home-mobile.png) |
| 线路目录 | [桌面](evidence/m3-routes-desktop.png) | [手机](evidence/m3-routes-mobile.png) |
| 线路 101 | [桌面](evidence/m3-route-desktop.png) | [手机](evidence/m3-route-mobile.png) |
| 未匹配 S 类线路 | [桌面](evidence/m3-unmatched-route-desktop.png) | [手机](evidence/m3-unmatched-route-mobile.png) |
| 站点搜索 | [桌面](evidence/m3-stops-desktop.png) | [手机](evidence/m3-stops-mobile.png) |
| 站点详情 | [桌面](evidence/m3-stop-desktop.png) | [手机](evidence/m3-stop-mobile.png) |
| 地图 | [桌面](evidence/m3-map-desktop.png) | [手机](evidence/m3-map-mobile.png) |
| 图表 | [桌面](evidence/m3-charts-desktop.png) | [手机](evidence/m3-charts-mobile.png) |
| 排行 | [桌面](evidence/m3-ranking-desktop.png) | [手机](evidence/m3-ranking-mobile.png) |
| How it works | [桌面](evidence/m3-how-desktop.png) | [手机](evidence/m3-how-mobile.png) |

## 发布门禁

**待 PM 审核。** 通过后才将同一套 `site/` 文件上传至既有 S3 静态站点并
核对 CloudFront HTTP 200、gzip 体积、屏蔽和线上截图。现阶段不改 Terraform；
若发布需要修改 Terraform，必须先交真实 plan 单独审批。

## PM 重设计（2026-12-03；本节取代上方旧版展示数字与截图）

设计基准为仓库内的 [M3 重设计规范](design/m3-redesign/DESIGN.md)。
上方截图和 11 条混合交通方式排行属于历史 M3 方案，**不是本次审批对象**。
fixed gold 仍为 47,728 组，归一化 SHA-256 仍为
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`；
分组和遮蔽条件未变。

### 公交口径与 PM 核对

| 指标 | 旧 M3 首页 | 本次公交首页或参考值 | 分母与范围 | PM 核对 |
|---|---:|---:|---|---|
| 严格实测覆盖率 | 37.3885% | 36.3543% | 公交 1,052,604 / 2,895,407 次应到 | 一致，展示 36.35% |
| 证据不足组 | 82.4593% | 83.6591% | 公交 32,873 / 39,294 组 | 一致，四舍五入 83.66% |
| 本项目准点率 | 59.932%（全部方式） | 59.144% | 公交 622,549 / 1,052,604 次严格实测 | 公交口径 |
| 早、平、晚高峰、夜间准点率 | 全部方式 59.214 / 62.836 / 54.527 / 63.070% | 58.696 / 62.000 / 53.526 / 62.177% | 各时段公交严格实测 189,439 / 374,873 / 285,175 / 203,117 | 数据构建值 |
| 火车覆盖率 | 混入首页 | 87.78% | 55,240 / 62,931，单列参考 | 一致 |
| 渡轮覆盖率 | 混入首页 | 12.83% | 922 / 7,189，单列参考 | 一致 |
| 排行 | 公交和火车共 11 条 | 公交 8 条：27T、866、997、CTY、NX1、NX2、RBS、WX1；火车参考 3 条：S-C、E-W、O-W | 每条至少 100 次确认且覆盖率至少 50% | 一致 |

公交六档延误分布、按时段准点率、首／中／末站覆盖率均在
`summary.json`。早到和晚到分别为 330,139 / 99,916 次；排除终点站后
为 275,421 / 93,421 次，早到仍是晚到的 2.95 倍。首页由这些公交数值
生成结论。S 类的 16,376 次严格实测占全部方式 1.46%，不计入公交首页
或排行；其覆盖率无法计算。计数和时刻表分母的区别见
[测量周报告更正](measurement-week-report.md)。

### CTY 调查

CTY 的 10,390 次 fixed-window 严格实测对应的可显示组，站点延误中位数的
中位数为 −174 秒，准点率 20.4%。`frequencies.txt` 在保存的 GTFS 中只有
表头，故不能按频率班次的特殊时间口径解释该偏差。沿代表班次 20 站的
站序，分时段站点中位数的中位数约为：第 3 站 −72 秒、第 8 站 −155 秒、
第 16 站 −219 秒、第 20 站 −366 秒。偏差随环线推进增大，不是整条线路
统一平移；中间站也已显著提前，终点站的 recovery time 可能进一步放大。

用本地验证事件与手头归档和 2026-12-03 的现行 AT GTFS 两个版本按
`trip_id + stop_sequence` 对照：去重后的 10,392 条高置信度 CTY 事件中，
9,906 条的计划时间与其中一版 GTFS 的相应服务日时间完全相同；486 条
虽可找到班次和站序，但与这两个版本的时间不同。两版 GTFS 的班次 ID
并集覆盖事件中的 422 个不同 trip ID。10,392 是本地事件核查口径，
与 fixed gold 的 10,390 组内严格到站计数并非同一去重／窗口口径。
样例跨午夜的 GTFS `24:00:18` 对应次日 NZDT `00:00:18`，未发现
24 小时制或时区转换造成的系统性整段平移。仍不能据此逐条断言
486 条的提前是真实运营行为；现有事件的持续站序趋势和匹配样本支持
保留 CTY 排行，并在线路页明确高频线路（可显示组的典型间隔约 9 分钟）
更适合参考头车间隔，终点提前受 recovery time 影响。

### 本次文件与截图

535 个线路文件合计保留 47,728 组；证据不足组的公开 JSON 不含延误或
间隔数值。新 `manifest.json` SHA-256：
`0f10b7b99bb828aded285ae62431f227bdd2bbfde1114bdf3106ea86ed9c3b6c`。
最大线路文件 8,788 B gzip；最大站点分片 54,424 B gzip。
首屏 HTML、CSS、JS、公交摘要、线路索引和两个本地 Source Serif 4
字体文件合计 **139,537 B gzip**，低于 500 KB。字体使用 600 和 700 两个
声明字重，均为本地打包的同一可变 WOFF2；来源、SHA 和 OFL 许可证见
`site/vendor/source-serif-4/README.md`。

| 视图 | 1280 px | 375 px |
|---|---|---|
| 首页首屏 | [桌面](evidence/m3r-home-first-desktop.png) | [手机](evidence/m3r-home-first-mobile.png) |
| 首页全页 | [桌面](evidence/m3r-home-full-desktop.png) | [手机](evidence/m3r-home-full-mobile.png) |
| NX1 | [桌面](evidence/m3r-route-nx1-desktop.png) | [手机](evidence/m3r-route-nx1-mobile.png) |
| CTY | [桌面](evidence/m3r-route-cty-desktop.png) | [手机](evidence/m3r-route-cty-mobile.png) |
| 101 | [桌面](evidence/m3r-route-101-desktop.png) | [手机](evidence/m3r-route-101-mobile.png) |
| S 类 | [桌面](evidence/m3r-route-s-desktop.png) | [手机](evidence/m3r-route-s-mobile.png) |
| Britomart Place | [桌面](evidence/m3r-stop-britomart-desktop.png) | [手机](evidence/m3r-stop-britomart-mobile.png) |
| 线路目录 | [桌面](evidence/m3r-routes-desktop.png) | [手机](evidence/m3r-routes-mobile.png) |
| 地图 | [桌面](evidence/m3r-map-desktop.png) | [手机](evidence/m3r-map-mobile.png) |
| Method | [桌面](evidence/m3r-method-desktop.png) | [手机](evidence/m3r-method-mobile.png) |

禁用清单逐条自查（**是**表示遵守禁用）：全大写字距小标题：是；卡片网格／圆角大色块／阴影：是；KPI 卡片行：是；彩色提示框：是；胶囊控件：是；渐变：是；emoji／装饰图标：是；logo 图标方块：是；深色页眉页脚：是；宣传式禁用话术和箭头结尾链接：是；逐点数字标注（线路表格除外）：是；双 y 轴／彩虹色／颜色排名：是；仅靠 tooltip 才有数值：是（图表均有表格视图）。

浏览器核对 10 个视图的桌面和 375 px 手机版均无页面横向溢出或脚本错误；
路线方向、手机时段、目录四个 mode、键盘搜索及旧锚点重定向已交互测试。
本地静态站点仍在 127.0.0.1 预览，未发布至 AWS；PM 审图通过后再发布。

## 夜间到站牌 v2 发布前检查（2026-12-04）

视觉依据为 [v2 规范](design/m3-board/DESIGN.md)，背景采用 owner 选定的
“灯牌”档。v1 信息架构、页面结构、四种单元格文案和文案规则继续适用。
`board.css` 已并入单个 `site/style.css`；参考用的 `board.js` 不在站点。
字体全部来自 google/fonts 官方仓库固定 revision，按 Latin 子集转为本地
WOFF2，来源、各文件 SHA-256 和 OFL 许可证见
[字体清单](../site/vendor/BOARD-FONTS.md)。Source Serif 4 已删除。

### 公交数据与 PM 核对

| 项目 | 本地结果 | PM 核对 |
|---|---:|---:|
| 准点（本项目定义：提前 1 分钟至晚 5 分钟） | **59.1%**；622,549 / 1,052,604 次确认到站 | 一致 |
| 覆盖率 | **36.35%**；1,052,604 / 2,895,407 次计划到站 | 一致 |
| 证据不足 | **83.66%**；32,873 / 39,294 组 | 一致 |
| 早到 / 晚到 | **31.4% / 9.5%**；330,139 / 99,916 次 | 一致 |
| 排除终点站后早到与晚到之比 | **2.95 倍**；275,421 / 93,421 次 | 一致 |
| AM peak / Interpeak / PM peak / Evening 准点 | **58.7 / 62.0 / 53.5 / 62.2%** | 一致 |
| 排行 | 公交 8 条：27T、866、997、CTY、NX1、NX2、RBS、WX1；火车参考 3 条：S-C、E-W、O-W | 顺序、数值未改 |

CTY 仍在排行，附“主要是早到”的脚注并链接至线路页。其沿环线的
中位延误从第 3 站约 −72 秒变为第 20 站约 −366 秒；
[调查证据和匹配限制](#cty-调查)保留在上文。本次只改展示：fixed gold
仍是 **47,728 组**，归一化 SHA-256 仍为
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`。
新静态数据 manifest SHA-256 为
`77ceb36afe31a959d9054071282ca70d945caed25c4e793a0f515119bb942764`；
摘要增加独立的 LED 数字和句子字段，原始统计不变。

### 体积与验证

| 首屏文件 | gzip 字节 |
|---|---:|
| HTML | 745 |
| CSS | 5,703 |
| JS | 13,112 |
| summary JSON | 2,032 |
| route index JSON | 17,727 |
| Doto 900 | 4,863 |
| Barlow 400 / 500 / 600 | 32,592 / 32,616 / 33,733 |
| Barlow Condensed 500 / 600 / 700 | 32,248 / 33,225 / 33,537 |
| **合计（所有字体都计入，保守上限）** | **242,133** |

最大单线路文件 **8,788 B gzip**（限额 100 KB）；最大站点索引分片
**54,424 B gzip**（限额 80 KB）。首屏不会加载旧版整份 metrics JSON。
本地 66 项测试、Ruff、core 依赖边界、敏感信息扫描、JS 语法、replay
哈希一致性均通过。浏览器脚本按 1280 / 375 px 检查 10 个视图，且实测
小数点、车头牌切换、Britomart Place 按方向分行与首站状态、地图方向和
时段点色变化、目录四个 mode、目录锚点和旧路由重定向；没有页面横向
溢出或脚本错误。

### v2 截图

| 视图 | 1280 px | 375 px |
|---|---|---|
| 首页首屏 | [桌面](evidence/m3b-home-first-desktop.png) | [手机](evidence/m3b-home-first-mobile.png) |
| 首页全页 | [桌面](evidence/m3b-home-full-desktop.png) | [手机](evidence/m3b-home-full-mobile.png) |
| NX1 方向一 | [桌面](evidence/m3b-route-nx1-out-desktop.png) | [手机](evidence/m3b-route-nx1-out-mobile.png) |
| NX1 方向二 | [桌面](evidence/m3b-route-nx1-in-desktop.png) | [手机](evidence/m3b-route-nx1-in-mobile.png) |
| CTY 环线 | [桌面](evidence/m3b-route-cty-desktop.png) | [手机](evidence/m3b-route-cty-mobile.png) |
| Britomart Place | [桌面](evidence/m3b-stop-britomart-desktop.png) | [手机](evidence/m3b-stop-britomart-mobile.png) |
| 线路目录 | [桌面](evidence/m3b-routes-desktop.png) | [手机](evidence/m3b-routes-mobile.png) |
| NX1 地图 | [桌面](evidence/m3b-map-nx1-desktop.png) | [手机](evidence/m3b-map-nx1-mobile.png) |
| CTY 地图 | [桌面](evidence/m3b-map-cty-desktop.png) | [手机](evidence/m3b-map-cty-mobile.png) |
| Method | [桌面](evidence/m3b-method-desktop.png) | [手机](evidence/m3b-method-mobile.png) |

[Doto 小数点特写](evidence/m3b-led-decimal-detail.png)：显示为单颗灯珠，
阅读器仍读作 “59.1%”。以上截图均来自本地站点，没有云端账号或资源标识。

### v2 禁用清单逐条自查

“是”表示符合禁用要求。

| 禁用项 | 遵守 |
|---|:---:|
| 全大写字距小标题（表头除外） | 是 |
| KPI 数字卡片行、卡片网格 | 是 |
| 阴影（LED 灯光辉光除外）、渐变（规范指定的灯珠点阵除外） | 是 |
| emoji、装饰图标 | 是 |
| 胶囊按钮和胶囊导航 | 是 |
| LED 字体用于正文、按钮或标题句 | 是 |
| 琥珀色编码早晚 | 是 |
| 圆角大于 6px | 是 |
| 禁用的宣传话术 | 是 |
| 只有 tooltip 才有数值 | 是；图表均有表格视图 |
| 米色纸张底、衬线大标题 | 是 |
| 纯黑／冷蓝黑底或大面积琥珀填充（页眉和表头例外） | 是 |

**仍停在 PM 视觉检查。** 没有上传网站、做 CloudFront 失效、修改 Terraform
或新增资源；PM 回复“可以发布”之后才进入线上步骤。

## 方向目的地修正与发布前复核（2026-12-04）

PM 已放行 v2 视觉和数字，并预先批准本轮修正通过后发布。本轮只改站点
方向目的地与英文说明，不改 `site/data/`、fixed gold 或统计口径。方向页签与
地图下拉框取 `direction.endpoints` 中箭头右侧完整名称；车头牌去掉括号并以
大写显示。没有箭头的 CTY、S 类服务按代表班次末站回退；CTY 页签仍为
“Loop”。站点页行标签维持原有 endpoints。

浏览器实测：NX1 两向显示 BRITOMART / ALBANY STATION，70 两向显示
BRITOMART / BOTANY；CTY 为 Loop / WYNYARD QUARTER；S001 使用末站
回退。地图 NX1 下拉框显示完整目的地。缺失线路与站点标题分别为
“Route not found”“Stop not found”。相关英文句子已将 “too few seen”
限定为单元格或短标签，0 分钟线采用主题 CSS 变量。

| 复核截图 | 桌面 1280 px | 手机 375 px |
|---|---|---|
| NX1 去 Britomart | [桌面](evidence/m3b-route-nx1-out-desktop.png) | [手机](evidence/m3b-route-nx1-out-mobile.png) |
| NX1 去 Albany Station | [桌面](evidence/m3b-route-nx1-in-desktop.png) | [手机](evidence/m3b-route-nx1-in-mobile.png) |
| 70 去 Botany | [桌面](evidence/m3b-route-70-botany-desktop.png) | [手机](evidence/m3b-route-70-botany-mobile.png) |
| NX1 地图 | [桌面](evidence/m3b-map-nx1-desktop.png) | [手机](evidence/m3b-map-nx1-mobile.png) |

本轮 66 项 pytest、Ruff、core 依赖边界、敏感信息扫描、JS 语法和 replay
哈希检查均通过；浏览器截图脚本同时执行以上方向、回退、旧锚点、手机宽度
与控制台异常检查。公交准点 622,549 / 1,052,604（59.1%）、覆盖率
1,052,604 / 2,895,407（36.35%）、证据不足 32,873 / 39,294
（83.66%）、早到／晚到 31.4% / 9.5%、排除终点站后 2.95 倍，四时段
58.7 / 62.0 / 53.5 / 62.2%；排行仍为公交 8 条与火车参考 3 条。
静态数据 manifest SHA-256 仍为
`77ceb36afe31a959d9054071282ca70d945caed25c4e793a0f515119bb942764`。
首次加载体积须在发布前重算；数据文件未改。

## 夜间到站牌 v2 发布记录（2026-12-04）

本轮按 PM 预先批准发布；未修改 Terraform、基础设施或长期采集设置。
发布前 dry-run 对比：本地 `site/` 563 个文件，线上旧站点 2 个文件。
上传清单为同一套 `site/` 的 563 个文件：首页、样式、脚本、摘要、线路索引、
分线路与站点数据、本地 vendor 字体和地图库等。被替代的旧首页和旧大型
`data/metrics.json` 已先备份至 D 盘 git-ignored 的
`work/m3-previous-site/`，并按原对象大小核对。随后仅删除旧版
`data/metrics.json`；未删除其他文件。线上现有文件数为 563。

CloudFront `/*` 失效已完成，本月该站点使用本次一次失效请求。线上首页、
线路、站点、地图、Method 均返回 HTTP 200，浏览器未记录 4xx/5xx 或脚本
异常。线上抽查 17 个资源的内容哈希与本地相同；HTML、CSS、JS、JSON
均以 gzip 传输。首屏将七个本地字体全部计入后，实测传输 **242,858 B**，
低于 500 KB；抽查线路文件最大 **7,919 B**，低于 100 KB。线上公交
准点、覆盖率、证据不足分组和本地数字一致；发布前后的统计数据文件未改。

| 线上截图 | 桌面 1280 px | 手机 375 px |
|---|---|---|
| 首页 | [桌面](evidence/m3b-live-home-desktop.png) | [手机](evidence/m3b-live-home-mobile.png) |
| NX1 | [桌面](evidence/m3b-live-nx1-desktop.png) | [手机](evidence/m3b-live-nx1-mobile.png) |

## 作者署名更新（2026-12-04）

经 owner 同意，在页脚原有两行之前增加 “Made by Yang Li · GitHub”，
链接指向作者的 GitHub 主页。原有 AT 数据 CC BY 4.0 署名、独立项目声明和
OSM 署名未改；未增加联系方式、CSS 类或基础设施。设计规范同步更新。

本地 1280 与 375 px 截图均显示三行分隔正常，手机上作者署名未截断：
[桌面](evidence/m3b-footer-local-desktop.png)、
[手机](evidence/m3b-footer-local-mobile.png)。67 项测试、Ruff、敏感信息
扫描通过。仅上传 `index.html`，没有删除线上文件；旧首页先备份到 D 盘。
CloudFront `/index.html` 和 `/` 失效已完成。线上首页 HTTP 200、gzip
生效，内容哈希与本地相同；作者链接可返回 HTTP 200，公交准点率仍为
59.1%。线上页脚截图：[桌面](evidence/m3b-footer-live-desktop.png)、
[手机](evidence/m3b-footer-live-mobile.png)。浏览器未记录 4xx/5xx 或脚本错误。
