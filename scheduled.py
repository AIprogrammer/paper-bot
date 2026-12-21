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
from releases import today
POLICY='independent-stages-v3'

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

def run_stages(state, result, run):
    stages = result['stages'] = {}
    def stage(name, action):
        try:
            action()
            stages[name] = 'ok'
        except Exception as error:
            stages[name] = type(error).__name__
        save(state, result)
        return stages[name] == 'ok'

    published = result['publication_enabled'] = os.getenv('PAPERBOT_PUBLISH') == '1'
    def usable(feed):
        return (feed.get('release_date') == today() and feed.get('release_ready')
                and feed.get('matched',0)>0)
    if not usable(load(ROOT/'data/status.json')):
        stage('rss', lambda: run('collect'))
    else:
        stages['rss'] = 'cached'
    collection = load(ROOT/'data/status.json')
    ready = usable(collection)
    stage('recovery', lambda: run('recover'))
    now = dt.datetime.now(TZ)
    if ready or now.weekday() >= 5:
        if stage('openai', network_ready):
            stage('analysis', lambda: run('analyze'))
    else:
        stages['analysis'] = 'waiting_for_feed'
    if stage('build', lambda: run('build')):
        stage('community', lambda: run('community-sync'))
        stage('publish', lambda: run('publish' if published else 'dry-run'))
    return (all(v in ('ok','cached') for v in stages.values())
            and (ready or now.weekday() >= 5)
            and load(ROOT/'state/catchup.json').get('complete',False)
            and not load(ROOT/'state/last-analysis.json').get('failed',0))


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
        def run(command):
            if command in ('publish','dry-run'):
                argv = [sys.executable, 'publish.py'] + (['--dry-run'] if command=='dry-run' else [])
            else:
                argv = ['bash', 'run.sh', command]
            with (ROOT/'logs/scheduler.log').open('a') as log:
                subprocess.run(argv, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
                               check=True, timeout=300 if command=='recover' else 6600)
        with (ROOT/'state/daily.lock').open('w') as daily:
            try: fcntl.flock(daily,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: return 75
            result.pop('error_type', None)
            complete = run_stages(state, result, run)
        result['status'] = 'complete' if complete else 'retry_pending'
        if complete:
            result.update(last_success_date=now.date().isoformat(),completed_at=dt.datetime.now(TZ).isoformat())
        save(state,result)
        print(result['stages'])
        return 0 if complete else 75

if __name__=='__main__':
    (ROOT/'logs').mkdir(exist_ok=True)
    sys.exit(main())
