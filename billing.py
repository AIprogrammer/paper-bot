"""Private Responses API accounting. Amounts are integer units of USD 0.00000005."""
import datetime as dt
import fcntl
import json
from decimal import Decimal
from pathlib import Path
from research import TZ

USD = 20_000_000
MODEL = 'gpt-6.1-terra'


def charge(usage):
    inp, out = usage['input_tokens'], usage['output_tokens']
    details = usage.get('input_tokens_details') or {}
    cached = details.get('cached_tokens', 0)
    writes = details.get('cache_write_tokens', details.get('cache_creation_tokens', 0))
    long_writes = (details.get('cache_write_tokens_details') or {}).get('ttl_12h_tokens',0)
    if type(long_writes) is not int or not 0 <= long_writes <= writes:
        raise ValueError('Invalid cache usage')
    if any(type(n) is not int or n < 0 for n in (inp, out, cached, writes)) or cached+writes > inp:
        raise ValueError('Invalid usage')
    return 20*(inp-cached-writes) + cached + 25*(writes+long_writes) + 100*out


def load(root, month):
    path = root/'state'/('usage-'+month+'.json')
    return path, json.loads(path.read_text()) if path.exists() else {'requests': [], 'opening_hold': 0}


def total(book):
    return book['opening_hold'] + sum(r.get('charge', r['hold']) for r in book['requests'])


def screen_count(root, day, recorded):
    _, book = load(root, day[:7])
    return max([recorded]+[r['screen_end'] for r in book['requests']
                           if r['day']==day and 'screen_end' in r])


def request(root, config, save, fetch, key, payload, task, batch=None):
    if payload['model'] != MODEL:
        raise RuntimeError('Unpriced model blocked')
    payload['reasoning'] = {'effort': 'none' if task=='screen' else 'medium'}
    payload['service_tier'] = 'default'
    raw = json.dumps(payload, ensure_ascii=False).encode()
    if len(raw)>200_000:
        raise RuntimeError('Request too large for standard pricing')
    # Conservative text bound: UTF-8 bytes plus framing, maximum write rate,
    # and the full output allowance (including internal reasoning).
    hold = (len(raw)+4096)*25 + payload['max_output_tokens']*100
    limit = int(Decimal(str(config['monthly_budget_usd'])) * USD)
    (root/'state').mkdir(exist_ok=True)
    with (root/'state/billing.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = dt.datetime.now(TZ)
        day = now.date().isoformat()
        path, book = load(root, day[:7])
        if total(book)+hold > limit:
            raise RuntimeError('Monthly budget insufficient for next request')
        row = dict(day=day, at=now.isoformat(), task=task, hold=hold, model=MODEL)
        if batch:
            date, used, count = batch
            end = screen_count(root, day, used)+count
            if date!=day or end>config['max_screenings']:
                raise RuntimeError('Daily screening limit')
            row.update(screen_end=end, papers=count)
        book['requests'].append(row)
        save(path, book)
        # No transparent POST retries. Lost responses retain their reservation.
        result = json.loads(fetch('https://api.openai.com/v1/responses', raw,
                    {'Authorization':'Bearer '+key,'Content-Type':'application/json'}))
        if result.get('usage'):
            cost = charge(result['usage'])
            row.update(usage=result['usage'], charge=cost, response_id=result.get('id'),
                       status=result.get('status'))
            save(path, book)
        else:
            raise RuntimeError('Missing usage; budget reservation retained')
        return result


def report(root, month, config):
    _, book = load(root, month)
    costs = {}
    reserved = 0
    for r in book['requests']:
        if 'charge' not in r:
            reserved += r['hold']
            continue
        for key in (r['task'],r['day']):
            a = costs.setdefault(key, dict(requests=0,input=0,cached=0,output=0,reasoning=0,units=0))
            u = r['usage']
            a['requests'] += 1
            a['input'] += u['input_tokens']
            a['cached'] += (u.get('input_tokens_details') or {}).get('cached_tokens',0)
            a['output'] += u['output_tokens']
            a['reasoning'] += (u.get('output_tokens_details') or {}).get('reasoning_tokens',0)
            a['units'] += r['charge']
    for a in costs.values():
        a['usd'] = a.pop('units')/USD
    return dict(month=month, budget_usd=config['monthly_budget_usd'], breakdown=costs,
                metered_usd=(total(book)-reserved-book['opening_hold'])/USD,
                opening_hold_usd=book['opening_hold']/USD, unresolved_usd=reserved/USD,
                remaining_usd=round(config['monthly_budget_usd']-total(book)/USD,8))


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    print(json.dumps(report(root, dt.datetime.now(TZ).strftime('%Y-%m'),
                            json.loads((root/'config.json').read_text())), indent=2))
