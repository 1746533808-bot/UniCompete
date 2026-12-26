# UniCompete 高校学科竞赛情报分析与参赛辅助系统

UniCompete 是一个基于 Python 爬虫、SQLite、Pandas、Streamlit 与 Plotly 的高校学科竞赛信息聚合与分析系统。
项目面向高校学科竞赛信息分散、报名时间难以集中查看、赛事背景难以比较等问题，实现公开竞赛公告的自动采集、清洗去重、结构化存储、权威性依据展示、热度评估、专业匹配、截止提醒与可视化展示。

> 当前版本：**V3.0.0**（分析深化版本）。V1.0 已完成基础闭环并保存于 `../版本存档/V1.0/`；版本变化见 `CHANGELOG.md`。V2.0 在 V1 基础上增加详情页报名信息自动提取、赛程依据追溯、真实赛程/热度指标 CSV 导入、日期解析与标题去重增强。

## 一、当前实现内容

- **多来源公开信息采集**：使用 Requests + BeautifulSoup，通过独立适配器配置采集官方赛事网站与高校教务处公开栏目。
- **详情页信息提取（V2.0）**：四川大学教务处来源自动抓取公告详情页，提取报名开始/截止时间与参赛要求，并保存依据链接与“自动提取、建议复核”说明。
- **反爬与异常处理**：合理 User-Agent、`robots.txt` 校验、请求间隔控制、超时、失败退避重试、403/429 停止采集、日志记录。
- **数据清洗与去重**：清理 HTML 标签与无关字符、统一日期格式、URL 规范化、URL 哈希去重、改进的标题相似度去重（区分“预通知/讲座/培训”等类型，仅将版本更新类高相似标题判重，阈值 0.9）。
- **SQLite 数据库**：包含竞赛、公告、赛程（含依据链接与说明）、来源、核验记录、热度记录、提醒、采集日志等数据表，设置主键、外键与唯一约束，并支持旧库自动补充新增列。
- **CSV 数据导入（V2.0）**：支持导入赛程数据与热度指标，逐行校验并返回异常行明细；界面提供模板下载与上传导入，命令行提供 `import-schedules` / `import-popularity`。
- **权威性依据分析**：以证据展示为主，展示赛事目录收录、主办单位、官方信息、历史举办记录四项指标的状态、证据、来源链接、发布机构与年份，不把不同目录混为统一的官方等级。
- **热度评估模型**：`H = 0.35P + 0.25U + 0.20M + 0.20A`，指标限制在 0–100 分，缺失或异常指标按剩余有效指标**重新归一化权重**，并展示数据完整度与更新时间。
- **专业匹配**：基于专业关键词、竞赛类别、竞赛名称和参赛要求的规则匹配，输出匹配分与匹配依据（不使用复杂机器学习模型）。
- **截止提醒与导出**：展示报名开始/截止状态与近期截止竞赛，自动生成提醒记录，支持 CSV 数据导出与 ICS 日历导出；导出包含赛程依据字段与示例标记。
- **Streamlit 可视化**：侧边栏导航与版本号显示，包含竞赛总览、竞赛信息库、权威性分析、热度分析、参赛辅助、数据管理六个页面。
- **PDF 解析模块**：基于 PyMuPDF 的 PDF 文本与报名时间提取模块，附带单元测试；当前版本未接入自动采集流程。
- **自动化测试**：pytest 共 116 个测试用例，覆盖解析、日期识别、去重、数据库、爬虫重试与限制、详情提取、CSV 导入、热度模型、权威性分析、专业匹配、提醒、导出、示例数据和界面渲染。

## 二、项目结构

```text
UniCompete/
├── main.py                          # 命令行入口
├── requirements.txt
├── README.md
├── CHANGELOG.md                     # V1.0 / V2.0 版本更新日志
├── config/
│   ├── settings.py                  # 全局配置：路径、请求参数、权重、日志
│   ├── sources.json                 # 数据源与独立解析规则
│   ├── catalog.json                 # 竞赛目录与别名规则
│   ├── evidence.json                # 公开核验依据（来源可追溯）
│   └── catalog.py                   # 配置加载与竞赛名称匹配
├── crawler/
│   ├── base.py                      # 请求、robots、重试、限速、结果封装
│   ├── official_crawler.py          # 官方主办方网站适配器
│   └── university_crawler.py        # 高校教务处网站适配器
├── parser/
│   ├── html_parser.py               # HTML 清洗、列表解析、URL 规范化、详情提取
│   ├── date_parser.py               # 日期规范化、报名时间区间识别
│   └── pdf_parser.py                # PDF 文本与时间提取（PyMuPDF）
├── analysis/
│   ├── authority.py                 # 权威性依据汇总（证据展示）
│   ├── popularity.py                # 热度指数与缺失指标重新赋权
│   └── recommendation.py            # 专业方向规则匹配
├── database/
│   ├── models.py                    # 建表 SQL、字段常量、数据类型
│   └── db_manager.py                # 数据访问层
├── services/
│   ├── pipeline.py                  # 初始化、目录同步、采集入库与日志
│   ├── importer.py                  # CSV 赛程/热度指标导入与模板（V2.0）
│   ├── demo_seed.py                 # 带“示例”标记的演示数据
│   ├── reminder.py                  # 报名截止状态与提醒
│   └── export.py                    # CSV、ICS 导出
├── dashboard/
│   ├── app.py                       # Streamlit 应用入口
│   ├── overview.py                  # 竞赛总览
│   ├── competitions.py              # 竞赛信息库
│   ├── authority.py                 # 权威性分析页面
│   ├── popularity.py                # 热度分析页面
│   ├── assistant.py                 # 参赛辅助页面
│   ├── data_management.py           # 数据管理页面
│   ├── charts.py                    # Plotly 图表
│   └── components.py                # 表格、徽章等界面组件
├── tests/                           # pytest 测试用例（15 个测试文件）
└── data/
    ├── unicompete.db                # 已构建的 SQLite 数据库
    ├── unicompete.log               # 采集与运行日志
    └── exports/                     # CSV / ICS 导出文件
```

## 三、环境与安装

- Python 3.10 及以上（本项目在 Python 3.10.2 下开发与测试）
- 依赖库：Requests、BeautifulSoup4、lxml、Pandas、Streamlit、Plotly、PyMuPDF、pytest

```bash
cd UniCompete
python -m pip install -r requirements.txt
```

> 若处于需要代理的网络环境，Requests 会自动读取环境变量或系统代理；项目对 Windows 本地 HTTP 代理的常见配置异常做了兼容，并在自动代理连接失败时记录日志后直连重试。

## 四、快速开始

### 1. 直接体验（数据库已构建，仅真实数据）

仓库中的 `data/unicompete.db` 已按 V3.0 重新构建，仅包含真实采集或带来源录入的数据（当前示例数据为 0 条）：

- 78 项竞赛目录（其中 45 项依据北京邮电大学信通学院/人工智能学院加分认定列表标注最高级别 S/A+/A/B+/B，另保留通用竞赛；未知主办单位等字段留空而不编造）；
- 51 条真实采集公告（其中 40 条归属北邮认可竞赛）：中国大学生计算机设计大赛官网 10 条、挑战杯官网 15 条、四川大学教务处 8 条、武汉大学本科生院 14 条、示范性软件学院联盟 4 条；
- 5 条真实赛程（由四川大学教务处公告详情页自动提取，保留依据链接与“建议复核”说明）；
- 12 条来自官方网站的公开核验依据；
- 5 个启用的公开数据源；热度评分与截止提醒在未录入真实数据前保持为空（不再默认加载示例数据）。

启动界面：

```bash
python main.py dashboard
```

浏览器打开 `http://localhost:8501` 即可。也可以直接运行：

```bash
streamlit run dashboard/app.py
```

### 2. 从零构建

```bash
python main.py init          # 建表，同步数据源、竞赛目录与公开核验依据
python main.py crawl         # 采集公开来源公告（遵守 robots.txt 与访问频率限制）
python main.py seed-demo     # 可选：写入带“示例”标记的演示数据
python main.py analytics     # 重新计算热度指数、刷新截止提醒
python main.py dashboard     # 启动可视化界面
```

快速初始化（同步目录、核验依据并刷新分析，不加载示例数据）：

```bash
python main.py quickstart
```

### 3. 常用命令

| 命令 | 说明 |
| --- | --- |
| `python main.py init [--reset]` | 初始化数据库并同步配置；`--reset` 会清空已有数据后重建 |
| `python main.py crawl [--source KEY ...] [--max-items N]` | 采集公开公告；可按来源编号与条数限制 |
| `python main.py seed-demo`（仅开发测试） | 仅供开发/测试：写入带示例标记的演示数据（默认不加载，界面不再提供入口） |
| `python main.py clear-demo` | 清除任何带示例标记的数据并刷新提醒 |
| `python main.py analytics` | 重新计算热度指数并刷新截止提醒 |
| `python main.py remind [--days N]` | 查看未来 N 天内截止或开放的报名 |
| `python main.py export --format csv\|ics [--output PATH] [--exclude-demo]` | 导出 CSV 数据或 ICS 日历 |
| `python main.py import-schedules PATH` | 从 CSV 导入/更新真实赛程并刷新提醒（V2.0） |
| `python main.py import-popularity PATH [--normalize]` | 从 CSV 导入热度指标并计算热度指数；`--normalize` 按各指标在本次导入数据中的最小/最大值归一化到 0–100（V3.0） |
| `python main.py import-evidence PATH` | 从 CSV 导入权威性核验依据（V3.0） |
| `python main.py status` | 查看版本、数据库概况与数据表记录数 |
| `python main.py dashboard [--port 8501]` | 启动 Streamlit 界面 |
| `python main.py pdf-text PATH` | 演示 PDF 公告文本与报名时间提取 |
| `python main.py --version` | 查看当前版本号 |
| `python -m pytest -q` | 运行测试（116 个用例） |

示例：

```bash
python main.py crawl --source jsjds --max-items 10
python main.py export --format csv --exclude-demo
python main.py export --format ics --exclude-demo
python main.py remind --days 14
```

## 五、数据来源与采集规则

`config/sources.json` 中配置了 5 个启用的公开来源：

| 编号 | 来源 | 类型 | 列表地址 | 采集内容 |
| --- | --- | --- | --- | --- |
| `jsjds` | 中国大学生计算机设计大赛官网（大赛动态） | 官方网站 | `https://jsjds.blcu.edu.cn/dsdt.htm` | 公告标题、链接、发布日期 |
| `tzb` | 挑战杯官方网站（挑战杯动态） | 官方网站 | `https://www.tiaozhanbei.net/tzb/event` | 公告标题、链接、发布日期 |
| `scu_xkjs` | 四川大学教务处（学科竞赛） | 高校官网 | `https://jwc.scu.edu.cn/jxgl/xkjs.htm` | 通知标题、链接、发布日期；详情页提取报名时间与参赛要求 |
| `whu_xkjs` | 武汉大学本科生院（学科竞赛） | 高校官网 | `https://uc.whu.edu.cn/xkjs.htm` | 通知标题、链接、发布日期；详情页提取（部分页面可访问） |
| `pses` | 示范性软件学院联盟（通知公告） | 官方网站 | `https://www.pses.com.cn/home/announcements` | 全国大学生软件创新大赛公告标题、链接、发布日期（按关键词过滤） |

采集与合规原则：

1. 仅采集无需登录即可访问的公开页面信息，不采集学生个人信息、报名名单、个人获奖名单。
2. 使用能标识程序身份的 User-Agent，支持在 `config/settings.py` 中调整。
3. 每个来源独立配置 CSS 选择器、日期格式和过滤词；页面结构变化时只需调整对应配置，不影响其他来源。
4. 采集前读取并遵守 `robots.txt`；无法读取或明确禁止时跳过该来源（保守处理）。
5. 请求之间默认间隔 2 秒，设置超时；仅对超时、连接错误与 5xx 做有限次数退避重试；遇到 403/429 立即停止该来源，不绕过访问限制。
6. 采集结果与异常写入 `crawl_logs` 数据表与 `data/unicompete.log`。
7. 网站可能临时限制访问或调整页面结构；此时对应来源会被跳过/记为失败，不会影响其他来源与系统运行。

当前版本的采集说明与限制（V2.0）：

- **详情页提取已启用并校准**：四川大学教务处来源配置了 `detail.enabled=true`（`content_selector=div.v_news_content`），自动抓取其 8 条公告详情页，提取报名窗口与参赛要求；其余来源详情页结构差异较大，仍保持关闭。
- 已从四川大学教务处公告中提取出 5 项竞赛的真实赛程（AI+教育创新应用技能大赛、外研社·国才杯全国大学生外语能力大赛、全国大学生数学竞赛、全国大学生水利创新设计大赛、四川省大学生孙训方力学竞赛）；这些公告的报名截止日期均早于数据构建日期（2026-12-25），因此在“近期截止”中不会出现，但会出现在竞赛详情、导出与统计中。
- 同一竞赛存在多条不同赛道通知时，`schedules` 表只保留一条赛程；V2.0 按发布日期升序入库，使较新公告覆盖旧公告（例如外研社·国才杯保留较新通知的报名截止日期），但不分别展示各赛道截止时间，后续版本可扩展多条赛程。
- 近期截止提醒目前仍主要由带“示例”标记的示例赛程演示；真实赛程可通过 CSV 导入持续补充（见第九节）。
- 部分高校网站使用 JavaScript 动态加载或访问限制，当前只接入静态 HTML 页面；遇到 403/429 或被 robots 拒绝时系统会跳过并记录日志。

## 六、数据清洗、去重与入库

`services/pipeline.py` 中的入库流程：

1. **字段清洗**：清除 HTML 标签、实体与零宽字符，压缩空白；标题和链接为空则判为无效记录。
2. **URL 规范化**：补全相对链接、去掉 `#fragment` 与 `utm_*` 跟踪参数、统一主机名小写、去掉末尾多余斜杠。
3. **URL 哈希去重**：对规范化 URL 计算 SHA-1，写入 `announcements.url_hash` 唯一列；重复直接跳过（先于竞赛匹配判断，未匹配的重复链接也能识别）。
4. **标题相似度去重（V2.0 增强）**：在同一竞赛内比较规范化标题，相似度 ≥ 0.9 且满足以下条件之一才判重：
   - 规范化标题完全相同；
   - 一个标题是另一个的子串，且多出的部分属于版本变化词（更新、修订、补充、更正、新版、第二轮、延期、调整、修改、重发、追加、版、最新）；
   - 高相似且不含类型差异词（预通知、预告、预赛、初赛、复赛、决赛、培训、讲座、论坛、研讨会、启动会、颁奖、公示、名单、获奖）。
   因此“通知”与“通知（更新）”判重，“4C2026通知”与“4C2026预通知”不再误判，两者均会入库。
5. **竞赛归属匹配**：优先使用来源的 `catalog_hint`，否则用 `config/catalog.json` 中的别名匹配（支持排除词，如排除“美国大学生数学建模竞赛”误归入“全国大学生数学建模竞赛”）；无法匹配的公告不入库，但计入采集统计。
6. **日期规范化与提取（V2.0 增强）**：统一为 `YYYY-MM-DD`，支持中文日期、点号/斜杠、全角数字以及被空格拆分的数字（如 `202 6 年 12 月 22 日`）；解析前屏蔽 URL 中的日期、排除 `3.5%`/`雅思>=7.5` 等小数误判；在关键词所在句子范围内识别报名窗口，支持“即日起至 X”“须于 X 前”“X 之前”“报名截止时间：X”等表达，并仅在存在“至/到/—/-/~/截止”等连接符时组合起止日期。
7. **异常隔离**：单条公告入库失败只记录日志并计数，不中断来源内其他公告。
8. **赛程合并与依据追溯**：同一竞赛的报名开始、截止、比赛时间与要求按字段合并；采集按发布日期升序处理，较新公告覆盖较旧公告的赛程；示例数据不会覆盖真实采集的赛程、热度记录与核验记录；从详情页提取的赛程会记录 `source_url` 与 `source_note="根据公告详情页自动提取，建议以官方原文复核"`。

## 七、数据库设计

`database/models.py` 中定义建表 SQL，主要数据表：

| 数据表 | 主要字段 | 说明 |
| --- | --- | --- |
| `competitions` | id、name(UNIQUE)、category、organizer、official_url、catalog_id | 竞赛基本信息 |
| `sources` | id、source_key(UNIQUE)、source_name、source_url、source_type、enabled、last_status、last_message | 数据来源与最近采集状态 |
| `announcements` | id、competition_id(FK)、source_id(FK)、title、url、url_hash(UNIQUE)、publish_date、crawl_time、is_demo | 公告信息 |
| `schedules` | competition_id(PK/FK)、registration_start、registration_end、competition_date、requirements、source_url、source_note、is_demo、updated_at | 赛程、参赛要求与依据来源（V2.0 新增 `source_url`、`source_note`，旧库自动迁移） |
| `authority_records` | competition_id(FK)、indicator、status、directory_name、organizer_verified、official_info_complete、history_verified、evidence、source_url、publisher、year、checked_at、is_demo | 公开核验依据（`(competition_id, indicator)` 唯一） |
| `popularity_records` | competition_id(UNIQUE/FK)、participation_scale、school_coverage、media_attention、activity、heat_index、completeness、data_source、note、is_demo、updated_at | 热度指标与计算结果 |
| `reminders` | competition_id(FK)、deadline、remind_date、note | 截止提醒（`(competition_id, deadline)` 唯一） |
| `crawl_logs` | source_id(FK)、source_name、started_at、finished_at、status、message、items_found、items_new、requests_made | 采集日志 |

数据库启用 `PRAGMA foreign_keys = ON`，删除竞赛时级联删除其公告、赛程、核验、热度与提醒记录。

## 八、分析模型说明

### 1. 权威性依据分析（`analysis/authority.py`）

- 不设“官方等级”，只展示四项指标的可核实证据：
  - 赛事目录收录情况
  - 主办单位身份
  - 官方信息完整程度
  - 历史举办记录
- 每条记录包含状态（已核验 / 待核验 / 未查到公开依据 / 示例数据）、证据说明、来源链接、发布机构、年份、核验日期。
- `config/evidence.json` 中的 12 条真实核验依据均来自 2026-12-25 访问的官方网站页面（数学建模官网、计算机设计大赛官网、挑战杯官网、中国高等教育学会相关页面），并在页面中保留原文链接；未找到可引用页面时状态标记为“待核验”，不直接下结论。
- 证据覆盖率 = 有记录指标数 / 4；核验情况仅用于展示证据完整性，不构成官方认定。

### 2. 热度模型（`analysis/popularity.py`）

```text
H = 0.35P + 0.25U + 0.20M + 0.20A
```

| 指标 | 含义 | 基础权重 |
| --- | --- | --- |
| P `participation_scale` | 历史参赛规模指数 | 35% |
| U `school_coverage` | 高校覆盖指数 | 25% |
| M `media_attention` | 公开资讯关注度指数 | 20% |
| A `activity` | 近期赛事活跃度指数 | 20% |

- 各指标取值范围为 0–100（清洗逻辑接受数字字符串，拒绝布尔值、NaN、越界与无法解析的值）。
- **缺失与异常处理**：缺失/异常指标不计 0 分，而是只对有效指标按基础权重比例重新归一化。例如 P=90、U=88、M 缺失、A=95 时，有效权重变为 0.4375、0.3125、0.25，`H ≈ 90.63`。
- **数据完整度**：有效指标数 / 4（界面显示为百分比）；同时展示数据来源说明、更新时间与示例标记。
- 同时提供 `minmax_normalize` 用于把原始统计量归一化到 0–100（常量序列映射为 50，不制造虚假差异）。
- 热度指数为项目自行设计的分析指标，不代表官方排名或真实报名人数预测。

### 3. 专业匹配（`analysis/recommendation.py`）

- 内置计算机与信息、数学与统计、电子信息与自动化、机械材料与工程、经济管理、外语、艺术设计、生物医药与农林、物理与基础学科、地理测绘、法学与社会科学等专业方向画像。
- 输入专业名称后识别一个或多个方向画像；匹配分 = 学科类别匹配 40 分 + 关键词命中（最多 4 个 × 12 分，上限 100 分）。
- 关键词匹配范围包含竞赛名称、类别与参赛要求。
- 输出：匹配分、命中类别、命中关键词、匹配依据；未识别的专业退化为专业名称关键词直接匹配，匹配为空时返回空列表。

## 九、示例数据说明

`services/demo_seed.py` 内置 6 项竞赛的演示数据（数学建模、计算机设计大赛、挑战杯、电子设计、三创赛、英语竞赛）：

- 所有示例公告标题以 `【示例数据】` 开头，链接使用保留域名 `example.invalid`，写入 `announcements.is_demo = 1`；
- 示例赛程以“写入当天”为基准生成报名开始/截止与比赛日期，并带有 `【示例】` 要求与 `schedules.is_demo = 1`；
- 示例热度评分写入 `popularity_records.is_demo = 1`，用于演示缺失指标重新赋权（如挑战杯缺少 M、电子设计缺少 U、三创赛缺少 A，数据完整度 75%）；
- 示例数据不会覆盖同竞赛的真实采集赛程、真实核验依据与真实热度记录；
- 界面中会显示“当前数据库包含示例数据”的提示，并在表格/徽章中标注“示例数据”；
- 可在“数据管理”页面一键清除示例数据，或执行 `python main.py clear-demo`。

> 示例数据仅用于功能演示，不代表真实竞赛赛程、热度或官方结论。

## 十、界面与导出

六个页面：

1. **竞赛总览**：竞赛/公告/来源/类别数量、30 天内截止赛事、类别分布、热度排行、公告月度分布、来源分布、最新公告。
2. **竞赛信息库**：按名称/主办单位搜索、按类别筛选、排序，查看竞赛详情、报名时间、公告列表与官方链接。
3. **权威性分析**：核验概况表、四项指标证据详情、来源链接、发布机构、年份、核验日期与示例标记。
4. **热度分析**：模型说明、排行与类别平均热度对比、评分明细、单项指标得分/有效权重/状态可视化。
5. **参赛辅助**：专业匹配结果与推荐理由；报名截止状态、提醒列表、ICS 日历下载。
6. **数据管理（V2.0 增强）**：采集公告、重算热度与提醒、刷新提醒、同步目录与核验依据、加载/清除示例数据、**CSV 数据导入（模板下载、上传、异常行提示）**、CSV/ICS 下载、数据来源表、最近采集记录、数据表概况。

导出说明：

- **CSV**：字段与任务书采集字段对应，并附加 `heat_index`、`data_completeness`、`official_url`、`is_demo`（公告）、`schedule_source_url`、`schedule_note`、`schedule_is_demo`、`popularity_is_demo`，用于区分真实公告与示例赛程/评分；文件使用 UTF-8 BOM，便于 Excel 直接打开。
- **ICS**：为报名开始、报名截止、正式比赛生成全天日程，包含 UID、DTSTAMP、DTSTART/DTEND、SUMMARY、DESCRIPTION、CATEGORIES；按 RFC 5545 做文本转义与 75 字节折行；示例日程在描述中注明“该日程来自示例数据”。
- 界面下载按钮默认包含全部数据（示例数据有标记）；命令行可使用 `--exclude-demo` 排除示例记录。
- 竞赛详情页展示赛程依据说明及原文链接；自动提取的赛程注明“根据公告详情页自动提取，建议以官方原文复核”。

### CSV 数据导入（V2.0）

面向真实赛程补充与真实热度指标录入，`services/importer.py` 逐行校验，异常行不影响其他行；界面“数据管理 → CSV 数据导入”提供模板下载与上传，命令行如下：

```bash
python main.py import-schedules data/exports/schedules_template.csv
python main.py import-popularity data/exports/popularity_template.csv
```

**赛程 CSV 字段**（`competition_name` 必需；日期支持 `2027-03-01` 或 `2027年3月1日`）：

```text
competition_name,category,organizer,registration_start,registration_end,competition_date,requirements,source_url,source_note
```

**热度指标 CSV 字段**（`competition_name` 必需；`participation_scale`/`school_coverage`/`media_attention`/`activity` 至少填一项，取值 0–100，允许留空以触发缺失指标重新赋权）：

```text
competition_name,category,organizer,participation_scale,school_coverage,media_attention,activity,data_source,note
```

导入规则：

- 竞赛名称不存在时自动创建竞赛（可同时提供 `category`、`organizer`）；
- 赛程日期非法、截止早于开始、没有任何可导入赛程字段、缺少竞赛名称等行会跳过并返回行号与原因；
- 热度指标非数字、越界（<0 或 >100）或全部为空的行会跳过并返回原因；
- 导入数据一律按非示例数据写入（`is_demo=0`）；导入真实赛程可覆盖同竞赛的示例赛程，反之示例数据不会覆盖真实数据；
- 赛程导入后自动刷新截止提醒；热度导入时即时计算 `heat_index` 与 `completeness`。

## 十一、测试

```bash
python -m pytest -q
```

当前结果：**116 passed**。

> 说明：`tests/` 中保留了示例数据与演示相关测试，用于验证示例数据不覆盖真实数据、清除逻辑等；正式数据库默认不加载示例数据，数据管理界面也不再提供加载入口。

测试覆盖：

- `test_date_parser.py`：日期格式化（含空格拆分数字）、区间解析、年份跨年、报名窗口/即日起至/截止短语识别、URL 日期屏蔽与小数排除；
- `test_html_parser.py`：文本清洗、URL 规范化与哈希、标题相似度、标题判重（预通知/更新/补充/培训）、列表解析、过滤规则、详情提取；
- `test_importer.py`（V2.0）：CSV 模板、赛程导入校验与合并、示例赛程覆盖、热度指标导入与缺失/越界处理、缺失列与空文件；
- `test_catalog.py`：配置一致性与竞赛别名/排除词匹配；
- `test_popularity.py`：完整指标、缺失指标重新赋权、异常值、全部缺失、归一化与数据库刷新；
- `test_authority.py`：证据汇总、状态统计、覆盖率与示例标记；
- `test_recommendation.py`：专业画像、多画像合并、未知专业降级、匹配评分与排序；
- `test_crawler.py`：robots 允许/禁止/异常、超时与 5xx 重试、403/429 停止、404、最大条数、详情抓取与失败回退；
- `test_pipeline.py`：目录与核验依据同步、入库清洗、URL/标题去重、目录提示、单条异常隔离；
- `test_database.py`：UPSERT、外键级联、赛程合并优先级、示例数据优先级、提醒、统计、清空示例数据、重复初始化幂等；
- `test_reminder.py`：报名状态机、近期截止过滤排序、提醒生成日期与待提醒判断；
- `test_export.py`：CSV 字段与内容、ICS 结构/折行/排除示例；
- `test_demo_seed.py`：示例数据幂等、示例标记、提醒、清除与不覆盖真实数据；
- `test_pdf_parser.py`：PyMuPDF 生成 PDF 并验证文本与日期提取；
- `test_dashboard_smoke.py`：使用 Streamlit AppTest 渲染六个页面、专业匹配输入与按钮点击。

### V3.0 分析增强

- **热度贡献度**：`HeatResult.contributions` 输出每项指标对热度指数的贡献（得分 × 有效权重），各项贡献之和即热度指数；热度分析页面在指标表中增加“贡献分”列，便于解释排名来源。
- **原始量归一化导入**：`python main.py import-popularity PATH --normalize` 允许 CSV 中填写原始统计量（如参赛队伍数、覆盖高校数），系统按每个指标在本次导入数据中的最小/最大值归一化到 0–100 后再计算热度；不使用该参数时仍要求 0–100 的评分。
- **权威性依据 CSV 导入**：`python main.py import-evidence PATH`，字段为 `competition_name, indicator, status, directory_name, organizer_verified, official_info_complete, history_verified, evidence, source_url, publisher, year, checked_on`；`indicator` 取 directory/organizer/official_info/history，`status` 取 verified/not_found/unknown，标记列可填 1/0/是/否；导入记录为非示例数据。
- **权重方案对比**：`compute_heat_index(scores, weights=None)` 支持自定义权重（内置 `EQUAL_WEIGHTS` 等权方案）；热度分析页面新增“权重方案对比”表，展示默认权重与等权方案下的排名、热度、差值与排名是否变化，用于检验结论对权重的敏感程度。
- **权威性覆盖图与依据导入界面**：权威性分析页面新增四项指标覆盖堆叠图（已核验/有记录未核验）；数据管理页面新增“导入核验依据”页签，热度导入支持“按原始量归一化”勾选。
- **专业缩写识别与参赛对象提示**：内置常见专业缩写映射（如 计科→计算机、软工→软件工程、电信→电子信息、数媒→数字媒体）；`eligibility_hint` 从参赛要求中提取本科生/硕士研究生/专科生等参赛对象提示，并在推荐卡片中展示。
- **兴趣关键词匹配**：专业匹配支持附加兴趣关键词（逗号分隔），关键词命中竞赛名称、类别或参赛要求时提高匹配分；参赛辅助页面新增“兴趣关键词（可选）”输入框。

## 北邮竞赛目录（V3.0，面向北京邮电大学学生）

- 依据工作目录中的两份 PDF 整理：`信通院创新实践活动加分办法（2023级起适用）` 附表 1 与 `人工智能学院本科学生各类实践活动推免加分认定实施办法` 附竞赛列表。
- 覆盖 45 项竞赛（两份列表去重合并）：S 级 6 项（互联网+、电子设计、ICPC、数学建模、机器人大赛 RoboCon、挑战杯）、A+ 级 7 项、A 级 21 项、B+ 级 3 项、B 级 8 项；级别取两份列表中的最高认定。
- 数据文件：`config/bupt_competitions.json`（竞赛、级别、类别）；`config/catalog.json` 同时保存别名与级别，供公告归属匹配。
- 数据库 `competitions.bupt_level`；竞赛信息库页面新增“北邮级别”筛选、排序、列表列与详情提示；CSV 导出新增 `bupt_level`；参赛辅助推荐结果展示北邮级别。
- 真实采集公告中 40 条已归属北邮认可竞赛（挑战杯 15、计算机设计大赛 11、外研社国才杯 3、软件创新 4、数学建模/数学竞赛/英语/信息安全/嵌入式/节能减排等，加上 1 条美国大学生数学建模竞赛讲座通知）。
- 说明：当前 5 个数据源中，互联网+、大唐杯、华为 ICT、蓝桥杯、ICPC、CCPC、FPGA、智能汽车等尚无可稳定爬取的官方静态通知源或动态站点，因此暂未采到这些竞赛的公告；北邮校内站点（jwc/信通/人工智能学院等）返回 412 或拒绝连接，未强行接入。

## 北邮校级推免竞赛列表与获奖信息（2026-12-26 更新）

- 依据校级 PDF《北京邮电大学推荐免试研究生加分认定学术类竞赛列表》（附表 1，S/A+/A/B+/B）补充目录：竞赛目录共 115 项，其中 99 项带北邮级别（含学院列表与校列表合并、同赛取最高级别）。
- 新增字段 `competitions.award_rate`（0–100 官方获奖率）、`award_info`（官方获奖情况说明）、`award_source_url`、`award_updated_at`；CSV 导出与竞赛信息库列表/详情、数据管理“导入获奖信息”均支持，命令行 `python main.py import-awards PATH`。
- 已据官方页面录入首批评奖数据：中国大学生计算机设计大赛 2026 国赛获奖率 95.72%（4231/4420，官方获奖公告：https://jsjds.blcu.edu.cn/info/1042/2904.htm ）；数学建模竞赛与软件创新大赛录入官方参赛规模/奖项设置说明并保留官网来源链接。未公布获奖率的竞赛不填数字。
- 数据爬取说明：北邮校内站点返回 412/拒绝连接，未接入；官方竞赛站点按公开静态页面接入（当前 5 个来源），动态/登录页不爬。互联网+、大唐杯、华为 ICT、蓝桥杯等官方站点暂未找到可稳定解析的公开静态通知列表。

## 十二、版本迭代对照

| 版本 | 任务书计划 | 当前完成情况 |
| --- | --- | --- |
| V1.0 | 单来源爬虫、网页解析、数据清洗、CSV 保存（基础闭环） | 已作为初始版本保存于 `../版本存档/V1.0/`：3 个来源、SQLite、去重、异常处理、基础分析、界面与导出 |
| V2.0 | 多来源采集、SQLite、数据去重、异常处理（数据管理深化） | 已存档：详情页提取与赛程依据、CSV 赛程/热度导入、日期解析与标题去重增强、版本化与自动迁移 |
| V3.0 | 权威性分析、热度指数、专业匹配（分析深化） | **当前版本**：热度贡献度拆解、原始量归一化导入（`--normalize`）、权威性依据 CSV 导入、专业匹配支持兴趣关键词 |
| V4.0 | Streamlit 界面、图表展示、截止日期和数据导出 | 现有 6 个页面可用；下一版本计划增加赛事对比、时间线/截止日历与数据质量图表 |
| V5.0 | 功能测试、性能优化、文档整理 | 当前 116 个自动化测试通过；后续版本继续补充测试、性能优化与交付材料 |

## 十三、已知限制与后续优化方向

1. **多赛道/多批次赛程**：`schedules` 仍为每竞赛一条记录；同一竞赛多条不同赛道通知（如外研社·国才杯短视频/演讲/综合赛道）只保留较新公告的截止日期，后续可扩展为多条赛程记录。
2. **真实赛程覆盖与时效**：已对四川大学教务处详情页启用自动提取，其余来源仍关闭；后续可逐个来源校准 `content_selector` 与日期规则，并支持人工复核队列。当前真实提取的 5 项赛程截止日期均早于构建日期，因此近期截止仍主要由示例赛程演示。
3. **动态页面与附件**：部分高校网站使用 JavaScript 渲染或访问限制；后续可增加官方数据接口或公告附件（PDF）解析并接入 PDF 提取模块。
4. **真实热度评分数据**：CSV 批量导入能力已具备，但尚未采集到各竞赛官方的历史参赛规模、高校覆盖等统计，示例评分仅用于演示模型。
5. **权威性证据维护**：当前 12 条依据为人工核验录入；后续可增加后台维护界面、CSV 批量维护与核验到期提醒。
6. **ICS 时区**：当前使用全天日期事件（不含时间与时区）；若官方公告给出具体时刻，可扩展为带时区的定时事件。
7. **技能/专业匹配**：当前为规则与关键词匹配；后续可结合竞赛历史数据与用户偏好做更细的排序，但保持可解释性。

## 十四、合规声明

本项目仅用于课程学习与公开信息聚合研究。采集过程遵守目标网站公开访问规则，不绕过登录、验证码、访问频率限制或反爬措施；不采集学生个人信息、报名名单与个人获奖名单；对无法核实的信息保留“待核验/暂无记录”状态，示例数据均明确标注且不代表真实信息。
