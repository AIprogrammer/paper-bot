"""Unprivileged process-tree limits for shared Linux hosts without delegated cgroups.

One CPU affinity + 25% wall-time duty cycle limits workload CPU throughput.
RLIMIT_AS is a hard per-process address-space ceiling; aggregate RSS is sampled
and exceeding the group ceiling terminates this job, never another user's task.
"""
import argparse
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import time

MEMORY=256*1024*1024

def group_signal(pid,sig):
    try: os.killpg(pid,sig)
    except ProcessLookupError: pass

def tree_rss(pid):
    queue=[pid]; seen=set(); total=0
    while queue:
        current=queue.pop()
        if current in seen: continue
        seen.add(current)
        try:
            fields=Path('/proc/%d/statm'%current).read_text().split()
            total+=int(fields[1])*os.sysconf('SC_PAGE_SIZE')
            children=Path('/proc/%d/task/%d/children'%(current,current)).read_text()
            queue.extend(int(x) for x in children.split())
        except (OSError,IndexError): pass
    return total,len(seen)

def constrain():
    os.setpriority(os.PRIO_PROCESS,0,15)
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY,MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU,(300,300))
    resource.setrlimit(resource.RLIMIT_NOFILE,(128,128))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--report')
    parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    command=args.command
    if command and command[0]=='--': command=command[1:]
    if not command: parser.error('command required')
    os.setpriority(os.PRIO_PROCESS,0,15)
    env=dict(os.environ,PAPERBOT_LIMITED='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    started=time.monotonic(); peak=0; processes=0; violation=None
    child=subprocess.Popen(['/usr/bin/ionice','-c','3']+command,env=env,start_new_session=True,preexec_fn=constrain)
    try:
        while child.poll() is None:
            # All descendants inherit the one-core affinity. A 50ms active /
            # 150ms stopped cycle bounds sustained workload to 1/4 CPU core.
            group_signal(child.pid,signal.SIGCONT)
            time.sleep(.05)
            group_signal(child.pid,signal.SIGSTOP)
            rss,count=tree_rss(child.pid)
            peak=max(peak,rss); processes=max(processes,count)
            if rss>MEMORY or count>16 or time.monotonic()-started>7200:
                violation='group memory/process/runtime ceiling exceeded'
                group_signal(child.pid,signal.SIGKILL); break
            time.sleep(.15)
        code=child.wait()
    finally:
        group_signal(child.pid,signal.SIGCONT)
        # No descendant should outlive this invocation.
        group_signal(child.pid,signal.SIGKILL)
    usage=resource.getrusage(resource.RUSAGE_CHILDREN)
    own=resource.getrusage(resource.RUSAGE_SELF)
    report={'wall_seconds':round(time.monotonic()-started,3),'workload_cpu_seconds':round(usage.ru_utime+usage.ru_stime,3),'supervisor_cpu_seconds':round(own.ru_utime+own.ru_stime,3),'supervisor_peak_rss_mib':round(own.ru_maxrss/1024,2),'peak_tree_rss_mib_sampled':round(peak/1024/1024,2),'peak_single_process_rss_mib':round(usage.ru_maxrss/1024,2),'peak_processes_sampled':processes,'exit_code':code,'violation':violation,'limits':{'cpu_cores':.25,'per_process_address_space_mib':256,'aggregate_rss_stop_mib':256,'rss_sampling_ms':200,'nice':15,'io_class':'idle','runtime_seconds':7200}}
    if args.report:
        path=Path(args.report); path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report,indent=2))
    print('Resource usage: '+json.dumps(report),flush=True)
    return code if code>=0 else 128-code

if __name__=='__main__': raise SystemExit(main())
