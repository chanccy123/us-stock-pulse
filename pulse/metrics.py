"""Pure numerical engine. No network, no look-ahead in rolling calculations."""
import numpy as np
import pandas as pd
from .config import *

def fraction(event, eligible, min_count):
    n=eligible.sum(axis=1)
    return (event & eligible).sum(axis=1).div(n.where(n>=min_count)) * 100

def breadth(close):
    minimum=int(np.ceil(close.shape[1]*MIN_COVERAGE))
    ret=close.pct_change(fill_method=None)*100; valid=ret.notna()
    out=pd.DataFrame(index=close.index)
    out['coverage']=valid.sum(axis=1)/close.shape[1]*100
    out['eligible']=valid.sum(axis=1)
    for key,cond in [('advance',ret>0),('decline',ret<0),('flat',ret==0),('up5',ret>=5),('up10',ret>=10),('up20',ret>=20),('down5',ret<=-5)]:
        out[key]=fraction(cond,valid,minimum)
    out['up_count']=(ret>0).sum(axis=1); out['down_count']=(ret<0).sum(axis=1); out['flat_count']=(ret==0).sum(axis=1)
    for days in [20,50,200]:
        ma=close.rolling(days,min_periods=days).mean()
        out[f'above{days}']=fraction(close>ma,close.notna() & ma.notna(),minimum)
    prior=close.shift(1); hi=prior.rolling(252,min_periods=252).max(); lo=prior.rolling(252,min_periods=252).min()
    eligible=close.notna() & hi.notna() & lo.notna()
    out['newhigh']=fraction(close>hi,eligible,minimum); out['newlow']=fraction(close<lo,eligible,minimum)
    out['highlow']=out.newhigh-out.newlow
    return out

def percentile(series, window=252, minimum=200):
    """Midrank against the previous 252 sessions, excluding the current session."""
    def rank(x):
        if not np.isfinite(x[-1]): return np.nan
        h=x[:-1]; h=h[np.isfinite(h)]
        if len(h)<minimum: return np.nan
        return 100*((h<x[-1]).sum()+.5*(h==x[-1]).sum())/len(h)
    return series.rolling(window+1,min_periods=minimum+1).apply(rank,raw=True)

def sentiment(b, adjusted, fred):
    f=pd.DataFrame({'advance':b.advance,'above50':b.above50,'highlow':b.highlow,'vix':-adjusted['^VIX'],'momentum':adjusted['SPY'].pct_change(20,fill_method=None)*100,'credit':-fred['BAMLH0A0HYM2'].ffill(limit=3).shift(1)})
    p=f.apply(percentile); w=pd.Series(WEIGHTS)
    covered=p.notna().mul(w).sum(axis=1)
    s=p.mul(w).sum(axis=1).div(covered.where(covered>=MIN_FACTOR_WEIGHT-1e-9))
    return s,p,covered

def num(x, digits=2):
    return round(float(x),digits) if pd.notna(x) and np.isfinite(x) else None

def record(row):
    return {k:num(v) for k,v in row.items()}

def change(s, days):
    if len(s)<=days or pd.isna(s.iloc[-1]) or pd.isna(s.iloc[-days-1]) or s.iloc[-days-1]==0: return None
    return num((s.iloc[-1]/s.iloc[-days-1]-1)*100)

def asset_rows(mapping,a,raw):
    spy=a['SPY']; sp20=change(spy,20); rows=[]
    for t,name in mapping.items():
        s=a[t]; r20=change(s,20)
        rows.append({'symbol':t,'name':name,'price':num(raw[t].iloc[-1]),'day':change(s,1),'week':change(s,5),'month':r20,'relative':num(r20-sp20) if r20 is not None and sp20 is not None else None})
    return rows

def scanner(u,a,raw,v):
    c=a[u.index]; r=c.pct_change(fill_method=None)*100
    vol=v[u.index]; ratio=vol.iloc[-1]/vol.shift(1).rolling(20,min_periods=20).mean().iloc[-1].replace(0,np.nan)
    hi20=c.shift(1).rolling(20).max().iloc[-1]; hi60=c.shift(1).rolling(60).max().iloc[-1]; hi252=c.shift(1).rolling(252).max().iloc[-1]
    result=[]
    for t in u.index:
        if pd.isna(r[t].iloc[-1]): continue
        flags=[]; day=r[t].iloc[-1]
        if day>=5: flags.append('涨幅≥5%')
        if day<=-5: flags.append('跌幅≥5%')
        for h,label in [(hi20,'20日新高'),(hi60,'60日新高'),(hi252,'52周新高')]:
            if pd.notna(h[t]) and c[t].iloc[-1]>h[t]: flags.append(label)
        if pd.notna(ratio[t]) and ratio[t]>=2: flags.append('放量≥2倍')
        if (r[t].tail(3)>0).all(): flags.append('连涨3日')
        result.append({'symbol':t,'name':str(u.at[t,'name']),'sector':str(u.at[t,'sector']),'price':num(raw[t].iloc[-1]),'day':num(day),'week':change(c[t],5),'month':change(c[t],20),'volume_ratio':num(ratio[t]),'flags':flags})
    return sorted(result,key=lambda x:x['day'],reverse=True)

def macro_rows(a,raw,f):
    out=[]
    for t,(name,unit) in MACRO.items():
        if t in f:
            available=f[t].dropna(); date=available.index[-1] if len(available) else None
            val=num(available.iloc[-1]) if date is not None else None
            lag=len(f.index[f.index>date]) if date is not None else None
            prev=available.iloc[-2] if len(available)>1 else np.nan
            delta=num(val-prev) if val is not None else None
            kind='pp' # yields/spreads are percentage-point changes
        else:
            date=raw.index[-1] if pd.notna(raw[t].iloc[-1]) else None; val=num(raw[t].iloc[-1]); lag=0 if date is not None else None; delta=change(a[t],1); kind='pct'
        out.append({'symbol':t,'name':name,'unit':unit,'value':val,'change':delta,'change_kind':kind,'date':date.date().isoformat() if date is not None else None,'stale':lag is None or lag>3})
    return out

def build(u,a,raw,v,f,mode,universe_source):
    b=breadth(a[u.index]); latest=b.iloc[-1]
    if latest.coverage<MIN_COVERAGE*100: raise RuntimeError(f'Latest session coverage {latest.coverage:.1f}% < {MIN_COVERAGE*100:.0f}%: refusing to publish')
    for t in [*INDEX,'SPY','^VIX']:
        if a[t].tail(2).isna().any(): raise RuntimeError(f'Missing current or prior close for {t}')
    s,p,w=sentiment(b,a,f)
    score=num(s.iloc[-1],1)
    regime='数据不足' if score is None else ['极度恐惧','恐惧','中性','贪婪','极度贪婪'][min(4,int(score//20))]
    scan=scanner(u,a,raw,v)
    yesterday=a[u.index].pct_change(fill_method=None).iloc[-2]>=.05
    follow=a[u.index].pct_change(fill_method=None).iloc[-1][yesterday]*100
    history=[{'date':d.date().isoformat(),'sentiment':num(s.loc[d],1),'spy':num(a.at[d,'SPY']),'advance':num(b.at[d,'advance']),'above50':num(b.at[d,'above50'])} for d in a.index[-120:]]
    return {'schema_version':1,'mode':mode,'as_of':a.index[-1].date().isoformat(),'generated_at':pd.Timestamp.now(tz='UTC').isoformat(),'universe':{'name':'模拟股票样本' if mode=='demo' else '当前标普500成分股','source':universe_source,'total':len(u),'eligible':int(latest.eligible),'coverage':num(latest.coverage)},'indices':asset_rows(INDEX,a,raw),'sentiment':{'score':score,'regime':regime,'available_weight':num(w.iloc[-1]*100),'factors':[{'key':k,'name':FACTOR_LABELS[k],'weight':num(WEIGHTS[k]*100),'score':num(p[k].iloc[-1],1)} for k in WEIGHTS]},'breadth':record(latest),'sectors':asset_rows(SECTOR,a,raw),'styles':asset_rows(STYLE,a,raw),'themes':asset_rows(THEME,a,raw),'macro':macro_rows(a,raw,f),'scanner':scan,'followthrough':{'count':int(yesterday.sum()),'observed':int(follow.count()),'avg':num(follow.mean()),'win':num((follow.dropna()>0).mean()*100)},'history':history,'notes':['收益率使用复权收盘价；展示价格使用未复权收盘价。','历史广度使用当前股票池回溯，存在幸存者偏差，不是可交易回测。','信用利差至少滞后一交易日用于评分；FRED 历史不是实时发布版本。','缺失因子不填0；可用权重不足80%时不生成情绪分数。']}
