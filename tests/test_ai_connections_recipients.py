"""Focused checks for the new connection, recipient fan-out and evaluation boundary."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from src import notifications as n
from src import cloud_ai as c
from src.ai_evaluation import compare,markdown
from src.review_ai import POLICY


class NewMeetingFeatures(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.conn=sqlite3.connect(Path(self.temp.name)/'workspace.sqlite3');self.addCleanup(self.conn.close)

    def test_multi_recipient_events_are_independent_and_removed_address_is_cancelled(self):
        n.save_settings(self.conn,True,'email','one@example.org\ntwo@example.org\nONE@example.org',{'reauth':True})
        n.queue_event(self.conn,'reauth','x:account')
        n.queue_event(self.conn,'reauth','x:account')
        self.assertEqual(n.summary(self.conn)['pending'],2)
        def send(address,*args,**kwargs):
            if address.startswith('one'):raise RuntimeError('delivery unavailable')
        self.assertEqual(n.deliver_pending(self.conn,send,now=10),1)
        n.save_settings(self.conn,True,'email','two@example.org',{'reauth':True})
        self.assertEqual(n.deliver_pending(self.conn,Mock(),now=100),0)
        self.assertEqual(self.conn.execute("SELECT state FROM notification_outbox WHERE recipient='one@example.org'").fetchone()[0],'cancelled')
        with self.assertRaises(ValueError):n.parse_recipients('a@b.org\r\nBcc: victim@example.org')

    def test_cloud_secret_is_private_and_endpoint_change_cannot_reuse_key(self):
        values=dict(provider='cloud',base_url='https://api.example.org/v1',cloud_model='example-model',api_key='private-test-key')
        c.save(self.conn,values)
        self.assertNotIn('private-test-key',str(c.config(self.conn)))
        self.assertNotIn('private-test-key',self.conn.execute('SELECT secret FROM ai_connection').fetchone()[0])
        model=c.make_model(self.conn,Mock(),dict(policy=POLICY))
        response=Mock(status_code=200)
        response.iter_content.return_value=[json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"recommendation":"approve","reason":"Useful update"}'))],usage=dict(prompt_tokens=12,completion_tokens=9))).encode()]
        response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        session=Mock();session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False);session.post.return_value=response
        with patch.object(c,'pinned_endpoint',return_value=('https://93.184.216.34/v1/chat/completions','api.example.org')),patch.object(c.requests,'Session',return_value=session):
            self.assertEqual(model.review(dict(text='Research update',platform='x'))['recommendation'],'approve')
        self.assertEqual(session.post.call_count,1)
        self.assertFalse(session.post.call_args.kwargs['allow_redirects'])
        with self.assertRaises(ValueError):c.save(self.conn,dict(values,base_url='https://other.example.org/v1',api_key=''))
        self.assertEqual(c.config(self.conn)['base_url'],values['base_url'])
        for url in ['http://example.org/v1','https://127.0.0.1/v1','https://host.internal/v1']:
            with self.assertRaises(ValueError):c.validate_url(url)

    def test_added_keys_are_checked_masked_and_selected_without_more_requests(self):
        from html import escape
        from src import ai_credentials as keys
        from src.ai_controls import add_key_controls,model_options
        c.config(self.conn);self.conn.commit()
        values=dict(platform='openrouter',api_key='private-added-key')
        with patch.object(keys,'get_json',side_effect=[{'data':{'label':'fixture'}},{'data':[{'id':'test/chat-model'}]}]) as request:
            self.assertEqual(keys.add(self.conn,values),('OpenRouter',1))
            self.assertEqual([call.args[1] for call in request.call_args_list],['/key','/models'])
            cfg=c.config(self.conn);key=cfg['keys'][0]
            self.assertEqual(cfg['provider'],'local')
            html=add_key_controls(dict(connection=cfg),'csrf',escape)
            self.assertIn('********',html);self.assertNotIn(values['api_key'],html)
            self.assertNotIn('private-added-key',str(cfg))
            chosen='cloud:'+key['id']+':test/chat-model'
            with self.conn:keys.activate(self.conn,chosen)
            self.assertEqual(c.config(self.conn)['cloud_model'],'test/chat-model')
            self.assertIn('selected',model_options(dict(connection=c.config(self.conn),local_model='local',model='cloud'),{'local':1},escape))
            self.assertEqual(request.call_count,2)
            with self.assertRaises(ValueError):keys.selection(self.conn,'cloud:'+key['id']+':unknown')
            other=sqlite3.connect(Path(self.temp.name)/'other.sqlite3')
            try:
                c.config(other)
                with self.assertRaises(ValueError):keys.selection(other,chosen)
            finally:other.close()
            keys.remove(self.conn,key['id'])
            self.assertEqual(c.config(self.conn)['provider'],'local')
            self.assertEqual(c.config(self.conn)['keys'],[])
        with patch.object(keys,'get_json',side_effect=ValueError('Invalid key')) as request:
            with self.assertRaises(ValueError):keys.add(self.conn,values)
            self.assertEqual(c.config(self.conn)['keys'],[])
            self.assertEqual(request.call_count,1)

    def test_comparison_bypasses_rules_records_disagreements_and_stops_after_error(self):
        model=Mock();model.review.side_effect=[dict(recommendation='approve',reason='Wrongly approved test'),RuntimeError('private key must not be logged')]
        report=compare([('mock',model)],[dict(id='test',expected='reject',text='test2')])
        self.assertEqual(len(report['results']),2)
        self.assertEqual(report['results'][0]['rule_decision'],'reject')
        self.assertEqual(report['summary'][0]['false_approve'],1)
        self.assertFalse(model.review.call_args.kwargs['apply_rules'])
        self.assertNotIn('private key',json.dumps(report))
        self.assertIn('Appendix',markdown(report))

    def test_claude_model_discovery_and_native_review(self):
        from src import ai_credentials as keys
        response=Mock(status_code=200)
        response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        session=Mock();session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
        session.get.return_value=response;session.post.return_value=response
        endpoint=('https://93.184.216.34/v1/chat/completions','api.anthropic.com')
        with patch.object(c,'pinned_endpoint',return_value=endpoint),patch.object(c.requests,'Session',return_value=session):
            response.iter_content.return_value=[b'{"data":[{"id":"claude-fixture"}]}']
            self.assertEqual(keys.add(self.conn,dict(platform='anthropic',api_key='private-fixture')),('Anthropic Claude',1))
            self.assertTrue(session.get.call_args.args[0].endswith('/v1/models'))
            self.assertIn('anthropic-version',session.get.call_args.kwargs['headers'])
            response.iter_content.return_value=[json.dumps(dict(content=[dict(type='text',text='{"recommendation":"approve","reason":"Useful update"}')],stop_reason='end_turn',usage=dict(input_tokens=12,output_tokens=9))).encode()]
            model=c.CloudModel(keys.PROVIDERS['anthropic'][1],'claude-fixture','private-fixture',POLICY)
            self.assertEqual(model.review(dict(text='Research update',platform='linkedin'))['recommendation'],'approve')
            args=session.post.call_args
            self.assertTrue(args.args[0].endswith('/v1/messages'))
            self.assertIn('system',args.kwargs['json'])
            self.assertEqual(args.kwargs['json']['messages'][0]['role'],'user')
            self.assertFalse(args.kwargs['allow_redirects'])
            self.assertEqual(model.last_usage['total_tokens'],21)
            self.assertEqual(session.post.call_count,1)

    def test_failed_cloud_add_returns_settings_error_notice(self):
        from urllib.parse import parse_qs,urlparse
        from src import ai_credentials as keys
        from tests.test_portal import PortalTests
        portal=PortalTests();portal.setUp();self.addCleanup(portal.doCleanups)
        portal.register(portal.a,'cloud-error@example.org')
        with patch.object(keys,'get_json',side_effect=ValueError('API verification failed (HTTP 401). Check the platform and key.')) as request:
            response=portal.post(portal.a,'/llm/connection',dict(action='add',platform='gemini',api_key='private-fixture'))
            self.assertEqual(response.status_code,303)
            query=parse_qs(urlparse(response.location).query)
            self.assertEqual(query['view'],['settings']);self.assertEqual(query['error'],['1'])
            page=portal.a.get(response.location)
            self.assertEqual(page.status_code,200)
            self.assertIn(b'HTTP 401',page.data);self.assertIn(b'<main',page.data)
            self.assertNotIn(b'private-fixture',page.data)
            for label in ['Google Gemini','Anthropic Claude','Groq','Mistral AI','xAI Grok','Together AI']:
                self.assertIn(label.encode(),page.data)
            self.assertEqual(request.call_count,1)
