"""Independent, standard-library paper collection and static publication pipeline."""
import argparse
import datetime as dt
import fcntl
import hashlib
import html
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from research import TZ, PROMPT, ResourceReader, reading_fields, is_research_resource
from backfill import recover
from relevance import screen_all, current as relevance_current, latest_key
from releases import release_date, eligible, readable, today
from catchup import recover_missed

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=str(path.parent), delete=False) as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        temporary = file.name
    os.replace(temporary, path)


def fetch(url, payload=None, headers=None):
    request = urllib.request.Request(url, data=payload, headers=headers or {"User-Agent": "PaperBot/0.1 academic research"})
    # The configured API proxy applies to OpenAI only. Public paper sources use
    # the server's normal egress (or an explicitly configured separate proxy).
    proxy = os.environ.get('HTTPS_PROXY') if url.startswith('https://api.openai.com/') else os.environ.get('PAPERBOT_SOURCE_PROXY')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({'https':proxy} if proxy else {}))
    for attempt in range(3):
        try:
            with opener.open(request, timeout=90) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError("Source returned HTTP %s" % error.code) from None
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("Source unavailable")


def collect():
    raw = fetch("https://rss.arxiv.org/rss/cs.RO+cs.CV+cs.LG")
    feed = ET.fromstring(raw)
    feed_stamp=feed.findtext('.//channel/pubDate')
    feed_day=release_date(feed_stamp)
    count = 0
    for item in feed.findall(".//item")[:CONFIG["max_candidates"]]:
        link = item.findtext("link", "")
        match = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", link)
        if not match:
            continue
        title = item.findtext("title", "")
        description = html.unescape(re.sub("<[^>]*>", " ", item.findtext("description", "")))
        abstract = description.split('Abstract:', 1)[-1].strip()
        topics, priority = [], 0
        paper_id = match.group(1)
        path = ROOT / "data/papers" / (paper_id + ".json")
        previous = json.loads(path.read_text()) if path.exists() else {}
        version_match = re.search(re.escape(paper_id) + r'(v\d+)', description + ' ' + link)
        version = version_match.group(1) if version_match else previous.get('version', 'v1')
        announcement = re.search(r'Announce Type:\s*(\S+)', description)
        kind=item.findtext('{http://arxiv.org/schemas/atom}announce_type') or (announcement.group(1) if announcement else 'unknown')
        stamp=item.findtext('pubDate') or feed_stamp
        day=release_date(stamp)
        if kind!='new' or version!='v1' or not day or day>today(): continue
        record = dict(previous)
        record.update({
            "id": paper_id, "title": title, "abstract": abstract.strip(),
            "authors": item.findtext("{http://purl.org/dc/elements/1.1/}creator", ""),
            "date": previous.get("date", dt.datetime.now(TZ).date().isoformat()),
            "catchup": False, "version": version, "announcement_type": kind, "release_date":day,
            "announcement_date": item.findtext('pubDate') or feed.findtext('.//channel/pubDate') or feed.findtext('.//channel/lastBuildDate'),
            "priority": priority,
            "date_label": "首次收录", "topics": topics,
            "url": "https://arxiv.org/abs/" + paper_id + version,
            "metrics": previous.get("metrics", {}),
            "note": previous.get("note") if previous.get('version') == version else None,
            "resources": previous.get('resources', []),
        })
        save(path, record)
        count += 1
    save(ROOT / "data/status.json", {"collected_at": dt.datetime.now(dt.timezone.utc).isoformat(), "matched": count, "coverage": "北京时间当天 RSS 首发公告（new/v1），不含修订或跨列", "feed_date":feed_stamp,'release_date':feed_day,'release_ready':feed_day==today(),'eligible_ids':count})
    return count


class TextReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("p", "h1", "h2", "h3", "tr", "figcaption"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def analyze(paper):
    key = os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("OPENAI_MODEL")
    if not key or not model:
        raise RuntimeError("Set OPENAI_API_KEY and OPENAI_MODEL in the private server environment")
    source_url = "https://arxiv.org/html/" + paper["id"] + paper.get('version', 'v1')
    source = fetch(source_url).decode()
    resources = ResourceReader(source_url)
    resources.feed(source)
    paper['resources'] = [{'url': url, 'status': '原文链接，代码内容及许可证尚未核实'} for url in resources.links[:12]]
    reader = TextReader()
    reader.feed(source)
    full_text = " ".join(reader.parts)
    if len(full_text) < 1500:
        raise RuntimeError('Full text too short; reading remains pending')
    text = full_text[:CONFIG["max_source_characters"]]
    instructions = PROMPT.format(focus=CONFIG['research_focus'])
    digest = hashlib.sha256((model + source_url + text + instructions).encode()).hexdigest()
    cache = ROOT / "cache" / (digest + ".json")
    if cache.exists():
        return json.loads(cache.read_text())
    fields = reading_fields()
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    payload = {
        "model": model, "store": False, "max_output_tokens": CONFIG["max_output_tokens"],
        "instructions": instructions,
        "input": '标题：' + paper['title'] + '\n版本：' + paper.get('version','未知') + '\n全文是否截断：' + str(len(full_text)>len(text)) + '\n' + text,
        "text": {"format": {"type": "json_schema", "name": "paper_reading", "strict": True, "schema": schema}},
    }
    response = json.loads(fetch("https://api.openai.com/v1/responses", json.dumps(payload).encode(), {"Authorization": "Bearer " + key, "Content-Type": "application/json"}))
    if response.get("status") != "completed":
        raise RuntimeError("Model response incomplete; paper remains pending")
    output = "".join(content.get("text", "") for item in response.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text")
    note = json.loads(output)
    if set(note) != set(fields) or not all(isinstance(note[k], list) and all(isinstance(v,str) for v in note[k]) if spec['type']=='array' else isinstance(note[k],str) for k,spec in fields.items()):
        raise RuntimeError("Invalid reading schema")
    note["model"] = model
    note["source"] = source_url
    note['truncated'] = len(full_text)>len(text)
    note['review_status'] = 'AI 生成，未经人工逐项复核'
    note["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save(cache, note)
    return note


def score(metrics):
    weights = {"alphaxiv": (0.25, 100), "huggingface": (0.25, 100), "github": (0.30, 1000), "citations": (0.20, 100)}
    total, coverage = 0, 0
    for name, (weight, cap) in weights.items():
        value = metrics.get(name)
        if isinstance(value, (int, float)) and value >= 0 and math.isfinite(value):
            total += weight * min(1, math.log1p(value) / math.log1p(cap))
            coverage += weight
    return {"lower": round(total * 100, 1), "upper": round((total + 1 - coverage) * 100, 1), "coverage": round(coverage * 100)}


def missed(row, day):
    return bool(row.get('release_date') and row['release_date'] < day
                and eligible(row, row['release_date']) and not row.get('catchup')
                and not row.get('note') and (not row.get('relevance') or row.get('reading_queued')
                or row.get('screening_incomplete')))


def research_value(p):
    result = p['relevance']
    if 'research_value' in result:
        return result['research_value']
    # Previously screened papers have semantic tags but no detailed rubric.
    topics = set(result.get('topics', []))
    return 45 + sum(weight for topic, weight in (
        ('动作条件世界模型', 15), ('动作跟随', 7), ('反事实评估', 8), ('布料操作', 10)
    ) if topic in topics)


def rank_key(p):
    return (research_value(p), score(p.get('metrics') or {})['lower'], latest_key(p))


def admitted(records, model):
    groups = {}
    for p in records:
        if not relevance_current(p, model) or p['relevance']['score'] != 3:
            continue
        date = p.get('release_date') or (p.get('published_at') or '')[:10] or p.get('date')
        groups.setdefault(date, []).append(p)
    for group in groups.values():
        yield from sorted(group, key=rank_key, reverse=True)[:50]


def reading_plan(records, ledger, day, model, limit):
    """Freeze daily top ten before excluding cached notes; share all entry points."""
    cap = min(10, CONFIG['max_readings'])
    if ledger.get('date') != day:
        candidates = [p for p in admitted(records, model) if readable(p, day)
                      and not (p.get('catchup') and p.get('note')) and research_value(p)>=45]
        candidates.sort(key=lambda p: (eligible(p, day), rank_key(p)), reverse=True)
        # Up to five strong matches, then expand only for outstanding papers.
        candidates = [p for i,p in enumerate(candidates)
                      if i < 5 or research_value(p)>=55 or 'research_value' not in p['relevance']]
        ledger = {'date': day, 'selected_ids': [p['id'] for p in candidates[:cap]],
                  'attempted_ids': []}
    # Include readings created before this policy, even if outside the new top ten.
    generated = set()
    for p in records:
        try:
            stamp = dt.datetime.fromisoformat((p.get('note') or {})['generated_at'])
            if stamp.astimezone(TZ).date().isoformat() == day: generated.add(p['id'])
        except (KeyError, ValueError):
            pass
    used = generated | set(ledger['attempted_ids'])
    remaining = max(0, cap - len(used))
    by_id = {p['id']: p for p in records}
    pending = [pid for pid in ledger['selected_ids'] if pid in by_id and pid not in used
               and not by_id[pid].get('note') and readable(by_id[pid], day)]
    return ledger, pending[:min(limit, remaining)], len(used)


def build():
    papers = []
    records = []
    daily_candidates=screened_today=0
    model=os.environ.get('OPENAI_MODEL',CONFIG['relevance_model'])
    for path in sorted((ROOT / "data/papers").glob("*.json")):
        record = json.loads(path.read_text())
        # Explicit public fields prevent private runtime settings reaching the site.
        model=os.environ.get('OPENAI_MODEL',CONFIG['relevance_model'])
        if eligible(record):
            daily_candidates+=1
            screened_today+=int(relevance_current(record,model))
        records.append(record)
    for record in admitted(records, model):
        record['priority']=record['relevance']['score']
        record['resources']=[r for r in record.get('resources',[]) if is_research_resource(r['url'])]
        paper = {field: record.get(field) for field in ("id", "title", "abstract", "authors", "date", "date_label", "topics", "url", "metrics", "note", "version", "announcement_type", "announcement_date", "resources", "priority", "published_at", "updated_at", "release_date", "catchup")}
        if record.get('release_date'):
            paper.update(date=record['release_date'], date_label='首发公告')
        elif record.get('catchup') and record.get('published_at'):
            paper.update(date=record['published_at'][:10], date_label='首次提交 (UTC)')
        paper['relevance']={k:record['relevance'][k] for k in ('score','reason','topics','model','basis')}
        paper['topics']=paper['relevance']['topics']
        paper['research_value']=research_value(record)
        paper['estimated_value']='research_value' not in record['relevance']
        paper['latest_key']=latest_key(record)
        paper["score"] = score(paper["metrics"] or {})
        paper['focus_reason'] = paper['relevance']['reason'] if paper['relevance']['score']==3 else ''
        papers.append(paper)
    destination = ROOT / "dist"
    destination.mkdir(exist_ok=True)
    for path in (ROOT / "web").iterdir():
        if path.is_file() and not path.name.startswith('.'):
            shutil.copy2(str(path), str(destination / path.name))
    status_path = ROOT / 'data/status.json'
    status = json.loads(status_path.read_text()) if status_path.exists() else {}
    status.update(today_candidates=daily_candidates,screened_today=screened_today)
    save(destination / "papers.json", {"papers": papers, "status": status, "built_at": dt.datetime.now(dt.timezone.utc).isoformat()})
    daily_papers=[p for p in papers if eligible(p)]
    report = ['# 论文日报 · ' + dt.datetime.now(TZ).date().isoformat(), '', '覆盖：' + status.get('coverage','未知') + '；时区 Asia/Shanghai。', '', '当天相关首发 %d 篇，高相关中文解读 %d 篇。' % (len(daily_papers), sum(bool(p['note']) and p['relevance']['score']==3 for p in daily_papers)), '']
    for p in sorted(papers, key=lambda p: (p['research_value'],p['score']['lower'],p['id']), reverse=True):
        if not p['note'] or p['relevance']['score']!=3 or not eligible(p): continue
        report += ['## ' + p['title'], p['url'], '']
        for k,v in p['note'].items():
            if k in reading_fields(): report += ['### ' + k, '\n'.join('- '+x for x in v) if isinstance(v,list) else v, '']
    report_dir = ROOT / 'data/reports'
    report_dir.mkdir(exist_ok=True)
    (report_dir / (dt.datetime.now(TZ).date().isoformat()+'.md')).write_text('\n'.join(report))
    shutil.copy2(str(report_dir / (dt.datetime.now(TZ).date().isoformat()+'.md')), str(destination / 'latest-report.md'))
    (destination / ".nojekyll").touch()
    print("Built %d papers" % len(papers))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("collect", "screen", "analyze", "build", "update", "backfill", "recover"))
    parser.add_argument('--limit', type=int, default=CONFIG['max_readings'])
    args = parser.parse_args()
    if not 0 <= args.limit <= CONFIG['max_readings']:
        parser.error('--limit must be between 0 and configured max_readings')
    (ROOT / "state").mkdir(exist_ok=True)
    with (ROOT / "state/run.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        coverage = None
        if args.command=='backfill':
            try:
                coverage = recover(ROOT,CONFIG,fetch,save)
                print('Backfill matched %d papers' % coverage['matched'], flush=True)
            except Exception as error:
                save(ROOT/'state/backfill-error.json',{'error':str(error) if isinstance(error,RuntimeError) else type(error).__name__,'at':dt.datetime.now(dt.timezone.utc).isoformat()})
                print('Backfill incomplete; checkpoint preserved (%s)' % type(error).__name__,flush=True)
                if args.command=='backfill': raise SystemExit(1)
        if args.command in ("collect", "update"):
            print("Collected %d matching papers" % collect())
        if args.command in ('recover', 'update'):
            try:
                recover_missed(ROOT, fetch, save)
                (ROOT/'state/catchup-error.json').unlink(missing_ok=True)
            except Exception as error:
                save(ROOT/'state/catchup-error.json', {'error_type':type(error).__name__})
                print('Catch-up pending; checkpoint retained', flush=True)
                if args.command == 'recover': raise SystemExit(75)
        if args.command in ('screen','analyze','update'):
            # Keep yesterday's unscreened RSS entries in the queue, with their original date.
            for path in (ROOT/'data/papers').glob('*.json'):
                row = json.loads(path.read_text())
                if missed(row, today()):
                    row['catchup'] = True
                    save(path, row)
            screening = screen_all(ROOT,CONFIG,fetch,save)
            if screening['failed']:
                if args.command == 'update': build()
                raise SystemExit(75)
        if args.command in ("analyze", "update"):
            records = []
            paths = {}
            for path in (ROOT / 'data/papers').glob('*.json'):
                paper = json.loads(path.read_text())
                records.append(paper)
                paths[paper['id']] = path
            ledger_path = ROOT / 'state/daily-readings.json'
            ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
            ledger, pending, used = reading_plan(records, ledger, today(),
                os.environ.get('OPENAI_MODEL', CONFIG['relevance_model']), args.limit)
            # Wait for a nonempty screened candidate set before freezing today's list.
            if ledger['selected_ids']:
                save(ledger_path, ledger)
                for record in records:
                    if eligible(record) and record.get('screening_incomplete'):
                        record.pop('screening_incomplete')
                        save(paths[record['id']], record)
                for pid in pending:
                    queued = json.loads(paths[pid].read_text())
                    queued['reading_queued'] = True
                    save(paths[pid], queued)
            failures = attempts = 0
            for pid in pending:
                if today() != ledger['date']: break
                path = paths[pid]
                paper = json.loads(path.read_text())
                # Reserve before any request: crashes/failures cannot spend twice.
                attempts += 1
                ledger['attempted_ids'].append(pid)
                save(ledger_path, ledger)
                try:
                    paper["note"] = analyze(paper)
                    save(path, paper)
                    print('Read ' + paper['id'], flush=True)
                except Exception as error:
                    failures += 1
                    if isinstance(error, (urllib.error.URLError, TimeoutError)): break
                    print("Reading pending for %s (%s)" % (paper["id"], str(error) if isinstance(error,RuntimeError) else type(error).__name__), flush=True)
            save(ROOT / 'state/last-analysis.json', {'failed':failures,'attempted':attempts,
                 'daily_used_before_run':used,'selected_ids':ledger['selected_ids'],
                 'policy':'today-top10-score','failure_retry':'disabled for token budget'})
        if args.command in ("build", "update"):
            build()
        if coverage:
            if args.command=='backfill': build()
            save(ROOT/'state/coverage.json',coverage)
            (ROOT/'state/backfill-error.json').unlink(missing_ok=True)


if __name__ == "__main__":
    main()
