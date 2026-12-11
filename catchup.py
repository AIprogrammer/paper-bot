"""Checkpointed recovery of original submissions; never invent announcement dates."""
import datetime as dt
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

NS = {'a': 'http://www.w3.org/2005/Atom'}

def recover_missed(root, fetch, save, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    target = now.replace(hour=0, minute=0, second=0, microsecond=0)
    checkpoint = root/'state/catchup.json'
    state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
    if not state:
        scheduler = root/'state/scheduler.json'
        previous = json.loads(scheduler.read_text()) if scheduler.exists() else {}
        day = previous.get('last_success_date')
        start = dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc) if day else target
        state = {'through': (start-dt.timedelta(days=3)).isoformat()}
    start = dt.datetime.fromisoformat(state['through'])
    if start >= target:
        return {**state, 'complete': True}
    end = dt.datetime.fromisoformat(state['window_end']) if state.get('window_end') else min(start+dt.timedelta(days=3), target)
    offset = state.get('offset', 0)
    query = '(cat:cs.RO OR cat:cs.CV OR cat:cs.LG) AND submittedDate:[%s TO %s]' % ((start-dt.timedelta(days=3)).strftime('%Y%m%d%H%M'), end.strftime('%Y%m%d%H%M'))
    # One page per check bounds recovery work; the next check resumes this cursor.
    params = {'search_query': query, 'sortBy': 'submittedDate', 'sortOrder': 'ascending', 'start': offset, 'max_results': 100}
    time.sleep(3)
    entries = ET.fromstring(fetch('https://export.arxiv.org/api/query?'+urllib.parse.urlencode(params))).findall('a:entry', NS)
    for entry in entries:
        match = re.search(r'(\d{4}\.\d{4,5})(v\d+)', entry.findtext('a:id', '', NS))
        if not match: raise RuntimeError('Invalid recovery feed; checkpoint retained')
        pid, version = match.groups()
        path = root/'data/papers'/(pid+'.json')
        if path.exists(): continue  # Never rewrite an existing paper or re-read revisions.
        if version != 'v1':
            time.sleep(3)
            original = ET.fromstring(fetch('https://export.arxiv.org/api/query?id_list='+pid+'v1')).findall('a:entry', NS)
            if len(original)!=1 or not original[0].findtext('a:id','',NS).endswith(pid+'v1'):
                raise RuntimeError('Original version unavailable; checkpoint retained')
            entry = original[0]
        published = entry.findtext('a:published', '', NS)
        stamp = dt.datetime.fromisoformat(published.replace('Z','+00:00'))
        if stamp.tzinfo is None: raise RuntimeError('Missing submission timezone')
        save(path, {'id':pid, 'version':'v1', 'title':' '.join(entry.findtext('a:title','',NS).split()),
            'abstract':' '.join(entry.findtext('a:summary','',NS).split()),
            'authors':', '.join(a.findtext('a:name','',NS) for a in entry.findall('a:author',NS)),
            'published_at':published, 'release_date':None, 'announcement_type':'recovered',
            'catchup':True, 'date':now.date().isoformat(), 'date_label':'补更收录',
            'url':'https://arxiv.org/abs/'+pid+'v1', 'metrics':{}, 'topics':[], 'note':None})
    if len(entries)<100:
        state = {'through':end.isoformat(), 'complete':end>=target}
    else:
        state = {'through':start.isoformat(), 'window_end':end.isoformat(), 'offset':offset+100, 'complete':False}
    save(checkpoint, state)
    return state
