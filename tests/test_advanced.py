import json
import numpy as np
import pandas as pd
from pulse.calendar import completed_sessions
from pulse.sources import demo
from pulse.metrics import build
from pulse.advanced import synthetic_ohlc, theme_rotation, chart_data, daily_review, export_charts

def test_v2_demo_chart_and_review(tmp_path, monkeypatch):
    u,a,r,v,f=demo(completed_sessions('2025-11-28T19:30:00Z'))
    d=build(u,a,r,v,f,'demo','test'); o=synthetic_ohlc(r)
    d['theme_rotation']=theme_rotation(a)
    assert len(d['theme_rotation'])==16
    assert all(0<=t['coverage']<=t['total'] for t in d['theme_rotation'])
    c=chart_data('NVDA',a,r,v,o)
    assert len(c['rows'])==252 and c['rows'][-1][0]==d['as_of']
    assert all(row[3]<=min(row[1],row[4])<=max(row[1],row[4])<=row[2] for row in c['rows'])
    assert 0<=c['rows'][-1][9]<=100 and c['rows'][-1][8] is not None
    json.dumps(c,allow_nan=False)
    monkeypatch.setenv('OPENAI_API_KEY','not-a-real-key')
    assert daily_review(d)['kind']=='rules'
    # Test one export and matching snapshot identity (small universe, all valid ETFs remain).
    export_charts(d,a[['NVDA']],r[['NVDA']],v[['NVDA']],{k:x[['NVDA']] for k,x in o.items()},u.loc[['NVDA']],tmp_path)
    out=json.loads((tmp_path/'NVDA.json').read_text())
    assert out['generated_at']==d['generated_at'] and d['chart_symbols'][0]['symbol']=='NVDA'

def test_adjusted_ohlc_and_missing():
    ix=pd.date_range('2025-01-01',periods=40); raw=pd.DataFrame({'A':100.},index=ix); a=raw/2; v=raw*100
    o={'Open':raw*.99,'High':raw*1.01,'Low':raw*.98};o['Open'].iloc[-1,0]=np.nan
    rows=chart_data('A',a,raw,v,o)['rows']
    assert rows[-2][1:5]==[49.5,50.5,49.,50.]
    assert rows[-2][9]==50 and rows[-1][4] is None

def test_ai_success_and_fallback(monkeypatch):
    u,a,r,v,f=demo(completed_sessions('2025-11-28T19:30:00Z'))
    d=build(u,a,r,v,f,'live','test');d['theme_rotation']=theme_rotation(a)
    monkeypatch.setenv('AI_PROVIDER','openai');monkeypatch.setenv('OPENAI_API_KEY','test-key');monkeypatch.setenv('OPENAI_MODEL','test-model')
    import pulse.advanced as adv
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'测试复盘'}]}]}
    def post(*args,**kwargs):
        assert kwargs['json']['store'] is False and kwargs['json']['model']=='test-model'
        return Response()
    monkeypatch.setattr(adv.requests,'post',post)
    assert daily_review(d)['kind']=='ai'
    def fail(*args,**kwargs): raise RuntimeError('test')
    monkeypatch.setattr(adv.requests,'post',fail)
    assert daily_review(d)['kind']=='rules'
