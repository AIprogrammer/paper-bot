"""Trusted catalog sync. Service key is server-only and optional."""
import json
import os
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parent

def sync():
    key=os.environ.get('SUPABASE_SECRET_KEY')
    if not key:
        print('Community catalog sync pending: SUPABASE_SECRET_KEY is not configured')
        return False
    config=json.loads((ROOT/'web/community.json').read_text())
    papers=json.loads((ROOT/'dist/papers.json').read_text())['papers']
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers={'apikey':key,'Content-Type':'application/json','Prefer':'resolution=ignore-duplicates'}
    if key.startswith('eyJ'): headers['Authorization']='Bearer '+key
    request=urllib.request.Request(config['url']+'/rest/v1/papers?on_conflict=id',data=json.dumps([{'id':p['id']} for p in papers]).encode(),headers=headers)
    with opener.open(request,timeout=30) as response:
        if response.status not in (200,201,204): raise RuntimeError('Catalog sync failed')
    print('Community catalog synchronized: %d papers' % len(papers))
    return True

if __name__=='__main__': sync()
