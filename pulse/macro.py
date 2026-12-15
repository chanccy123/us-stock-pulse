"""V2.2 macro calendar. Official schedules, revised observations and release vintages are distinct."""
import argparse, concurrent.futures, datetime as dt, io, json, logging, re
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import requests
from lxml import html

LOG = logging.getLogger(__name__)
ET=ZoneInfo('America/New_York'); UTC=dt.timezone.utc
BLS='https://www.bls.gov/schedule/news_release/bls.ics'
BEA='https://www.bea.gov/news/schedule/full'
FED='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'
SPEECH='https://www.federalreserve.gov/newsevents/calendar.htm'
DOL='https://oui.doleta.gov/unemploy/archive.asp'
CENSUS='https://www.census.gov/economic-indicators/calendar-listview.html'
ISM='https://www.ismworld.org/supply-management-news-and-reports/reports/rob-report-calendar/'
MICH='https://data.sca.isr.umich.edu/survey-info.php'
TREAS='https://treasurydirect.gov/auctions/upcoming/'
FISCAL='https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/'
FRED='https://fred.stlouisfed.org/graph/fredgraph.csv'
# id, name, importance, group, source, unit, primary FRED code, transform, secondary code (YoY or upper bound)
CAT=[
('fomc','FOMC利率决议',5,'货币政策',FED,'%', 'DFEDTARL','level','DFEDTARU'),
('press','美联储主席新闻发布会',5,'货币政策',FED,'',None,None,None),
('sep','美联储经济预测与点阵图 SEP',5,'货币政策',FED,'',None,None,None),
('minutes','FOMC会议纪要',4,'货币政策',FED,'',None,None,None),
('speech','美联储主席及重要官员讲话',4,'货币政策',SPEECH,'',None,None,None),
('nfp','非农就业人口 NFP',5,'就业',BLS,'千人','PAYEMS','diff',None),
('unrate','失业率',5,'就业',BLS,'%','UNRATE','level',None),
('claims','初次申请失业金人数',4,'就业',DOL,'人','ICSA','level',None),
('continued','持续申请失业金人数',4,'就业',DOL,'人','CCSA','level',None),
('wages','平均每小时工资（月率/年率）',4,'就业',BLS,'%','CES0500000003','mom','CES0500000003'),
('cpi','消费者物价指数 CPI',5,'通胀',BLS,'%','CPIAUCSL','mom','CPIAUCNS'),
('core_cpi','核心CPI',5,'通胀',BLS,'%','CPILFESL','mom','CPILFENS'),
('pce','个人消费支出物价指数 PCE',5,'通胀',BEA,'%','PCEPI','mom','PCEPI'),
('core_pce','核心PCE物价指数',5,'通胀',BEA,'%','PCEPILFE','mom','PCEPILFE'),
('ppi','生产者物价指数 PPI',4,'通胀',BLS,'%','WPSFD4','mom','WPUFD4'),
('core_ppi','核心PPI（不含食品能源）',4,'通胀',BLS,'%','PPIFES','mom','PPICOR'),
('gdp','实际GDP年化季率',5,'经济增长',BEA,'%','A191RL1Q225SBEA','level',None),
('ism_m','ISM制造业PMI',4,'经济增长',ISM,'指数',None,None,None),
('ism_s','ISM服务业PMI',4,'经济增长',ISM,'指数',None,None,None),
('retail','零售销售月率',4,'经济增长',CENSUS,'%','RSAFS','mom',None),
('retail_control','零售销售控制组（月率，计算值）',4,'经济增长',CENSUS,'%','CONTROL','mom',None),
('mich','密歇根大学消费者信心指数',4,'消费者信心',MICH,'指数',None,None,None),
('auction10','美国10年期国债拍卖',4,'国债',TREAS,'%',None,None,None),
('auction30','美国30年期国债拍卖',4,'国债',TREAS,'%',None,None,None),
('shutdown','美国政府停摆与财政预算期限',4,'政策事件','https://www.congress.gov/','',None,None,None),
('debt','美国债务上限关键事件',5,'政策事件','https://home.treasury.gov/','',None,None,None),
('tariff','美国关税及重大贸易政策',4,'政策事件','https://ustr.gov/','',None,None,None),
('election','美国总统大选及中期选举',4,'政策事件','https://www.fec.gov/','',None,None,None),
]
META={r[0]:r for r in CAT}

def get(url,**kw):
    r=requests.get(url,headers={'User-Agent':'USStockPulse/2.2 macro research; public calendar'},timeout=18,**kw); r.raise_for_status(); return r

def stamp(day, clock=None):
    if not clock:return None
    return dt.datetime.combine(day,clock,ET).astimezone(UTC).isoformat()

def parse_clock(s):
    m=re.search(r'(\d{1,2}):(\d{2})\s*(AM|PM)',s,re.I)
    if not m:return None
    return dt.time(int(m[1])%12+(12 if m[3].upper()=='PM' else 0),int(m[2]))

def parse_day(s,year=None):
    for fmt in ('%B %d, %Y','%b %d, %Y','%B %d %Y','%b %d %Y','%Y-%m-%d'):
        try:return dt.datetime.strptime(s.strip(),fmt).date()
        except ValueError:pass
    if year:
        m=re.search(r'([A-Za-z]+)\.?\s+(\d{1,2})',s)
        if m:
            return parse_day(f'{m[1]} {m[2]} {year}')
    return None

def event(ids,day,clock,source,title='',status='官方日程',period=None,exact=None):
    return [dict(id=i,date=str(day),at=exact or stamp(day,clock),schedule_status=status,source=source,title=title,period=period) for i in ids]

def parse_ics(text):
    out=[]
    text=re.sub(r'\r?\n[ \t]','',text)
    for block in text.split('BEGIN:VEVENT')[1:]:
        fields={}
        for line in block.splitlines():
            if ':' in line:
                key,val=line.split(':',1);fields[key.split(';')[0]]=(key,val)
        title=fields.get('SUMMARY',('',''))[1].replace('\\,',','); low=title.lower()
        if 'employment situation' in low:ids=['nfp','unrate','wages']
        elif 'consumer price index' in low:ids=['cpi','core_cpi']
        elif 'producer price index' in low:ids=['ppi','core_ppi']
        else:continue
        key,val=fields.get('DTSTART',('',''))
        try:
            if len(val)==8: day=dt.datetime.strptime(val,'%Y%m%d').date(); exact=None
            else:
                naive=dt.datetime.strptime(val.rstrip('Z'),'%Y%m%dT%H%M%S'); z=UTC if val.endswith('Z') else ET
                if 'TZID=' in key and not any(x in key for x in ('America/New_York','Eastern','US/Eastern')):continue
                exact=naive.replace(tzinfo=z).astimezone(UTC).isoformat(); day=naive.replace(tzinfo=z).astimezone(ET).date()
            out+=event(ids,day,None,BLS,title,exact=exact)
        except ValueError:continue
    return out

def bls_events(today):
    try:
        rows=parse_ics(get(BLS).text)
        if rows:return rows
    except Exception as e:LOG.warning('BLS iCal unavailable: %s',type(e).__name__)
    out=[]
    for ids,slug in [(['nfp','unrate','wages'],'empsit'),(['cpi','core_cpi'],'cpi'),(['ppi','core_ppi'],'ppi')]:
        url=f'https://www.bls.gov/schedule/news_release/{slug}.htm'
        try:
            for tr in html.fromstring(get(url).content).xpath('//tr'):
                c=[' '.join(x.text_content().split()) for x in tr.xpath('./td')]
                if len(c)<3:continue
                day=parse_day(c[1].replace('Sept.','Sep').replace('.',''));clock=parse_clock(c[2])
                if day and clock:out+=event(ids,day,clock,url,period=c[0])
        except Exception as e:LOG.warning('BLS %s unavailable: %s',slug,type(e).__name__)
    return out

def mich_events(today):
    # Official date PDFs checked 2026-12-14, time not given in PDFs.
    dates={2026:[(9,23),(6,20),(13,27),(10,24),(8,22),(12,26),(17,31),(14,28),(11,25),(9,23),(6,20),(4,18)],2027:[(8,22),(12,26),(12,25),(9,23),(7,21),(11,25),(16,30),(13,27),(10,24),(8,22),(5,19),(3,17)]}
    out=[]
    for year,rows in dates.items():
        url='https://data.sca.isr.umich.edu/fetchdoc.php?docid='+('79628' if year==2026 else '81621')
        for m,(a,b) in enumerate(rows,1):
            for n,kind in [(a,'初值'),(b,'终值')]:out+=event(['mich'],dt.date(year,m,n),None,url,kind,status='官方日期存档；具体时刻待确认',period=f'{year}-{m:02d}')
    return out

def bea_events(today):
    out=[]
    for url,yr in [(BEA,today.year),('https://www.bea.gov/news/schedule/next-year',today.year+1)]:
        try:
            tree=html.fromstring(get(url).content)
            for tr in tree.xpath('//tr'):
                cells=[' '.join(c.text_content().split()) for c in tr.xpath('./td')]
                if len(cells)<2:continue
                text=' '.join(cells[1:]); low=text.lower(); date=parse_day(re.sub(r'\s+\d{1,2}:\d{2}\s*(?:AM|PM).*','',cells[0],flags=re.I),yr); clock=parse_clock(cells[0])
                if not date or not clock:continue
                if 'personal income and outlays' in low:ids=['pce','core_pce']
                elif re.search(r'\b(?:gdp|gross domestic product)\b',low) and not re.match(r'^(?:gdp|gross domestic product)\s+by\b',low) and not any(x in low for x in ('territor','integrated')):ids=['gdp']
                else:continue
                out+=event(ids,date,clock,url,text)
        except Exception as e:LOG.warning('BEA schedule unavailable: %s',type(e).__name__)
    return out

def census_events(today):
    out=[]
    for url in (CENSUS,f'https://www.census.gov/economic-indicators/calendar-listview-{today.year}.html',f'https://www.census.gov/economic-indicators/calendar-listview-{today.year+1}.html'):
        try:
            for tr in html.fromstring(get(url).content).xpath('//tr'):
                c=[' '.join(x.text_content().split()) for x in tr.xpath('./td')]
                if len(c)<4 or 'advance monthly sales for retail' not in c[0].lower():continue
                day=parse_day(c[1]); clock=parse_clock(c[2]);
                if day:out+=event(['retail','retail_control'],day,clock,url,c[0],period=c[3])
        except Exception as e:LOG.warning('Census schedule unavailable: %s',type(e).__name__)
    return out

# Official dates checked 2026-12-14. Future meeting dates remain tentative. October 2027 is strategy-only.
FED_SEED={2026:[(1,28,0),(3,18,1),(4,29,0),(6,17,1),(7,29,0),(9,16,1),(10,28,0),(12,9,1)],2027:[(1,27,0),(3,17,1),(4,28,0),(6,9,1),(7,28,0),(9,15,1),(10,27,-1),(11,17,1)]}
def fed_events(today):
    rows=[]
    try:
        tree=html.fromstring(get(FED).content)
        for head in tree.xpath('//*[contains(@class,"panel-heading")]'):
            m=re.search(r'(20\d{2}) FOMC Meetings',head.text_content())
            if not m:continue
            year=int(m[1]); panel=head.getparent()
            for row in panel.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," fomc-meeting ")]'):
                month=row.xpath('.//*[contains(@class,"fomc-meeting__month")]'); date=row.xpath('.//*[contains(@class,"fomc-meeting__date")]')
                if not month or not date:continue
                mt=month[0].text_content().strip(); ds=date[0].text_content().strip()
                nums=re.findall(r'\d+',ds)
                if not nums:continue
                day=parse_day(f'{mt} {nums[-1]} {year}')
                if day:rows.append((day,-1 if 'strategy meeting' in row.text_content().lower() else int('*' in ds)))
    except Exception as e:LOG.warning('Fed calendar unavailable: %s',type(e).__name__)
    for year,meetings in FED_SEED.items():
        if not any(d.year==year for d,_ in rows):rows.extend((dt.date(year,m,d),sep) for m,d,sep in meetings)
    out=[]
    for day,sep in rows:
        if sep<0:continue
        status='美联储日程（时间惯例，日期可能调整）'
        out+=event(['fomc'],day,dt.time(14),FED,status=status)
        out+=event(['press'],day,dt.time(14,30),FED,status=status)
        if sep:out+=event(['sep'],day,dt.time(14),FED,status=status)
        out+=event(['minutes'],day+dt.timedelta(days=21),dt.time(14),FED,status='预计：会议后三周，需官方确认')
    return out

# ISM published 2027 schedule, includes holiday exceptions. Never extrapolate as confirmed.
ISM_2027=[(1,5,7),(2,1,3),(3,1,3),(4,1,5),(5,3,5),(6,1,3),(7,1,6),(8,2,4),(9,1,3),(10,1,5),(11,1,3),(12,1,3)]
def ism_events(today):
    out=[]
    try:
        tree=html.fromstring(get(ISM).content)
        for table in tree.xpath('//table'):
            prior=table.xpath('preceding::*[self::h2 or self::h3 or self::h4][1]'); m=re.search(r'20\d{2}',prior[0].text_content()) if prior else None
            if not m:continue
            year=int(m[0])
            for tr in table.xpath('.//tr'):
                c=[' '.join(x.text_content().split()) for x in tr.xpath('./td')]
                if len(c)<3 or 'forecast' in c[0].lower():continue
                for i,txt in zip(['ism_m','ism_s'],c[1:3]):
                    day=parse_day(txt,year)
                    if day:out+=event([i],day,dt.time(10),ISM)
    except Exception as e:LOG.warning('ISM schedule unavailable: %s',type(e).__name__)
    if not any(x['date'].startswith('2027') for x in out):
        for m,a,b in ISM_2027:
            for i,d in [('ism_m',a),('ism_s',b)]:out+=event([i],dt.date(2027,m,d),dt.time(10),ISM,status='官方2027日程存档，需复核变更')
    return out

def official_fallback(events,today):
    # Checked official date schedules on 2026-12-14; not live confirmation.
    # Only add when a whole release group has no upcoming retrieved date.
    groups=[(['nfp','unrate','wages'],'https://www.bls.gov/schedule/news_release/empsit.htm',['2026-12-04','2027-01-08','2027-02-05','2027-03-05']),(['cpi','core_cpi'],'https://www.bls.gov/schedule/news_release/cpi.htm',['2026-12-10','2027-01-13','2027-02-11','2027-03-10']),(['ppi','core_ppi'],'https://www.bls.gov/schedule/news_release/ppi.htm',['2026-12-15','2027-01-14','2027-02-12','2027-03-12']),(['gdp'],BEA,['2026-12-23','2027-01-28','2027-02-25','2027-03-31']),(['pce','core_pce'],BEA,['2026-12-23','2027-01-28','2027-02-25','2027-03-31']),(['retail','retail_control'],CENSUS,['2026-12-16','2027-01-15','2027-02-17'])]
    for ids,src,dates in groups:
        if any(e['id'] in ids and e['date']>=str(today) for e in events):continue
        for day in dates:events.extend(event(ids,dt.date.fromisoformat(day),dt.time(8,30),src,status='2026-12-14官方日程存档，需复核变更'))
    return events

def claims_events(today):
    return [x for i in range(-35,61) for d in [today+dt.timedelta(days=i)] if d.weekday()==3 for x in event(['claims','continued'],d,dt.time(8,30),DOL,status='预计：每周四，假日可能调整')]

def treasury_history(today):
    out={'auction10':[], 'auction30':[]}
    rows=get(FISCAL+'treasury_securities_auctions_v2',params={'filter':f'auction_date:gte:{today-dt.timedelta(days=365*5)}','sort':'-auction_date','page[size]':10000}).json()['data']
    for r in rows:
        term=str(r.get('original_security_term') or r.get('security_term','')).lower(); typ=str(r.get('security_type','')).lower(); day=parse_day(str(r.get('auction_date','')))
        if not day or day>today:continue
        i='auction10' if term=='10-year' and typ=='note' else 'auction30' if term=='30-year' and typ=='bond' else None
        if not i or str(r.get('inflation_index_security','')).lower() in ('yes','true','y'):continue
        try:v=float(r.get('high_yield'));assert 0<=v<100
        except (ValueError,TypeError,AssertionError):continue
        out[i].append({'period':str(day),'value':v,'secondary':None,'source':TREAS})
    for k in out:out[k].sort(key=lambda r:r['period'])
    return out

def speech_events(today):
    out=[]
    for m in [today.replace(day=1),(today.replace(day=28)+dt.timedelta(days=4)).replace(day=1)]:
        url=f'https://www.federalreserve.gov/newsevents/{m.year}-{m.strftime("%B").lower()}.htm'
        try:
            tree=html.fromstring(get(url).content)
            for el in tree.xpath('//*[contains(@class,"eventlist__event")]'):
                t=' '.join(el.text_content().split()); low=t.lower()
                if not any(x in low for x in ('speech -','discussion -','testimony -')):continue
                # Only accept a structured day and clock, otherwise retain source link.
                cells=el.xpath('.//*[contains(@class,"eventlist__date")]'); dates=re.findall(r'\b\d{1,2}\b',cells[0].text_content()) if cells else []
                clock=parse_clock(re.sub(r'([ap])\.m\.',r'\1m',t,flags=re.I))
                if len(dates)!=1:continue
                try:day=m.replace(day=int(dates[0]))
                except ValueError:continue
                out+=event(['speech'],day,clock,url,t)
        except Exception as e:LOG.warning('Fed speeches unavailable: %s',type(e).__name__)
    return out

def election_events(today):
    out=[]
    for y in range(today.year,today.year+4):
        if y%2:continue
        nov=dt.date(y,11,1);day=nov+dt.timedelta(days=(0-nov.weekday())%7+1)
        out+=event(['election'],day,None,'https://www.fec.gov/help-candidates-and-committees/filing-reports/election-cycle-aggregation/','联邦大选/中期选举日',status='法定选举日；投票时间依州而异')
    return out

def treasury_events(today):
    rows=get(FISCAL+'upcoming_auctions_v2',params={'page[size]':100}).json()['data'];out=[]
    for r in rows:
        term=str(r.get('original_security_term') or r.get('security_term','')).lower(); typ=str(r.get('security_type','')).lower(); day=parse_day(str(r.get('auction_date','')))
        if not day or 'tips' in typ or 'inflation' in typ or str(r.get('inflation_index_security','')).lower() in ('yes','true','y'):continue
        i='auction10' if term=='10-year' and typ=='note' else 'auction30' if term=='30-year' and typ=='bond' else None
        if i:out+=event([i],day,None,TREAS,status='官方拍卖日期；具体截止时间需确认')
    return out

def parse_fred(text,code):
    df=pd.read_csv(io.StringIO(text),na_values=['.']); vals=pd.to_numeric(df[code],errors='coerce'); dates=pd.to_datetime(df.iloc[:,0]);s=pd.Series(vals.values,index=dates).sort_index();return s[~s.index.duplicated(keep='last')]

def fetch_series(code,today):
    try:return parse_fred(get(FRED,params={'id':code,'cosd':str(today-dt.timedelta(days=365*6+31)),'coed':str(today)}).text,code)
    except Exception as e:LOG.warning('FRED %s: %s',code,type(e).__name__);return pd.Series(dtype=float)

def transform(s,kind):
    if kind in ('mom','diff','yoy'):
        s=s.asfreq('MS') # explicit missing months; never bridge gaps
    if kind=='mom':return s.pct_change(fill_method=None)*100
    if kind=='yoy':return s.pct_change(12,fill_method=None)*100
    if kind=='diff':return s.diff()
    return s

def observations(row,data):
    i,_,_,_,_,unit,code,kind,extra=row
    if not code:return []
    s=transform(data.get(code,pd.Series(dtype=float)),kind) if len(data.get(code,[])) else pd.Series(dtype=float)
    if extra and len(data.get(extra,[])):
        second=data[extra] if i=='fomc' else transform(data[extra],'yoy')
        frame=pd.concat([s.rename('value'),second.rename('secondary')],axis=1)
    else:frame=s.rename('value').to_frame()
    frame=frame.dropna(subset=['value']);out=[]
    if i=='fomc':
        frame=frame.dropna();frame=frame.loc[frame.ne(frame.shift()).any(axis=1)]
    for day,r in frame.tail(300).iterrows():
        v=float(r['value']); sec=r.get('secondary');
        if not pd.notna(v) or not abs(v)<1e15:continue
        out.append({'period':str(day.date()),'value':round(v,4),'secondary':round(float(sec),4) if pd.notna(sec) and abs(float(sec))<1e15 else None})
    return out

def read_overrides(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'events':[],'observations':[]}

def safe_url(v):return isinstance(v,str) and v.startswith('https://')
def merge_overrides(events,items,overrides,now):
    # Manual/authorized inputs must be sourced. Actuals may not be published for future events.
    byid={i['id']:i for i in items}
    for o in overrides.get('events',[]):
        if o.get('id') not in byid or not safe_url(o.get('source')):continue
        try:
            d=dt.date.fromisoformat(o['date']); at=o.get('at'); parsed=dt.datetime.fromisoformat(at.replace('Z','+00:00')) if at else None
            if parsed and (parsed.tzinfo is None or parsed.astimezone(ET).date()!=d):continue
        except (ValueError,TypeError,KeyError):continue
        base=next((e.copy() for e in events if e['id']==o['id'] and e['date']==o['date']),{})
        events[:]=[e for e in events if not(e['id']==o['id'] and e['date']==o['date'])]
        if o.get('cancelled'):continue
        allowed={k:o[k] for k in ['id','date','at','source','title','period','expected','previous_release','actual','revised_previous','unit','summary'] if k in o}
        e={**base,**allowed,'schedule_status':'人工核实/授权数据','at':parsed.astimezone(UTC).isoformat() if parsed else None}
        if not parsed or parsed>now:e.pop('actual',None)
        for k in ('actual','expected','previous_release','revised_previous'):
            if k in e and not isinstance(e[k],(int,float,str,type(None))):e.pop(k)
            if isinstance(e.get(k),(int,float)) and not abs(e[k])<1e15:e.pop(k)
        events.append(e)
    for o in overrides.get('observations',[]):
        if o.get('id') not in byid or not safe_url(o.get('source')):continue
        try:
            period=dt.date.fromisoformat(o['period']);v=float(o['value']);assert abs(v)<1e15 and period<=now.date()
        except (ValueError,TypeError,KeyError,AssertionError):continue
        item=byid[o['id']]; item['history']=[x for x in item['history'] if x['period']!=str(period)]+[{'period':str(period),'value':v,'secondary':None,'source':o['source']}];item['history'].sort(key=lambda x:x['period'])

def generate(mode,now,override_path):
    today=now.astimezone(ET).date(); events=[]; errors=[];data={}
    if mode=='live':
        jobs={'BLS':lambda:bls_events(today),'BEA':lambda:bea_events(today),'Census':lambda:census_events(today),'Fed':lambda:fed_events(today),'ISM':lambda:ism_events(today),'DOL':lambda:claims_events(today),'Treasury':lambda:treasury_events(today),'Fed speeches':lambda:speech_events(today),'Election':lambda:election_events(today),'Michigan':lambda:mich_events(today)}
        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
            fs={ex.submit(fn):k for k,fn in jobs.items()}
            for f in concurrent.futures.as_completed(fs):
                try:
                    rows=f.result();events+=rows
                    if not rows:errors.append(fs[f]+'：未获取日程')
                except Exception as e:errors.append(fs[f]+'：'+type(e).__name__)
        official_fallback(events,today)
        codes=sorted(({c for r in CAT for c in [r[6],r[8]] if c}-{'CONTROL'}) | {'RSMVPD','RSGASS','RSBMGESD','RSFSDP'})
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:data=dict(zip(codes,ex.map(lambda c:fetch_series(c,today),codes)))
        errors += ['FRED '+c+'：未获取数据' for c,s in data.items() if s.empty]
        data['CONTROL']=data['RSAFS']-data['RSMVPD']-data['RSGASS']-data['RSBMGESD']-data['RSFSDP']
    else:
        # Synthetic dates/values intentionally kept separate from real modes.
        for j,r in enumerate(CAT):
            if j<24:
                day=today+dt.timedelta(days=1+j%12);events+=event([r[0]],day,dt.time(8,30),r[4],status='模拟日期')
    items=[]
    for j,r in enumerate(CAT):
        i,n,stars,g,src,unit,code,kind,extra=r
        history=observations(r,data) if mode=='live' else ([{'period':str((pd.Timestamp(today)-pd.DateOffset(months=k)).date()),'value':round(2.5+(j%5)*.2+k*.03,2),'secondary':None} for k in range(12,0,-1)] if code else [])
        items.append(dict(id=i,name=n,stars=stars,group=g,source=src,unit=unit,series=code,transform=kind,secondary_series=extra,history=history))
    if mode=='live':
        try:
            auctions=treasury_history(today)
            for item in items:
                if item['id'] in auctions:item['history']=auctions[item['id']]
        except Exception as e:errors.append('Treasury 历史：'+type(e).__name__)
        merge_overrides(events,items,read_overrides(override_path),now)
    unique={}
    for e in events:
        if today-dt.timedelta(days=40)<=dt.date.fromisoformat(e['date'])<=today+dt.timedelta(days=1000):unique[(e['id'],e['date'],e.get('at'))]=e
    events=sorted(unique.values(),key=lambda e:(e['date'],e.get('at') or '',e['id']))
    # Never assert publication merely because the scheduled timestamp has passed.
    for e in events:
        e['state']='实际值已录入' if e.get('actual') is not None else ('待公布/待核实' if e['date']>=str(today) else '已过日程，结果待核实')
        if isinstance(e.get('actual'),(int,float)) and isinstance(e.get('expected'),(int,float)):e['surprise']=round(e['actual']-e['expected'],4)
    for item in items:
        hist=item['history'];item['latest']=hist[-1] if hist else None;item['previous']=hist[-2] if len(hist)>1 else None
    return {'schema':1,'version':'2.2','mode':mode,'generated_at':now.isoformat(),'items':items,'events':events,'errors':errors}

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['demo','live'],default='demo');p.add_argument('--output',type=Path,default=Path('site/data/macro.json'));p.add_argument('--overrides',type=Path,default=Path('macro_overrides.json'));p.add_argument('--now');p.add_argument('--previous',type=Path);args=p.parse_args()
    logging.basicConfig(level=logging.INFO); now=dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('--now must include timezone')
    d=generate(args.mode,now,args.overrides)
    # Preserve previously retrieved observations if a source becomes unavailable, explicitly marked.
    if args.mode=='live' and args.previous and args.previous.exists():
        try:
            old=json.loads(args.previous.read_text(encoding='utf-8'))
            if old.get('mode')=='live' and old.get('schema')==1:
                lookup={i['id']:i for i in old['items']}
                for i in d['items']:
                    prev=lookup.get(i['id'],{})
                    if not i['history'] and prev.get('history'):
                        for k in ('history','latest','previous'):i[k]=prev.get(k)
                        i['cached_from']=prev.get('cached_from',old['generated_at'])
                        d['errors'].append(i['name']+'：保留旧观察值')
        except (ValueError,OSError,KeyError,TypeError):pass
    from .macro_review import add_review
    add_review(d,args.previous)
    args.output.parent.mkdir(parents=True,exist_ok=True);temp=args.output.with_suffix('.tmp');temp.write_text(json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8');temp.replace(args.output)
    LOG.info('Macro snapshot %s: %d indicators, %d events, %d warnings',args.mode,len(d['items']),len(d['events']),len(d['errors']))
if __name__=='__main__':main()
