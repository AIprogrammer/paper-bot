"""Daily eligibility is announcement date + new/v1, never ingestion date."""
import datetime as dt
from email.utils import parsedate_to_datetime
from research import TZ

def release_date(value):
    try:
        parsed=parsedate_to_datetime(value)
        if parsed.tzinfo is None: return None
        return parsed.astimezone(TZ).date().isoformat()
    except (TypeError,ValueError,IndexError): return None

def today():
    return dt.datetime.now(TZ).date().isoformat()

def eligible(paper, day=None):
    return paper.get('release_date')==(day or today()) and paper.get('announcement_type')=='new' and paper.get('version')=='v1'

def readable(paper, day=None):
    return eligible(paper, day) or (paper.get('catchup') is True and paper.get('version')=='v1')
