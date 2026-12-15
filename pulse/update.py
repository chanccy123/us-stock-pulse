import argparse
import json
import logging
from pathlib import Path
from .calendar import completed_sessions
from . import sources
from .config import REFERENCE
from .metrics import build
from .advanced import synthetic_ohlc, theme_rotation, export_charts, daily_review

def main():
    p=argparse.ArgumentParser(description='Generate an end-of-day US Stock Pulse snapshot')
    p.add_argument('--mode',choices=['demo','live'],default='demo')
    p.add_argument('--output',type=Path,default=Path('site/data/latest.json'))
    p.add_argument('--universe-csv',type=Path,help='CSV columns symbol,name,sector (or Wikipedia column names)')
    p.add_argument('--now',help='Optional ISO timestamp with timezone for reproducibility')
    p.add_argument('--skip-if-current',action='store_true')
    args=p.parse_args(); logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    sessions=completed_sessions(args.now)
    if args.skip_if_current and args.output.exists():
        try: old=json.loads(args.output.read_text(encoding='utf-8'))
        except (OSError,ValueError): old={}
        if old.get('as_of')==str(sessions[-1].date()) and old.get('mode')==args.mode:
            logging.info('Already updated for %s',sessions[-1].date()); return
    if args.mode=='demo':
        u,a,r,v,f=sources.demo(sessions); ohlc=synthetic_ohlc(r); source='deterministic synthetic sample'
    else:
        u=sources.universe(args.universe_csv); a,r,v,ohlc=sources.prices([*u.index,*REFERENCE],sessions,include_ohlc=True); f=sources.fred(sessions)
        source='user supplied CSV' if args.universe_csv else sources.WIKI
    snapshot=build(u,a,r,v,f,args.mode,source)
    snapshot['theme_rotation']=theme_rotation(a)
    export_charts(snapshot,a,r,v,ohlc,u,args.output.parent/'charts')
    # Optional macro calendar context; preserve the existing stock pipeline when unavailable.
    try:
        macro=json.loads((args.output.parent/'macro.json').read_text(encoding='utf-8'))
        if macro.get('mode')==args.mode and macro.get('schema')==1:
            from datetime import datetime, timezone, timedelta
            generated=datetime.fromisoformat(macro['generated_at'])
            if timedelta(0)<=datetime.now(timezone.utc)-generated<=timedelta(hours=48):
                end=(generated.date()+timedelta(days=7)).isoformat()
                snapshot['macro_calendar_context']={'generated_at':macro['generated_at'],'latest':[{'id':i['id'],'name':i['name'],'unit':i['unit'],'latest':i['latest']} for i in macro['items'] if i.get('latest')], 'upcoming':[{'id':e['id'],'date':e['date'],'at':e.get('at'),'status':e['schedule_status']} for e in macro['events'] if generated.date().isoformat()<=e['date']<=end][:25]}
    except (OSError,ValueError,TypeError,KeyError):pass
    snapshot['review']=daily_review(snapshot)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=args.output.with_suffix('.tmp'); tmp.write_text(json.dumps(snapshot,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8'); tmp.replace(args.output)
    logging.info('Published %s snapshot for %s (%s/%s symbols)',args.mode,snapshot['as_of'],snapshot['universe']['eligible'],snapshot['universe']['total'])
if __name__=='__main__': main()
