"""FR-8: persistent candidate events, opt-in settings and isolated SMTP retries."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from src import notifications as n
from src.store_poc import store, process_stored
from src.manual_demos import demo_posts


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/'test.sqlite3'
        self.conn=sqlite3.connect(self.db);self.addCleanup(self.conn.close)
        store(self.conn,[]);process_stored(self.conn);self.conn.commit()
        self.sender=MagicMock()

    def enable(self):n.save_settings(self.conn,True,'email','admin@example.org')
    def ingest(self):
        with self.conn:store(self.conn,demo_posts());process_stored(self.conn)

    def test_new_candidates_and_repeated_fetch(self):
        """Verifies FR-8: each new candidate queues once; replay does not repeat."""
        self.enable();self.ingest();count=len(demo_posts())
        self.assertEqual(n.summary(self.conn)['pending'],count)
        self.ingest();self.assertEqual(n.summary(self.conn)['pending'],count)
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=10),count)
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=20),0)
        self.assertEqual(self.sender.call_count,count)

    def test_disabled_and_no_retrospective_delivery(self):
        """Verifies FR-8: disabled events and old candidates are not backfilled."""
        self.ingest();self.enable();self.ingest()
        self.assertEqual(n.summary(self.conn)['pending'],0)

    def test_rollback_and_restart(self):
        """Verifies FR-3/8: candidate event rolls back; committed outbox persists."""
        self.enable()
        self.conn.execute('BEGIN')
        store(self.conn,demo_posts());process_stored(self.conn)
        self.conn.rollback()
        self.assertEqual(n.summary(self.conn)['pending'],0)
        self.ingest()
        with closing(sqlite3.connect(self.db)) as reopened:
            self.assertEqual(n.summary(reopened)['pending'],len(demo_posts()))

    def test_retry_does_not_change_posts(self):
        """Verifies FR-8: failure persists sanitized type and retries after delay."""
        self.enable();self.ingest()
        before=self.conn.execute('SELECT * FROM posts').fetchall()
        bad=MagicMock(side_effect=RuntimeError('SECRET SMTP RESPONSE'))
        self.assertEqual(n.deliver_pending(self.conn,bad,now=10),0)
        self.assertEqual(n.summary(self.conn)['error'],'RuntimeError')
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=11),0)
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=70),len(demo_posts()))
        self.assertEqual(self.conn.execute('SELECT * FROM posts').fetchall(),before)
        self.assertNotIn('SECRET',str(self.conn.execute('SELECT * FROM notification_outbox').fetchall()))

    def test_settings_validation_and_paused_queue(self):
        """Verifies FR-8: only a valid email channel can be enabled; disable pauses."""
        for address in ('','bad','a@example.org\r\nBcc: bad@example.org'):
            with self.assertRaises(ValueError):n.save_settings(self.conn,True,'email',address)
        with self.assertRaises(ValueError):n.save_settings(self.conn,True,'sms','123')
        self.enable();self.ingest();n.save_settings(self.conn,False,'email','admin@example.org')
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=10),0)
        self.sender.assert_not_called()

    def test_filtered_posts_do_not_notify(self):
        """Verifies FR-4/8: only becoming a candidate creates a notification."""
        from src.relevance import mark_candidates
        self.enable()
        with self.conn:
            store(self.conn,demo_posts());mark_candidates(self.conn,demo_posts(),[lambda p:False])
        self.assertEqual(n.summary(self.conn)['pending'],0)
        with self.conn:process_stored(self.conn)
        self.assertEqual(n.summary(self.conn)['pending'],len(demo_posts()))

    def test_smtp_tls_and_credentials_do_not_enter_settings(self):
        """Verifies FR-8: authenticated TLS transport, injected environment secrets."""
        env={'ASAP_SMTP_HOST':'smtp.example.org','ASAP_SMTP_FROM':'asap@example.org','ASAP_SMTP_USERNAME':'user','ASAP_SMTP_PASSWORD':'test-secret'}
        with patch.dict('os.environ',env,clear=True),patch('src.notifications.smtplib.SMTP') as smtp:
            n.send_email('admin@example.org','bluesky','native-id')
            client=smtp.return_value.__enter__.return_value
            client.starttls.assert_called_once()
            client.login.assert_called_once_with('user','test-secret')
            message=client.send_message.call_args.args[0]
            self.assertEqual(message['To'],'admin@example.org')
            self.assertNotIn('test-secret',message.as_string())
        self.assertNotIn('password',n.settings(self.conn))


    def test_post_events_share_one_message_per_recipient(self):
        from src.notification_mail import message
        events={'new_post':True,'ai_review':True,'duplicates':True}
        n.save_settings(self.conn,True,'email','one@example.org,two@example.org',events)
        with patch('src.notifications.time.time',return_value=100):
            self.ingest()
            post=demo_posts()[0];platform=post['platform'];identity=post['post_id']
            n.queue_event(self.conn,'ai_review',platform+':'+identity,'review',platform,identity)
            self.conn.execute('INSERT OR REPLACE INTO duplicate_candidates VALUES (?,?,?)',(platform,identity,'group-test'))
            n.queue_event(self.conn,'duplicates','group-test','v1','duplicates','group-test')
        rows=self.conn.execute('SELECT events_json FROM notification_outbox WHERE platform=? AND post_id=?',(platform,identity)).fetchall()
        self.assertEqual(len(rows),2)
        import json
        self.assertEqual(set(json.loads(rows[0][0])),set(events))
        with patch('src.notifications.smtp_ready',return_value=True),patch('src.notifications.send_email') as send:
            self.assertEqual(n.deliver_pending(self.conn,now=159),0)
            n.deliver_pending(self.conn,now=160)
            calls=[c for c in send.call_args_list if c.args[1:]==(platform,identity)]
            self.assertEqual(len(calls),2)
            mail=message(*calls[0].args,**calls[0].kwargs)
            plain=mail.get_body(preferencelist=('plain',)).get_content()
            for event in events:self.assertIn(n.EVENTS[event][0],plain)
            self.assertIn(post['text'][:100],plain)
        # A late repeated review of unchanged content must not send a second mail.
        n.queue_event(self.conn,'ai_review',platform+':'+identity,'review-again',platform,identity)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM notification_outbox WHERE platform=? AND post_id=? AND state='pending'",(platform,identity)).fetchone()[0],0)

    def test_waits_for_asynchronous_ai_before_sending(self):
        from src.review_ai import initialize
        n.save_settings(self.conn,True,'email','admin@example.org',{'new_post':True,'ai_review':True})
        initialize(self.conn)
        self.conn.execute('CREATE TABLE ai_queue_preferences(id INTEGER PRIMARY KEY,enabled INTEGER)')
        self.conn.execute('INSERT INTO ai_queue_preferences VALUES (1,1)')
        with patch('src.notifications.time.time',return_value=100):self.ingest()
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=161),0)
        post=demo_posts()[0];platform=post['platform'];identity=post['post_id']
        self.conn.execute("INSERT INTO ai_suggestions(platform,post_id,fingerprint,policy,model,status,recommendation,reason,actor,created_at) VALUES (?,?,?,'policy','model','complete','needs_review','Check this','ai',100)",(platform,identity,n._post_version(self.conn,platform,identity,review=True)))
        n.queue_event(self.conn,'ai_review',platform+':'+identity,'v1',platform,identity)
        self.assertEqual(n.deliver_pending(self.conn,self.sender,now=162),1)
        self.assertEqual(set(self.sender.call_args.kwargs['details']['events']),{'new_post','ai_review'})
        # Unavailable moderation cannot leave email blocked forever.
        self.assertGreater(n.deliver_pending(self.conn,self.sender,now=701),0)
