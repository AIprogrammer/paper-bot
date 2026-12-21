"""Publish only generated site files; source branch is never rewritten."""
import hashlib
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
REMOTE = 'git@github.com:AIprogrammer/paper-bot.git'

def git(*args, cwd=ROOT):
    return subprocess.check_output(['git'] + list(args), cwd=str(cwd), stderr=subprocess.STDOUT).decode().strip()

def publish(dry_run=False):
    dist = ROOT / 'dist'
    required = ['index.html','app.js','style.css','community.js','community.json','papers.json','.nojekyll','latest-report.md']
    for name in required:
        if not (dist/name).is_file(): raise RuntimeError('Missing public artifact: '+name)
        if re.search(rb'(sk-proj-|sk-[A-Za-z0-9]{20}|sb_secret_|service_role|BEGIN .*PRIVATE KEY)', (dist/name).read_bytes()):
            raise RuntimeError('Private credential pattern in public artifact: '+name)
    # Suppress commits when only build timestamps changed.
    data=json.loads((dist/'papers.json').read_text())
    data.pop('built_at',None)
    # The public progress counter can change without a new admitted paper.
    status=data.get('status') or {}
    data['status']={k:status.get(k) for k in ('release_date','today_candidates','screened_today')}
    digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode())
    for name in required:
        if name=='papers.json': continue
        payload=(dist/name).read_bytes()
        if name=='latest-report.md':
            # A new date in the report heading alone is not a content update.
            payload=payload.partition(b'\\n')[2]
        digest.update(payload)
    checksum=digest.hexdigest()
    if dry_run:
        print('Public artifact validation passed: %d files; no push performed' % len(required))
        return
    previous=ROOT/'state/published.json'
    if previous.exists() and json.loads(previous.read_text()).get('checksum')==checksum:
        print('No public content changes; skipped push'); return
    with tempfile.TemporaryDirectory(prefix='paperbot-publish-') as directory:
        target=Path(directory)
        for name in required: shutil.copy2(str(dist/name), str(target/name))
        git('init','-q',cwd=target)
        git('symbolic-ref','HEAD','refs/heads/gh-pages',cwd=target)
        git('config','user.name','Paper Bot',cwd=target)
        git('config','user.email','paper-bot@automation.invalid',cwd=target)
        git('add','--all',cwd=target)
        git('commit','-qm','Publish current paper digest',cwd=target)
        old=git('ls-remote',REMOTE,'refs/heads/gh-pages',cwd=target).split()
        expected=old[0] if old else ''
        # This branch is an explicitly disposable generated snapshot. Lease
        # protects concurrent publication; main/source history is untouched.
        print(git('push','--force-with-lease=refs/heads/gh-pages:'+expected,REMOTE,'HEAD:refs/heads/gh-pages',cwd=target))
    previous.parent.mkdir(exist_ok=True)
    previous.write_text(json.dumps({'checksum':checksum}))
    print('Published gh-pages snapshot')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--dry-run',action='store_true')
    publish(parser.parse_args().dry_run)
