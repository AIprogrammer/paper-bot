# Paper Bot

每日追踪机器人操作、动作条件世界模型、动作跟随、反事实评估与布料操作，生成中文论文解读。

**[在线阅读](https://aiprogrammer.github.io/paper-bot/)** · [个人主页](https://aiprogrammer.github.io/)

## 更新规则

- GPT-6.1 Terra 根据标题和摘要筛选，每天最多 300 篇，含补更。初筛用 none，解读用 medium。
- 仅收录高相关论文，每个原始日期目标 **30–50 篇**，不足不补。研究匹配度优先，同分再看关注度和新旧。
- 每天精选 **最多 10 篇**，研究价值至少 45 分。旧数据按已有主题估算优先级。手动与定时运行共享每天 10 次尝试。
- 断网后从检查点补抓漏日论文。有积压时预留 20% 名额补更，当天不足时继续补更，不重复解读，失败尝试也计入当天额度。
- 今日论文和今日解读只展示北京时间当天首发。历史论文汇总全部收录和补更，历史解读只展示已有解读的论文。日期范围包含首尾两天，按列表标注的日期筛选。
- 外部热度指标缺失时显示待采集；AI 解读未经人工逐项复核。

## 运行

需要 Linux、Python 3.8+、Git，以及 OpenAI API。

```bash
git clone https://github.com/AIprogrammer/paper-bot.git
cd paper-bot
./daily.sh --no-publish       # 采集、筛选、解读与构建
./run.sh build               # 仅重新构建，不调用模型
python3 -m http.server 8787 --bind 127.0.0.1 --directory dist
```

浏览 http://localhost:8787/ ，不要直接打开 HTML 文件。

私有配置放在 `~/.config/paper-bot/openai.env`，权限设为 `600`：

```bash
export OPENAI_API_KEY='your-api-key'
export PAPERBOT_PUBLISH=1  # 开启自动发布前先配置自己的仓库与 Pages
```

通过用户 cron 每 30 分钟运行项目的 `schedule.sh`。采集与补抓独立于 OpenAI，恢复联网后自动处理积压。每轮独立构建和发布，失败的阶段下轮重试。检查点、缓存和日志留在私有目录。任务使用低优先级、约 0.25 核节流、每进程 256 MiB 虚拟内存硬限制及进程树内存采样保护，不使用 GPU。

## 费用

运行 `python3 billing.py` 查看本月用量、预留与余额。按北京时间自然月限制 **25 美元**，仅覆盖本实例。调用前按保守上限预留，余额不足暂停模型调用，采集和发布继续。超时或缺失用量时保留预留，避免重复消费。

私有账本 `state/usage-YYYY-MM.json` 保存 API 返回的 usage，按[标准价格](https://developers.openai.com/api/docs/models/gpt-6.1-terra)折算。每百万输入、缓存读取、缓存写入、输出分别为 1、0.05、1.25、5 美元。推理已含在输出中。以服务商账单为准。

## 发布与目录

源码放在 `main`；网页自动更新只写 `gh-pages`，机器人身份、单快照、内容无变化不提交。不会累积每日提交历史或计入个人贡献，但 GitHub 的部署与推送活动仍可能可见。

| 目录 | 内容 |
|---|---|
| `web/` | 前端源码 |
| `backend/` | [Supabase 登录、点赞与投稿配置](backend/README.md) |
| `data/` | 论文与日报，不提交 Git |
| `cache/`、`state/`、`logs/` | 私有运行数据 |
| `dist/` | 生成的公开网页 |

配置研究方向及额度：`config.json`。发布检查：`python3 publish.py --dry-run`。测试：`python3 -m unittest discover -s tests`。
