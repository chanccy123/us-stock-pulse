import datetime as dt
import json
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from pulse import macro as m
from pulse.macro_review import add_review

NOW=dt.datetime(2026,12,14,12,tzinfo=dt.timezone.utc)

def test_catalog_and_demo(tmp_path):
    assert len(m.CAT)==len({r[0] for r in m.CAT})==28
    assert sum(r[2]==5 for r in m.CAT)==11
    d=m.generate('demo',NOW,tmp_path/'missing.json')
    assert len(d['items'])==28 and d['mode']=='demo'
    assert all(e['schedule_status']=='模拟日期' for e in d['events'])
    with patch('pulse.macro_review.requests.post',side_effect=AssertionError('demo must not call API')):
        add_review(d)
    assert d['review']['kind']=='rules'
    json.dumps(d,allow_nan=False)

def test_timezones_dst():
    assert m.stamp(dt.date(2026,1,10),dt.time(8,30)).startswith('2026-01-10T13:30')
    assert m.stamp(dt.date(2026,7,10),dt.time(8,30)).startswith('2026-07-10T12:30')

def test_ics_parser():
    text='BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Employment Situation for November 2026\r\nDTSTART;TZID=America/New_York:20261204T083000\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Consumer Price Index\r\nDTSTART:20261216T133000Z\r\nEND:VEVENT\r\nEND:VCALENDAR'
    es=m.parse_ics(text);assert len(es)==5
    assert es[0]['at']=='2026-12-04T13:30:00+00:00'
    assert {e['id'] for e in es}=={'nfp','unrate','wages','cpi','core_cpi'}

def test_ics_unknown_zone_rejected():
    assert m.parse_ics('BEGIN:VEVENT\nSUMMARY:Consumer Price Index\nDTSTART;TZID=Asia/Tokyo:20261204T083000\nEND:VEVENT')==[]

def test_missing_month_not_bridged():
    s=pd.Series([100.,120.],index=pd.to_datetime(['2026-01-01','2026-03-01']))
    assert m.transform(s,'mom').isna().all()
    assert m.transform(s,'diff').isna().all()

def test_monthly_change_and_yoy():
    s=pd.Series(range(100,114),index=pd.date_range('2025-01-01',periods=14,freq='MS'),dtype=float)
    assert round(m.transform(s,'mom').iloc[-1],4)==round((113/112-1)*100,4)
    assert round(m.transform(s,'yoy').iloc[-1],4)==round((113/101-1)*100,4)

def test_nfp_units():
    s=pd.Series([10000.,10125.],index=pd.date_range('2026-01-01',periods=2,freq='MS'))
    assert m.observations(m.META['nfp'],{'PAYEMS':s})[-1]['value']==125

def test_manual_actual_requires_past_timestamp_and_source(tmp_path):
    d=m.generate('demo',NOW,tmp_path/'x');d['events']=[]
    o={'events':[{'id':'nfp','date':'2026-12-15','at':'2026-12-15T08:30:00-05:00','source':'https://www.bls.gov/','actual':1,'expected':2}, {'id':'cpi','date':'2026-12-13','at':'2026-12-13T08:30:00-05:00','source':'https://www.bls.gov/','actual':2}, {'id':'ppi','date':'2026-12-13','source':'javascript:alert(1)','actual':2}]}
    m.merge_overrides(d['events'],d['items'],o,NOW)
    assert len(d['events'])==2 and 'actual' not in d['events'][0] and d['events'][1]['actual']==2

def test_fed_strategy_meeting_no_rate_decision():
    with patch('pulse.macro.get',side_effect=OSError()):
        es=m.fed_events(NOW.date())
    assert not any(e['date']=='2027-10-27' and e['id']=='fomc' for e in es)
    assert any(e['date']=='2027-11-17' and e['id']=='sep' for e in es)

def test_mich_prelim_final_holiday():
    es=m.mich_events(NOW.date());assert any(e['date']=='2027-03-25' and e['title']=='终值' and e['at'] is None for e in es)

def test_unavailable_sources_do_not_invent_actuals(tmp_path):
    with patch('pulse.macro.get',side_effect=OSError()):
        d=m.generate('live',NOW,tmp_path/'missing')
    assert d['errors'] and all(i['latest'] is None for i in d['items'])
    assert all('actual' not in e for e in d['events'])

def test_fed_hold_previous_change():
    ix=pd.date_range('2026-01-01',periods=3)
    hist=m.observations(m.META['fomc'],{'DFEDTARL':pd.Series([3.,3.,3.25],index=ix),'DFEDTARU':pd.Series([3.25,3.25,3.5],index=ix)})
    assert len(hist)==2 and hist[-1]['secondary']==3.5

def test_bea_combined_gdp_and_pce_schedule():
    from types import SimpleNamespace
    raw=b'<table><tr><td>December 23 8:30 AM</td><td>News</td><td>GDP (Third Estimate), Industries, Corporate Profits, State GDP, and State Personal Income, 3rd Quarter 2026</td></tr><tr><td>December 23 8:30 AM</td><td>News</td><td>Personal Income and Outlays, November 2026</td></tr><tr><td>December 10 8:30 AM</td><td>News</td><td>GDP by State, 2025</td></tr></table>'
    with patch('pulse.macro.get',return_value=SimpleNamespace(content=raw)):
        events=m.bea_events(NOW.date())
    assert {e['id'] for e in events}=={'gdp','pce','core_pce'}
    assert any(e['at']=='2026-12-23T13:30:00+00:00' for e in events)

def test_census_retail_schedule():
    from types import SimpleNamespace
    raw=b'<table><tr><td>Advance Monthly Sales for Retail and Food Services</td><td>January 15, 2027</td><td>8:30 AM</td><td>December 2026</td></tr></table>'
    with patch('pulse.macro.get',return_value=SimpleNamespace(content=raw)):
        events=m.census_events(NOW.date())
    assert {e['id'] for e in events}=={'retail','retail_control'}
    assert events[0]['period']=='December 2026'

def test_macro_ai_optional_and_reuse(tmp_path,monkeypatch):
    from types import SimpleNamespace
    d=m.generate('demo',NOW,tmp_path/'x');d['mode']='live'
    monkeypatch.setenv('MACRO_AI_ENABLED','true');monkeypatch.setenv('AI_PROVIDER','deepseek');monkeypatch.setenv('DEEPSEEK_API_KEY','test-only')
    response=SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'choices':[{'finish_reason':'stop','message':{'content':'测试复盘'}}]})
    with patch('pulse.macro_review.requests.post',return_value=response) as post:
        add_review(d);assert d['review']['kind']=='ai';assert post.call_count==1
    previous=tmp_path/'old.json';previous.write_text(json.dumps(d))
    with patch('pulse.macro_review.requests.post',side_effect=AssertionError('same data must reuse')) as post:
        add_review(d,previous);assert post.call_count==0 and d['review']['kind']=='ai'
