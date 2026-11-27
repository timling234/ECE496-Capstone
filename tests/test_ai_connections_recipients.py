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

    def test_comparison_bypasses_rules_records_disagreements_and_stops_after_error(self):
        model=Mock();model.review.side_effect=[dict(recommendation='approve',reason='Wrongly approved test'),RuntimeError('private key must not be logged')]
        report=compare([('mock',model)],[dict(id='test',expected='reject',text='test2')])
        self.assertEqual(len(report['results']),2)
        self.assertEqual(report['results'][0]['rule_decision'],'reject')
        self.assertEqual(report['summary'][0]['false_approve'],1)
        self.assertFalse(model.review.call_args.kwargs['apply_rules'])
        self.assertNotIn('private key',json.dumps(report))
        self.assertIn('Appendix',markdown(report))
