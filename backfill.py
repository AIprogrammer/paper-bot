"""Bounded, serial arXiv API recovery after missed RSS announcements."""
import datetime as dt
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from research import TZ

def recover(root, config, fetch, save):
    state_path=root/'state/coverage.json'
    old=json.loads(state_path.read_text()) if state_path.exists() else {}
    now=dt.datetime.now(dt.timezone.utc)
    since=dt.datetime.fromisoformat(old['through'])-dt.timedelta(days=1) if old.get('through') else now-dt.timedelta(days=3)
    ns={'a':'http://www.w3.org/2005/Atom'}
    found=0
    for start in range(0,5000,200):
        query='(cat:cs.RO OR cat:cs.CV OR cat:cs.LG) AND lastUpdatedDate:[%s TO %s]' % (since.strftime('%Y%m%d%H%M'),now.strftime('%Y%m%d%H%M'))
        url='https://export.arxiv.org/api/query?'+urllib.parse.urlencode({'search_query':query,'sortBy':'lastUpdatedDate','sortOrder':'descending','start':start,'max_results':200})
        time.sleep(3)
        feed=ET.fromstring(fetch(url))
        entries=feed.findall('a:entry',ns)
        for entry in entries:
            identifier=entry.findtext('a:id','',ns)
            match=re.search(r'(\d{4}\.\d{4,5})(v\d+)',identifier)
            if not match: raise RuntimeError('Unexpected arXiv API entry; coverage not advanced')
            title=' '.join(entry.findtext('a:title','',ns).split())
            abstract=' '.join(entry.findtext('a:summary','',ns).split())
            topics,priority=[],0
            pid,version=match.groups()
            path=root/'data/papers'/(pid+'.json')
            record=json.loads(path.read_text()) if path.exists() else {}
            note=record.get('note') if record.get('version')==version else None
            record.update(id=pid,version=version,title=title,abstract=abstract,topics=topics,priority=priority,note=note,
                authors=', '.join(a.findtext('a:name','',ns) for a in entry.findall('a:author',ns)),
                date=record.get('date',dt.datetime.now(TZ).date().isoformat()),date_label='首次收录',
                url='https://arxiv.org/abs/'+pid+version,metrics=record.get('metrics',{}),
                updated_at=entry.findtext('a:updated','',ns),published_at=entry.findtext('a:published','',ns),
                discovery='arXiv API lastUpdatedDate 回补')
            save(path,record); found+=1
        if len(entries)<200:
            return {'through':now.isoformat(),'since':since.isoformat(),'matched':found,'complete':True}
    raise RuntimeError('Backfill exceeded 5000 records; coverage not advanced')
