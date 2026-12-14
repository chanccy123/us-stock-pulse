"""External adapters. No credentials are required for personal research."""
import io
import logging
import time
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from .config import REFERENCE

LOG = logging.getLogger(__name__)
WIKI = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
FRED = 'https://fred.stlouisfed.org/graph/fredgraph.csv'

def universe(csv=None):
    if csv:
        tab = pd.read_csv(csv)
        tab = tab.rename(columns={'Symbol':'symbol','Security':'name','GICS Sector':'sector'})
    else:
        r = requests.get(WIKI,headers={'User-Agent':'USStockPulse/1.0 (personal market research)'}, timeout=30)
        r.raise_for_status()
        tab = next(t for t in pd.read_html(io.StringIO(r.text)) if {'Symbol','Security','GICS Sector'} <= set(t.columns))
        tab = tab.rename(columns={'Symbol':'symbol','Security':'name','GICS Sector':'sector'})
    tab = tab[['symbol','name','sector']].dropna().copy()
    tab['symbol'] = tab.symbol.astype(str).str.strip().str.upper().str.replace('.','-',regex=False)
    tab = tab[tab.symbol.str.fullmatch(r'[A-Z0-9-]{1,12}')].drop_duplicates('symbol')
    if not 450 <= len(tab) <= 550:
        raise RuntimeError(f'Unexpected S&P 500 universe size: {len(tab)}; supply a verified CSV')
    return tab.set_index('symbol')

def extract_field(frame, field, tickers):
    if frame is None or frame.empty:
        return pd.DataFrame(columns=tickers, dtype=float)
    if isinstance(frame.columns,pd.MultiIndex):
        for level in range(frame.columns.nlevels):
            if field in frame.columns.get_level_values(level):
                out = frame.xs(field, axis=1, level=level).copy()
                break
        else: return pd.DataFrame(columns=tickers,dtype=float)
    elif field in frame.columns and len(tickers)==1:
        out=frame[[field]].rename(columns={field:tickers[0]})
    else: return pd.DataFrame(columns=tickers,dtype=float)
    out.index=pd.DatetimeIndex(out.index).tz_localize(None).normalize()
    return out[~out.index.duplicated(keep='last')].sort_index().reindex(columns=tickers).apply(pd.to_numeric,errors='coerce')

def prices(tickers, sessions, batch_size=50, include_ohlc=False):
    import yfinance as yf
    tickers=list(dict.fromkeys(tickers)); close=[]; raw=[]; volume=[]; extras={k:[] for k in ("Open","High","Low")}
    for i in range(0,len(tickers),batch_size):
        batch=tickers[i:i+batch_size]; pieces={k:pd.DataFrame(index=sessions,columns=batch,dtype=float) for k in ['Close','Adj Close','Volume']+ (list(extras) if include_ohlc else [])}
        pending=batch
        for attempt in range(3):
            try:
                frame=yf.download(pending,start=sessions[0].date().isoformat(),end=(sessions[-1]+pd.Timedelta(days=1)).date().isoformat(),interval='1d',auto_adjust=False,threads=4,progress=False,timeout=25,ignore_tz=True,multi_level_index=True)
                for field in pieces:
                    part=extract_field(frame,field,pending).reindex(sessions)
                    pieces[field].update(part)
                pending=[t for t in batch if pd.isna(pieces['Adj Close'].at[sessions[-1],t]) or pd.isna(pieces['Adj Close'].at[sessions[-2],t])]
                if not pending: break
            except Exception as e: LOG.warning('Batch %s attempt %s: %s',i,attempt+1,e)
            if attempt<2: time.sleep(2**(attempt+1))
        raw.append(pieces['Close']); close.append(pieces['Adj Close']); volume.append(pieces['Volume'])
        if include_ohlc:
            for k in extras: extras[k].append(pieces[k])
        LOG.info('Price batch %s/%s; %s missing recent close',min(i+batch_size,len(tickers)),len(tickers),len(pending))
        time.sleep(.4)
    a,r,v=(pd.concat(x,axis=1).reindex(index=sessions,columns=tickers) for x in [close,raw,volume])
    result=(a.where(a>0),r.where(r>0),v.where(v>=0))
    if include_ohlc:
        return (*result,{k:pd.concat(parts,axis=1).reindex(index=sessions,columns=tickers) for k,parts in extras.items()})
    return result

def fred(sessions):
    result=pd.DataFrame(index=sessions)
    for code in ['DGS2','DGS10','BAMLH0A0HYM2']:
        try:
            r=requests.get(FRED,params={'id':code,'cosd':str(sessions[0].date()),'coed':str(sessions[-1].date())},timeout=30)
            r.raise_for_status(); t=pd.read_csv(io.StringIO(r.text),na_values=['.'])
            series=pd.Series(pd.to_numeric(t[code],errors='coerce').values,index=pd.to_datetime(t.iloc[:,0])).sort_index().dropna()
            # Conservative next-session usage for sentiment; not vintage point-in-time.
            result[code]=series.reindex(sessions)
        except Exception as e:
            LOG.warning('FRED %s unavailable: %s',code,e); result[code]=np.nan
    return result


def demo(sessions):
    """Deterministic synthetic prices, not a reproduction of real market history."""
    rng=np.random.default_rng(42)
    groups={'Information Technology':['AAPL','MSFT','NVDA','AMD','AVGO','CRM'], 'Financials':['JPM','BAC','GS','MS','V','MA'], 'Health Care':['UNH','JNJ','LLY','MRK','ABBV','PFE'], 'Energy':['XOM','CVX','COP','EOG','SLB','OXY'], 'Industrials':['CAT','GE','HON','BA','UNP','UPS'], 'Consumer Discretionary':['AMZN','TSLA','HD','MCD','NKE','LOW'], 'Communication Services':['GOOGL','META','NFLX','DIS','TMUS','VZ'], 'Consumer Staples':['PG','KO','PEP','WMT','COST','MDLZ'], 'Utilities':['NEE','DUK','SO','AEP','EXC','SRE'], 'Real Estate':['PLD','AMT','EQIX','O','WELL','SPG'], 'Materials':['LIN','APD','SHW','FCX','NEM','DOW']}
    u=pd.DataFrame([(t,t,g) for g,ts in groups.items() for t in ts],columns=['symbol','name','sector']).set_index('symbol')
    ts=list(dict.fromkeys([*u.index,*REFERENCE])); n=len(sessions)
    market=rng.normal(.00045,.009,n); market[-1]=.007
    changes=market[:,None]+rng.normal(0,.017,(n,len(ts)))
    base=rng.uniform(35,350,len(ts)); a=pd.DataFrame(base*np.exp(np.cumsum(changes,axis=0)),index=sessions,columns=ts)
    for t,b in {'^GSPC':5800,'^IXIC':19000,'^DJI':43000,'^RUT':2200,'SPY':580,'DX-Y.NYB':103}.items():
        a[t]=b*np.exp(np.cumsum(market)-np.cumsum(market)[-1]);
    a['^VIX']=np.clip(20-market*300+rng.normal(0,2,n),10,45)
    v=pd.DataFrame(rng.integers(200000,12000000,(n,len(ts))),index=sessions,columns=ts,dtype=float)
    a.loc[sessions[-1],u.index[:4]]=a.loc[sessions[-2],u.index[:4]].values*np.array([1.063,1.108,1.035,.944]); v.loc[sessions[-1],u.index[:3]]*=4
    f=pd.DataFrame({'DGS2':4.0+np.sin(np.arange(n)/42)*.3,'DGS10':4.2+np.sin(np.arange(n)/65)*.4,'BAMLH0A0HYM2':3.3+np.sin(np.arange(n)/30)*.5},index=sessions)
    return u,a,a.copy(),v,f
