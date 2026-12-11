"""Server-owned daily execution with retry after intermittent connectivity."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

from paperbot import ROOT, CONFIG, fetch, save
from research import TZ
from releases import eligible
POLICY='today-plus-checkpointed-catchup-v1'

def successful_day(state):
    return state.get('last_success_date') if state.get('release_policy')==POLICY and state.get('status')=='complete' else None

def due(now, last_success, start_hour=0):
    return now.hour >= start_hour and last_success != now.date().isoformat()

def network_ready():
    key=os.environ.get('OPENAI_API_KEY')
    if not key: raise RuntimeError('OpenAI private environment missing')
    # Authenticated metadata request, no model inference or generated tokens.
    fetch('https://api.openai.com/v1/models',headers={'Authorization':'Bearer '+key})

def load(path):
    return json.loads(path.read_text()) if path.exists() else {}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check-network',action='store_true')
    parser.add_argument('--status',action='store_true')
    args=parser.parse_args()
    state=ROOT/'state/scheduler.json'
    if args.status:
        print(json.dumps(load(state),ensure_ascii=False,indent=2)); return 0
    if args.check_network:
        network_ready(); print('OpenAI metadata endpoint reachable; no inference performed'); return 0
    now=dt.datetime.now(TZ)
    if not due(now,successful_day(load(state))): return 0
    (ROOT/'state').mkdir(exist_ok=True)
    with (ROOT/'state/scheduler.lock').open('w') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return 0
        previous=load(state)
        if not due(now,successful_day(previous)): return 0
        result={**previous,'last_attempt':now.isoformat(),'status':'running','release_policy':POLICY}
        save(state,result)
        try:
            network_ready()
            command=['bash',str(ROOT/'daily.sh')]
            # External publishing remains opt-in until first deployment is approved.
            if os.environ.get('PAPERBOT_PUBLISH','0')!='1': command.append('--no-publish')
            read_today=0
            for path in (ROOT/'data/papers').glob('*.json'):
                paper=load(path)
                if not eligible(paper): continue
                note=paper.get('note') or {}
                try:
                    generated=dt.datetime.fromisoformat(note['generated_at']).astimezone(TZ)
                    if generated.date()==now.date(): read_today+=1
                except (KeyError,ValueError): pass
            command.extend(['--limit',str(max(0,CONFIG['max_readings']-read_today))])
            with (ROOT/'logs/scheduler.log').open('a') as log:
                completed=subprocess.run(command,cwd=str(ROOT),stdout=log,stderr=subprocess.STDOUT,timeout=7200)
            if completed.returncode: raise RuntimeError('Daily pipeline failed; see private scheduler log')
            if load(ROOT/'state/last-screening.json').get('failed',0) or load(ROOT/'state/last-analysis.json').get('failed',0):
                raise RuntimeError('Partial model failure; retry pending entries')
            if (ROOT/'state/catchup-error.json').exists() or not load(ROOT/'state/catchup.json').get('complete'):
                raise RuntimeError('Catch-up incomplete; resume next check')
            collection=load(ROOT/'data/status.json')
            if not collection.get('release_ready') or collection.get('release_date')!=dt.datetime.now(TZ).date().isoformat():
                raise RuntimeError('Today announcement is not available; do not substitute old papers')
            save(state,{**result,'status':'complete','last_success_date':now.date().isoformat(),'completed_at':dt.datetime.now(TZ).isoformat(),'publication_enabled':os.environ.get('PAPERBOT_PUBLISH','0')=='1'})
            print('Daily pipeline completed for '+now.date().isoformat()); return 0
        except Exception as error:
            # Never record request headers, credentials or arbitrary exception text.
            save(state,{**result,'status':'retry_pending','error_type':type(error).__name__})
            print('Daily pipeline pending; will retry at the next scheduled check'); return 75

if __name__=='__main__':
    (ROOT/'logs').mkdir(exist_ok=True)
    sys.exit(main())
