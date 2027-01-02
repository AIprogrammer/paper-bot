"use strict";
let papers = [];
let collectionStatus = {};
let community = null;
let communityCatalog = new Set();
function releaseToday() {
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(p=>[p.type,p.value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}
async function refreshVotes() {
  const counts = await community.counts();
  for (const paper of papers) paper.community_votes = counts[paper.id] || 0;
}
const byId = id => document.getElementById(id);
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function link(text, url) {
  const node = element("a", text);
  if (/^(https:\/\/|#)/.test(url)) node.href = url;
  return node;
}
function resources(paper) {
  const box = element("p", undefined, "links");
  box.append(link("arXiv ↗", paper.url), link("PDF ↗", "https://arxiv.org/pdf/" + paper.id), link("alphaXiv ↗", "https://www.alphaxiv.org/abs/" + paper.id));
  for (const resource of paper.resources || []) {
    const node = link(resource.url.includes('github.com') ? '代码候选 ↗' : '项目/数据 ↗', resource.url);
    node.title = resource.status;
    box.append(node);
  }
  return box;
}
function render() {
  const route = new URLSearchParams(location.hash.slice(1));
  const id = route.get("paper");
  const popular = route.get("view") === "popular";
  const view = route.get('view') === 'catchup' ? 'history' : route.get('view') || 'readings';
  const archive = view === 'archive' || view === 'history';
  const readings = view === 'readings' || view === 'archive';
  const today = releaseToday();
  for (const name of ['since','until']) {
    const value = (archive || popular) ? route.get(name) || '' : '';
    if (byId(name).value !== value) byId(name).value = value;
  }
  for (const a of document.querySelectorAll('nav [data-view]')) {
    const target = new URLSearchParams({view:a.dataset.view});
    if (['archive','history'].includes(a.dataset.view)) {
      for (const name of ['since','until']) if (byId(name).value) target.set(name,byId(name).value);
    }
    a.href = '#'+target;
    if (a.dataset.view === view) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  }
  const submitting = route.get("view") === "submit";
  byId("submit").hidden = !submitting;
  byId("library").hidden = Boolean(id) || submitting;
  byId("detail").hidden = !id;
  byId("sort").disabled = popular;
  document.querySelector(".intro").hidden = Boolean(id) || submitting;
  document.querySelector(".intro h1").textContent = popular ? 'Popular Papers' : (archive ? '历史' : '今日') + (readings ? '解读' : '论文');

  if (submitting) return;
  if (id) {
    const box = byId("detail");
    route.delete('paper');
    box.replaceChildren(link("← 返回论文列表", "#"+route));
    const paper = papers.find(item => item.id === id);
    if (!paper) { box.append(element("p", "未找到这篇论文。")); return; }
    box.append(element("h1", paper.title), element("p", paper.authors, "meta"), resources(paper));
    const sections = {summary:"核心概述",relevance:"与研究方向的联系",method:"算法框架",training:"训练流程",inference:"推理流程",datasets:"数据集与评测",results:"效果对比",physical_alignment:"物理一致性",limitations:"局限",revision:"版本说明"};
    if (!paper.note) {
      box.append(element("p", "全文解读待生成。以下为来源摘要。", "meta"), element("p", paper.abstract));
    } else {
      for (const [key, title] of Object.entries(sections)) {
        if (!paper.note[key]) continue;
        const section = element("section");
        section.append(element("h2", title), element("p", paper.note[key], "note"));
        box.append(section);
        const steps = paper.note[key + '_flow'];
        if (Array.isArray(steps)) {
          const flow = element('ol', undefined, 'flow');
          flow.setAttribute('aria-label', title + '步骤图');
          for (const step of steps) flow.append(element('li', step));
          box.append(flow);
        }
      }
      box.append(element('p', (paper.note.review_status || 'AI 生成，待复核') + (paper.note.truncated ? ' · 全文输入有截断' : ''), 'meta'));
      box.append(link("解读依据 · arXiv 全文", paper.note.source));
    }
    return;
  }
  const query = byId("search").value.trim().toLowerCase();
  const topic = byId("topic").value;
  const since = byId("since").value;
  const mode = popular ? "votes" : byId("sort").value;
  const until = byId("until").value;
  const invalid = since && until && since > until;
  const visible = papers.filter(paper => {
    if (invalid) return false;
    if (!archive && !popular && !(paper.release_date===today && paper.announcement_type==='new' && paper.version==='v1')) return false;
    if (readings && !paper.note) return false;
    if (popular && !(paper.community_votes > 0)) return false;
    if (topic && !paper.topics.includes(topic)) return false;
    const date = paper.release_date || paper.date;
    if ((since && !(date >= since)) || (until && !(date <= until))) return false;
    return [paper.title,paper.authors,paper.abstract].join(' ').toLowerCase().includes(query);
  });
  visible.sort((a,b) => {
    if (mode === 'research') return (b.research_value||0)-(a.research_value||0) || b.score.lower-a.score.lower || b.id.localeCompare(a.id);
    if (mode === "votes") return (b.community_votes || 0) - (a.community_votes || 0) || b.date.localeCompare(a.date);
    if(mode === "date") return b.date.localeCompare(a.date) || b.id.localeCompare(a.id);
    const value = paper => mode === "score" ? paper.score.lower : (paper.metrics[mode] ?? -1);
    return value(b)-value(a) || b.date.localeCompare(a.date);
  });
  byId("status").textContent = visible.length + " 篇当前结果 · " + (archive || popular ? '历史累计' : releaseToday()+' 北京时间首发公告') + " · 大模型依据标题和摘要判定，非人工审稿";
  if (!archive && !popular && collectionStatus.release_date===releaseToday()) byId('status').textContent += ` · 今日语义筛选 ${collectionStatus.screened_today || 0}/${collectionStatus.today_candidates || 0}`;
  if (!archive && !popular && !visible.length) byId('status').textContent='当前筛选下暂无结果，可查看历史论文或历史解读。';
  if (popular && !visible.length) byId("status").textContent = community
    ? "当前筛选范围内暂无获得社区点赞的论文。"
    : "共享点赞服务尚未配置，暂无社区排名。";
  if (since || until) byId('status').textContent += ' · '+(since || '最早')+' 至 '+(until || '最新');
  if (invalid) byId('status').textContent='起始日期不能晚于结束日期，请调整日期范围。';
  byId("papers").replaceChildren();
  for (const paper of visible) {
    const row = element("article", undefined, "paper");
    const body = element("div");
    const title = element("h2");
    const detail = new URLSearchParams(route);
    detail.set('paper',paper.id);
    title.append(link(paper.title, '#'+detail));
    body.append(link(paper.note ? '阅读中文解读 →' : '查看摘要', '#'+detail));
    body.append(element('p',(paper.estimated_value ? '高相关 · ' : '研究匹配度 '+paper.research_value+'/100 · ')+(paper.relevance?.reason || ''),'meta'));
    body.append(element("span", paper.topics.join(" · "), "tags"), title, element("p", paper.authors, "meta"), element("p", paper.date_label + " " + paper.date, "meta"), element("p", paper.note?.summary || paper.abstract.slice(0,260), "abstract"), resources(paper));
    const score = element("div", undefined, "score");
    score.append(element("strong", paper.score.coverage ? paper.score.lower + "–" + paper.score.upper : "待采集"), element("span", "关注度 · 覆盖 " + paper.score.coverage + "%"));
    const vote = element("button", community ? "♡ " + (paper.community_votes || 0) + " · 点赞/取消" : "♡ 点赞");
    vote.type = "button";
    vote.disabled = !community || !communityCatalog.has(paper.id);
    vote.title = community ? (communityCatalog.has(paper.id) ? "每个 GitHub 账号一票" : "论文目录正在同步，暂不能点赞") : "共享点赞服务待接入";
    vote.addEventListener("click", async () => {
      vote.disabled = true;
      try { await community.vote(paper.id); await refreshVotes(); render(); }
      catch (error) { byId("status").textContent = error.message; vote.disabled = false; }
    });
    score.append(vote);
    row.append(body, score);
    byId("papers").append(row);
  }
}
byId("filters").addEventListener("submit", event => event.preventDefault());
function applyFilters(event) {
  const route = new URLSearchParams(location.hash.slice(1));
  if (['since','until'].includes(event.target.id)) {
    const view = route.get('view') || 'readings';
    if (view==='papers' || view==='readings') route.set('view',view==='papers'?'history':'archive');
    for (const name of ['since','until']) {
      if (byId(name).value) route.set(name,byId(name).value);
      else route.delete(name);
    }
    history.replaceState(null,'','#'+route);
  }
  render();
}
byId("filters").addEventListener("input", applyFilters);
byId("filters").addEventListener("change", applyFilters);
byId("reset").addEventListener("click", () => {
  byId("filters").reset();
  const route = new URLSearchParams(location.hash.slice(1));
  route.delete('since');
  route.delete('until');
  history.replaceState(null,'','#'+route);
  render();
});
window.addEventListener("hashchange", render);
byId("theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme !== "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  try { localStorage.setItem("paperbot-theme", dark ? "dark" : "light"); } catch {}
});
try {
  document.documentElement.dataset.theme = localStorage.getItem("paperbot-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const draft = JSON.parse(localStorage.getItem("paperbot-submission") || "{}");
  byId("paper-url").value = draft.url || "";
  byId("reason").value = draft.reason || "";
} catch {}
byId("submission").addEventListener("submit", async event => {
  event.preventDefault();
  const url = byId("paper-url").value.trim();
  if (!byId("reason").value.trim()) {
    byId("submission-status").textContent = "请填写推荐理由。";
    return;
  }
  if (!/^https:\/\/arxiv.org\/abs\/\d{4}\.\d{4,5}(v\d+)?$/.test(url)) {
    byId("submission-status").textContent = "请填写有效的 arXiv abs 论文链接。";
    return;
  }
  if (community) {
    const button = event.target.querySelector("button");
    button.disabled = true;
    try {
      const id = url.match(/abs\/(\d{4}\.\d{4,5})/)[1];
      await community.submit(id, byId("reason").value.trim());
      byId("submission-status").textContent = "推荐已提交，等待审核。";
    } catch(error) { byId("submission-status").textContent = error.message; }
    finally { button.disabled = false; }
    return;
  }
  try {
    localStorage.setItem("paperbot-submission", JSON.stringify({url, reason: byId("reason").value.trim()}));
    byId("submission-status").textContent = "草稿已保存在当前浏览器，尚未提交到公共阅读库。";
  } catch { byId("submission-status").textContent = "浏览器无法保存草稿，请保留输入内容。"; }
});
fetch("./papers.json").then(response => {if(!response.ok) throw Error(); return response.json();}).then(async data => {
  papers=data.papers;
  collectionStatus=data.status || {};
  render();
  try {
    const integration = await import("./community.js?v=3");
    community = await integration.connect();
    if (community) {
      const account = await community.account();
      const login = element("button", account ? "退出登录" : "GitHub 登录");
      login.type = "button";
      login.addEventListener("click", async () => {
        login.disabled = true;
        try {
          if (account) { await community.logout(); location.reload(); }
          else await community.login();
        } catch (error) {
          byId("status").textContent = error.message;
          byId("submission-status").textContent = error.message;
          login.disabled = false;
        }
      });
      document.querySelector("nav").append(login);
      byId("submission").querySelector("button").textContent = "提交推荐";
      byId("submission-status").textContent = account ? "已登录 GitHub，可以提交推荐。" : "登录 GitHub 后可以推荐论文。";
      await refreshVotes();
      communityCatalog = await community.catalog();
      render();
    }
  } catch { byId("status").textContent += " · 社区服务暂不可用"; }
}).catch(() => {byId("status").textContent="论文数据暂时无法读取，请刷新重试。";});
