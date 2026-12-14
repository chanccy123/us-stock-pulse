import json
import numpy as np
import pandas as pd
import pytest
from pulse.calendar import completed_sessions
from pulse.metrics import breadth, percentile, sentiment, build
from pulse.sources import demo, extract_field, universe

@pytest.fixture(scope='module')
def bundle():
    return demo(completed_sessions('2025-11-28T19:30:00Z'))

def test_exchange_holiday_and_early_close():
    # US Thanksgiving and Black Friday 2025: close at 13:00 ET (18 UTC).
    assert str(completed_sessions('2025-11-27T23:00:00Z')[-1].date())=='2025-11-26'
    assert str(completed_sessions('2025-11-28T18:59:00Z')[-1].date())=='2025-11-26'
    assert str(completed_sessions('2025-11-28T19:00:00Z')[-1].date())=='2025-11-28'

def test_dst():
    assert str(completed_sessions('2025-07-07T20:59:00Z')[-1].date())=='2025-07-03'
    assert str(completed_sessions('2025-07-07T21:00:00Z')[-1].date())=='2025-07-07'

def test_percentile_midrank_and_no_future():
    s=pd.Series([1,2,3,3,9,100])
    a=percentile(s,window=3,minimum=3)
    assert a.iloc[3]==pytest.approx(100*(2+.5)/3)
    assert a.iloc[4]==100
    assert percentile(s.iloc[:5],3,3).iloc[-1]==a.iloc[4]
    assert percentile(pd.Series([1,2,np.nan,4]),3,3).isna().all()

def test_breadth_missing_not_flat():
    c=pd.DataFrame(np.ones((4,10))*100)
    c.iloc[-1,0]=101;c.iloc[-1,1]=99;c.iloc[-1,2]=np.nan
    b=breadth(c).iloc[-1]
    assert b.coverage==90 and b.flat_count==7 and b.eligible==9
    assert b.advance==pytest.approx(100/9)
    c.iloc[-1,3]=np.nan
    assert pd.isna(breadth(c).iloc[-1].advance)

def test_breakout_excludes_current():
    c=pd.DataFrame({'A':np.arange(1,255,dtype=float)})
    assert breadth(c).iloc[-1].newhigh==100

def test_score_and_missing_factor(bundle):
    u,a,r,v,f=bundle;b=breadth(a[u.index]);s,p,w=sentiment(b,a,f)
    assert 0<=s.iloc[-1]<=100 and w.iloc[-1]==pytest.approx(1)
    no_credit=f.copy();no_credit['BAMLH0A0HYM2']=np.nan
    s,p,w=sentiment(b,a,no_credit)
    assert 0<=s.iloc[-1]<=100 and w.iloc[-1]==pytest.approx(.9)
    no_vix=a.copy();no_vix['^VIX']=np.nan
    s,p,w=sentiment(b,no_vix,no_credit)
    assert pd.isna(s.iloc[-1]) and w.iloc[-1]==pytest.approx(.7)

def test_snapshot_and_coverage_gate(bundle):
    u,a,r,v,f=bundle
    d=build(u,a,r,v,f,'demo','test');json.dumps(d,allow_nan=False)
    assert len(d['sectors'])==11 and len(d['indices'])==4 and len(d['history'])==120
    assert d['universe']['coverage']==100 and len(d['scanner'])==len(u)
    assert d['mode']=='demo'
    bad=a.copy();bad.loc[bad.index[-1],u.index[:10]]=np.nan
    with pytest.raises(RuntimeError,match='coverage'):build(u,bad,r,v,f,'demo','test')

def test_yfinance_shape():
    ix=pd.date_range('2025-01-01',periods=2)
    cols=pd.MultiIndex.from_tuples([('Adj Close','A'),('Adj Close','B'),('Volume','A')])
    raw=pd.DataFrame([[1,2,4],[3,4,8]],index=ix,columns=cols)
    assert extract_field(raw,'Adj Close',['B','A']).iloc[-1].tolist()==[4,3]
    assert extract_field(raw.swaplevel(axis=1),'Adj Close',['A','B']).iloc[-1].tolist()==[3,4]
    assert extract_field(pd.DataFrame({'Close':[1,2]},index=ix),'Close',['A']).iloc[-1,0]==2

def test_csv_universe_validation(tmp_path):
    p=tmp_path/'u.csv';pd.DataFrame({'symbol':['A'],'name':['A'],'sector':['Tech']}).to_csv(p,index=False)
    with pytest.raises(RuntimeError,match='size'):universe(p)
