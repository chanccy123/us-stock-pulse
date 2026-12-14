import json
from unittest.mock import Mock
import pytest
import requests
import pulse.advanced as adv

@pytest.fixture
def snapshot(monkeypatch):
    for key in ('AI_PROVIDER','DEEPSEEK_API_KEY','OPENAI_API_KEY','DEEPSEEK_MODEL','OPENAI_MODEL'):
        monkeypatch.delenv(key, raising=False)
    return {'mode':'live','as_of':'2025-11-28','generated_at':'2025-11-28T21:00:00Z',
            'indices':[],'sentiment':{'regime':'中性','score':50},
            'breadth':{'advance':50,'above50':50},'sectors':[],'macro':[],
            'universe':{},'theme_rotation':[],'scanner':[]}

def response(provider, text='测试复盘', finish=True):
    r=Mock()
    if provider=='deepseek':
        r.json.return_value={'choices':[{'finish_reason':'stop' if finish else 'length','message':{'content':text}}]}
    else:
        r.json.return_value={'status':'completed' if finish else 'incomplete','output':[{'type':'message','content':[{'type':'output_text','text':text}]}]}
    return r

def test_auto_deepseek_first(snapshot, monkeypatch):
    monkeypatch.setenv('DEEPSEEK_API_KEY','deep-fake-secret');monkeypatch.setenv('OPENAI_API_KEY','open-fake-secret')
    post=Mock(return_value=response('deepseek'));monkeypatch.setattr(adv.requests,'post',post)
    result=adv.daily_review(snapshot);args,kw=post.call_args
    assert result['kind']=='ai' and result['provider']=='deepseek' and result['model']=='deepseek-flash'
    assert post.call_count==1 and args[0]=='https://api.deepseek.com/chat/completions'
    assert kw['headers']['Authorization']=='Bearer deep-fake-secret' and kw['json']['thinking']=={'type':'disabled'}
    assert kw['allow_redirects'] is False and 'deep-fake-secret' not in json.dumps(result)

def test_auto_openai_only(snapshot, monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','open-fake-secret');post=Mock(return_value=response('openai'));monkeypatch.setattr(adv.requests,'post',post)
    result=adv.daily_review(snapshot);args,kw=post.call_args
    assert result['provider']=='openai' and args[0]=='https://api.openai.com/v1/responses' and kw['json']['store'] is False

def test_auto_fallback(snapshot, monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','open-fake-secret');monkeypatch.setenv('DEEPSEEK_API_KEY','deep-fake-secret')
    post=Mock(side_effect=[requests.Timeout(),response('openai')]);monkeypatch.setattr(adv.requests,'post',post)
    result=adv.daily_review(snapshot)
    assert result['provider']=='openai' and post.call_count==2 and 'DeepSeek 调用失败' in result['status']

@pytest.mark.parametrize('mode',['demo','rules','invalid','no_key'])
def test_no_paid_call(snapshot, monkeypatch, mode):
    if mode!='no_key': monkeypatch.setenv('DEEPSEEK_API_KEY','fake-key')
    if mode=='demo': snapshot['mode']='demo'
    elif mode!='no_key': monkeypatch.setenv('AI_PROVIDER',mode)
    post=Mock();monkeypatch.setattr(adv.requests,'post',post)
    assert adv.daily_review(snapshot)['kind']=='rules';post.assert_not_called()

@pytest.mark.parametrize('finish,text',[(False,'partial'),(True,'  ')])
def test_explicit_provider_no_paid_fallback(snapshot, monkeypatch, finish, text):
    monkeypatch.setenv('AI_PROVIDER','deepseek');monkeypatch.setenv('DEEPSEEK_API_KEY','fake-key');monkeypatch.setenv('OPENAI_API_KEY','fake-other')
    post=Mock(return_value=response('deepseek',text,finish));monkeypatch.setattr(adv.requests,'post',post)
    assert adv.daily_review(snapshot)['kind']=='rules' and post.call_count==1

def test_http_error_no_secret(snapshot, monkeypatch, caplog):
    monkeypatch.setenv('DEEPSEEK_API_KEY','fake-private-key')
    r=requests.Response();r.status_code=401
    post=Mock(side_effect=requests.HTTPError('fake-private-key',response=r));monkeypatch.setattr(adv.requests,'post',post)
    result=adv.daily_review(snapshot)
    assert result['kind']=='rules' and 'HTTP 401' in result['status']
    assert 'fake-private-key' not in str(result) and 'fake-private-key' not in caplog.text
