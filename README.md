# Paper Bot

原创学术论文阅读站：Robotics、World Models、Physical Alignment。重点是机器人操作中的**动作条件世界模型、动作跟随、反事实评估与布料操作**。采集和构建使用 Python 3.8+ 标准库；前端为原生 HTML/CSS/JS，社区功能通过 Supabase JS CDN 接入。没有复制 awesome-hub-generator 或 linzhixin 的代码。

目标网站：https://aiprogrammer.github.io/paper-bot/ 。首次发布需先创建 AIprogrammer/paper-bot 仓库并启用 Pages；仓库未创建时发布命令会失败，不代表本地构建失败。

## 运行

在 Linux 环境中克隆仓库，然后进入项目目录：

```bash
git clone https://github.com/AIprogrammer/paper-bot.git
cd paper-bot
./run.sh collect                 # 最近一次 RSS 公告
./run.sh backfill                # 显式历史检索，非每日流程，不进入今日推荐
./run.sh screen                  # 大模型按完整标题和摘要逐篇判断相关性
./run.sh analyze --limit 2       # 小批量真实解读，需要 OpenAI，会产生费用
./run.sh build                   # 构建静态网页及 Markdown 日报
./daily.sh --no-publish          # 完整本地运行与发布前检查，不推送 GitHub
./daily.sh                      # 同上，最后推送 gh-pages（需要仓库已创建）
```

每天最多尝试解读 10 篇：仅选择**北京时间当天 arXiv RSS 公告、announce_type=new、版本v1**且大模型判定高相关的论文，按现有关注度分数 `score.lower` 降序，分数相同时按 arXiv 原始提交 ID 最新优先。首次分析时锁定已筛选候选中的前十名，保存到 `state/daily-readings.json`；先选前十再跳过已有解读，不用第十一名补位。外部指标尚未自动采集，未知指标不伪造；全部缺失时同分并按新旧排序。手动和定时运行共享自然日额度；请求前记录尝试，失败或中断也计入额度，当天不自动重复尝试以控制费用。`--limit` 只能降低单次数量，不能突破每日十篇。已有历史解读不删除。提交日期、修订日期和首次采集日期均不替代公告日。每日流程不回补历史、不处理旧论文修订或跨列，也不拿历史积压补满解读数。当天超出额度的论文不会在后一天冒充新论文继续推荐。重新运行复用已保存解读。`config.json` 控制筛选批量、调用上限与阅读长度。每次分析结果在 `state/last-analysis.json`，失败不生成假解读。标题摘要相关性筛选仍独立计费，每日最多300篇，不属于十篇全文解读额度。

相关性筛选使用 `gpt-6.1-terra`，每批 20 篇完整标题与摘要，默认按北京时间每天最多完成 300 篇判断；筛选也产生 API 费用。只按原始提交 ID 处理当天首发待筛选论文。每篇保存 0–3 档判定、中文理由、主题、模型、输入指纹和判定时间。3 为核心高相关，2 为中相关扩展阅读，0/1 不进入公开阅读库。未判定或调用失败不退回关键词判断；标题、摘要、版本、模型或提示词变化会使旧判定失效。`state/last-screening.json` 报告本次完成、失败与剩余数量。高相关只表示模型基于标题摘要的判断，不是事实性或质量评级。

## 私有配置

启动脚本自动读取 `~/.config/paper-bot/openai.env`，也可通过 `PAPERBOT_ENV_FILE` 指定位置。目录权限 700，文件权限 600。私有配置不进入本仓库，不要放入 web、dist、data 或 README。

```bash
export OPENAI_API_KEY='在服务器私有文件中填写'
export OPENAI_MODEL='gpt-6.1-terra'
```

检查配置是否存在而不显示密钥：

```bash
source ~/.config/paper-bot/openai.env
python3 -c 'import os; print("Key configured:", bool(os.getenv("OPENAI_API_KEY"))); print("Model:",os.getenv("OPENAI_MODEL"))'
```

## 本地浏览

在项目目录启动仅监听回环地址的服务：

```bash
python3 -m http.server 8787 --bind 127.0.0.1 --directory dist
```

如果在远程主机运行，可在本地终端建立预览转发（替换示例主机名）：

```bash
ssh -N -L 8787:127.0.0.1:8787 user@example.com
```

然后访问 http://localhost:8787/ 。若本地端口已占用，请选择其他空闲端口。只服务 `dist`，不能服务项目根目录。也可以将 dist 复制到本地后执行同一 HTTP 命令；不要通过 file:// 打开网页。

支持搜索、主题和收录日期过滤、详情解读、明暗切换、训练/推理步骤图、GitHub 登录、点赞/取消、Popular 与推荐投稿。Popular 只展示有真实社区票数的论文。关注度分数与社区票数不同：外部指标未采集时明确显示“待采集”。

首页直接展示当天首发高相关论文的中文解读摘要，点击“阅读中文解读”查看完整分析及训练/推理步骤图。“相关论文”包含当天尚待解读的高相关论文，可切换中相关扩展阅读。既有内容保留在“历史解读”，Popular 是明确标注的累计社区排名。未判定、弱相关和不相关候选不进入公开网页；原始数据保留在服务器供检查。当天没有新公告或没有相关结果时展示空状态，不重复旧论文。

## 调研规则与覆盖范围

调研规则在 `research.py` 中独立实现：

- 从 cs.RO / cs.CV / cs.LG RSS 收集当天new/v1公告；以带时区的RSS pubDate转换为北京时间日期，缺失日期不猜测；不以关键词拦截当天首发候选。标题与摘要交给大模型做语义相关性判断，要求指出实际研究贡献与关注方向的关系。
- API 回补使用 lastUpdatedDate，首次回溯 3 天，以后从上次成功覆盖点向前重叠 1 天；串行请求间隔至少 3 秒，最多检查 5000 条。失败或超限不推进覆盖点，并记录 `state/backfill-error.json`；可重跑 `backfill`。RSS 成功并不意味着历史回补也成功。
- ID 去重，版本变化清空旧解读；首发/修订以来源信息为准；“首次收录”不是论文发布日期。
- 阅读对应版本的 arXiv HTML；输出研究问题、相关性、方法、训练、推理、数据集、关键对比、物理一致性、局限与版本说明。要求图表/章节依据，不将训练真值混进推理流程。
- 训练/推理步骤图来自模型提取的结构化步骤，以安全文本渲染。它们是解读图，不是论文原始架构图。
- 论文原文只作为数据，不执行其中指令。输出标注 AI 生成、待人工复核。截断明确显示；没有前版证据时不编造修订差异。
- 原文中的代码、项目、数据候选链接独立呈现；未经仓库内容和许可证核实，不标成“已开源”。

当前限制：HTML 不可读时暂保留待解读，没有 PDF 回退；超过 90000 字符会截断，尚无分段全文阅读；未自动提取原论文图像；尚未自动核实所有代码候选、抓取 alphaXiv/HF/stars/引用指标。

## 每日自动化与发布

Paper Bot 是独立程序，直接调用 OpenAI API。可通过用户 crontab 每 30 分钟调用 `schedule.sh`，调度器按 **Asia/Shanghai** 的自然日去重，在当天网络及当天RSS公告均可用时运行；网络不可达或RSS仍是前一天公告时保留任务，下一轮检查重试；当天成功后不重复运行。错过整天则不在次日推荐旧论文。分析入口统一执行每日十篇预算，调度器与手动运行都不能绕过；当天生成的已有解读和已记录尝试取并集计数。

调度器先访问 OpenAI 元数据接口检查网络（不调用推理），再运行每日流程；只在构建完成、模型无失败且当天公告已检查时标记当日成功。中断后复用已保存的筛选和解读；完整任务锁防止重叠。使用 `./schedule.sh --status` 查看状态，`./schedule.sh --check-network` 验证网络。定时日志为 `logs/scheduler.log`，状态为 `state/scheduler.json`。筛选上限可能造成当天覆盖不全，会在状态中报告，不能宣称处理了全部论文。

## 共享服务器资源限制

`run.sh`、`daily.sh`、`schedule.sh` 均自动经过 `limited.py`，子任务继承限制，不重复嵌套。无需管理员权限，不修改其他用户的进程或系统级配置。

- CPU nice=15，磁盘 I/O 为 idle；整个工作进程组绑定到一个允许使用的逻辑核，每200ms周期只运行50ms，持续CPU吞吐上限约0.25核（另有少量监控开销）。这是进程组占空比限制，不冒充内核cgroup quota。
- 每进程虚拟地址空间 RLIMIT_AS 硬上限256MiB；每200ms采样进程树RSS，合计超过256MiB则终止本任务。合计RSS监控不是瞬时内核硬上限，短暂峰值可能在采样间隔内出现。
- 单进程累计CPU时间上限300秒，任务最长2小时；监测到进程树超过16个进程则终止。不会设置影响同账号其他任务的 RLIMIT_NPROC。不使用GPU。
- 该方案不要求向用户服务委派CPU/内存cgroup控制器。

测量完整本地流程：`python3 limited.py --report logs/full-profile.json -- bash daily.sh --no-publish`。报告记录任务CPU秒、监控CPU秒、耗时、采样峰值进程树内存、单进程峰值和退出状态。该命令会按当前额度真实筛选和解读，可能产生API费用。

2026-12-11 在 Linux 环境的真实增量全流程实测：采集385篇当天new/v1公告，新判断61篇摘要、新生成7篇解读，随后构建与发布前检查（未推送）。

| 指标 | 实测 |
|---|---|
| 总耗时 | 299.548秒 |
| 业务CPU时间 | 2.940秒 |
| 监控CPU时间 | 1.558秒 |
| 平均CPU（合计，相对一个逻辑核） | 约1.50% |
| 业务进程树RSS采样峰值 | 34.36MiB |
| 单个业务进程RSS峰值 | 30.65MiB |
| 监控进程RSS运行中快照 | 约12MiB，非峰值 |
| 同时业务进程数采样峰值 | 3 |
| 结果 | 退出码0，无超限 |

原始测量日志保存在部署环境的私有 `logs/` 目录，不随源码公开。这是已有缓存基础上的一次真实增量运行，并非首次300篇全部重算的压力测试。模型响应耗时会变化，实测值不等于资源上限。

发布默认关闭：调度任务运行本地流程和公开产物检查。首次部署完成后，在私有环境设置 `PAPERBOT_PUBLISH=1` 才开启自动发布；调度器不会自行创建仓库。

`daily.sh` 对整个任务加锁，`paperbot.py` 另对数据写入加锁，JSON 原子保存。日报存到 `data/reports/YYYY-MM-DD.md`（当天当前快照），网页可下载 `latest-report.md`。失败的采集不会覆盖已发布网站；部分解读失败仍可构建并发布已完成内容，必须在任务报告中注明。

发布前运行 `python3 publish.py --dry-run`：仅允许 8 个明确的静态文件，检查常见凭据模式。不能据此保证所有内容绝对安全，首次发布还需人工查看。

首次设置：创建公开仓库 AIprogrammer/paper-bot；源码正常提交 main；运行发布脚本生成 gh-pages；GitHub Settings → Pages → Deploy from a branch → gh-pages → /(root)。

每日数据不提交 main。`publish.py` 在独立临时目录生成 **gh-pages 单快照提交**，用精确 `--force-with-lease` 更新仅承载生成产物的 gh-pages，保留 main 的源码历史。gh-pages 旧网页快照不作为持久历史保留，日报归档留在部署环境的私有数据目录。内容无变化跳过发布。不要手动在 gh-pages 维护源码。

## 社区数据库

`backend/schema.sql` 仅对新 Supabase 项目初始化一次。前端 `web/community.json` 只含公开 URL 和 publishable key；RLS 限制用户只能操作自己的投票及投稿，匿名只读取论文目录和聚合票数。

GitHub OAuth 的 Site URL 和 Redirect URLs 需要包含正式页面与 `http://localhost:8787/`。客户端密钥只保存在 Supabase 控制台。首次授权会申请只读邮箱信息。

新增论文点赞必须先同步可信目录。服务器私有环境可额外配置 `SUPABASE_SECRET_KEY`（server secret 或 service_role），再运行 `./run.sh community-sync`。它绝不能进入前端。未配置时每日脚本明确报告同步待配置，未同步论文的点赞按钮禁用，已有目录继续可用。投稿保存为 pending，不自动当作已审核；审核后导入阅读库的管理员工作流尚待完善。

## 目录与验证

| 路径 | 用途 |
|---|---|
| paperbot.py / research.py / relevance.py / backfill.py | 采集、语义筛选、解读、回补、构建 |
| config.json | 公开研究配置 |
| run.sh / daily.sh / schedule.sh / scheduled.py / publish.py | 私有配置加载、每日任务、服务器独立调度与断网重试、发布 |
| community_sync.py / backend/ | 社区目录同步与 SQL |
| web/ | 原创页面源码 |
| data/papers/ / data/reports/ | 私有工作目录内的论文数据、日报；不提交源码仓库 |
| cache/ / state/ / logs/ | 缓存、覆盖点与锁、运行日志；不发布 |
| dist/ | 允许公开的网页产物 |
| tests/ | 筛选、指标缺失处理、链接安全测试 |

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile paperbot.py research.py backfill.py publish.py community_sync.py
bash -n run.sh daily.sh
python3 publish.py --dry-run
```
