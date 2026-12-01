"""FR-8: opt-in email outbox for newly queued review candidates. Independent code."""
import os
import json
import re
import smtplib
import ssl
import time


EVENTS={'ai_review':('AI needs human review','The AI flagged a post for human review. Open Review Queue.'),
        'reauth':('re-authentication needed','A connected source needs re-authentication. Open Sources.'),
        'duplicates':('possible duplicate detected','A possible duplicate group needs attention. Open Review Queue.'),
        'ai_published':('post published by AI','AI published a post to your public feed.'),
        'ai_rejected':('post rejected by AI','AI rejected a post.'),
        'new_post':('new post queued for review','A new post has been queued for review. Passing relevance does not approve publication.')}


def initialize(conn):
    # Individual DDL statements preserve the caller's ingestion transaction.
    conn.execute("CREATE TABLE IF NOT EXISTS notification_settings (id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL, channel TEXT NOT NULL, recipient TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS notification_outbox (id INTEGER PRIMARY KEY, platform TEXT NOT NULL, post_id TEXT NOT NULL, recipient TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0, error_type TEXT, sent_at REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS notification_seen (platform TEXT NOT NULL, post_id TEXT NOT NULL, PRIMARY KEY(platform,post_id))")
    conn.execute('CREATE TABLE IF NOT EXISTS notification_preferences (event TEXT PRIMARY KEY,enabled INTEGER NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS notification_events_seen (event TEXT NOT NULL,subject TEXT NOT NULL,version TEXT NOT NULL,PRIMARY KEY(event,subject,version))')
    if 'event' not in {r[1] for r in conn.execute('PRAGMA table_info(notification_outbox)')}:
        conn.execute("ALTER TABLE notification_outbox ADD COLUMN event TEXT NOT NULL DEFAULT 'new_post'")

    columns={r[1] for r in conn.execute('PRAGMA table_info(notification_outbox)')}
    for name,definition in (('events_json',"TEXT NOT NULL DEFAULT '{}'"),('post_version',"TEXT NOT NULL DEFAULT ''"),('queued_at','REAL NOT NULL DEFAULT 0'),('ready_at','REAL NOT NULL DEFAULT 0')):
        if name not in columns:conn.execute('ALTER TABLE notification_outbox ADD COLUMN '+name+' '+definition)


def _post_version(conn,platform,post_id,review=False):
    from .web_editorial import fingerprint
    from .editorial import table_exists
    if not table_exists(conn,'posts'):return ''
    row=conn.execute('SELECT text,created_at,post_url,links_json,media_json,raw_json,metadata_json FROM posts WHERE platform=? AND post_id=?',(platform,post_id)).fetchone()
    if not row:return ''
    post=dict(zip(('text','created_at','post_url','links','media','raw','metadata'),row))
    for key in ('links','media','raw','metadata'):post[key]=json.loads(post[key])
    post['platform']=platform;post['post_id']=post_id
    if review:
        from .embed_review import attach,fingerprint as review_fingerprint
        attach(conn,[post])
        return review_fingerprint(post)
    return fingerprint(post)


def _enqueue(conn,config,event,platform,post_id,subject):
    version=_post_version(conn,platform,post_id) if event!='reauth' else ''
    now=time.time()
    # Let ingestion, duplicate detection and asynchronous moderation contribute.
    multiple=sum(config[e] for e in EVENTS if e!='reauth')>1
    for address in config['recipients']:
        row=None
        if event!='reauth':
            row=conn.execute("SELECT id,state,event,events_json FROM notification_outbox WHERE platform=? AND post_id=? AND lower(recipient)=lower(?) AND post_version=? AND event!='reauth' AND state IN ('pending','sent') ORDER BY id DESC LIMIT 1",(platform,post_id,address,version)).fetchone()
        if row:
            key,state,previous,encoded=row
            if state=='sent':continue
            events=json.loads(encoded) or {previous:post_id}
            events[event]=subject
            conn.execute('UPDATE notification_outbox SET events_json=? WHERE id=?',(json.dumps(events),key))
        else:
            conn.execute('INSERT INTO notification_outbox(platform,post_id,recipient,event,events_json,post_version,queued_at,ready_at) VALUES (?,?,?,?,?,?,?,?)',(platform,post_id,address,event,json.dumps({event:subject}),version,now,now+60 if multiple and event!='reauth' else 0))


def settings(conn):
    initialize(conn)
    row = conn.execute('SELECT enabled,channel,recipient FROM notification_settings WHERE id=1').fetchone()
    result=dict(zip(('enabled','channel','recipient'), row or (0,'email','')))
    result['recipients']=parse_recipients(result['recipient'])
    prefs=dict(conn.execute('SELECT event,enabled FROM notification_preferences'))
    result.update({event:bool(prefs.get(event,event=='new_post')) for event in EVENTS})
    return result


def valid_email(value):
    return len(value) <= 254 and bool(re.fullmatch(r'[^\s@<>;,]+@[^\s@<>;,]+\.[^\s@<>;,]+', value))


def parse_recipients(value):
    addresses=[]
    for address in re.split(r'[,;\n]+',value.strip()):
        address=address.strip()
        if not address:continue
        if not valid_email(address):raise ValueError('Enter valid email addresses, one per line')
        if address.lower() not in {a.lower() for a in addresses}:addresses.append(address)
    if len(addresses)>20:raise ValueError('Use at most 20 notification recipients')
    return addresses


def save_settings(conn, enabled, channel, recipient, events=None):
    """FR-8: settings are separate from SMTP secrets; SMS explicitly deferred."""
    addresses=parse_recipients(recipient)
    recipient='\n'.join(addresses)
    if channel != 'email':
        raise ValueError('SMS is not available yet; choose Email')
    if enabled and not addresses:
        raise ValueError('Add at least one notification email address')
    with conn:
        initialize(conn)
        conn.execute('INSERT OR REPLACE INTO notification_settings VALUES (1,?,?,?)', (int(enabled),channel,recipient))
        if events is not None:
            conn.executemany('INSERT OR REPLACE INTO notification_preferences VALUES (?,?)',[(event,int(bool(events.get(event)))) for event in EVENTS])


def queue_candidates(conn, results):
    """FR-8: once per source identity, in the same transaction as candidate state.

    Existing candidates are never retroactively notified. Disabled notifications
    consume the event, so enabling later only applies to future new candidates.
    """
    config = settings(conn)
    # First upgrade seeds existing candidates before relevance overwrites them.
    conn.execute("INSERT OR IGNORE INTO notification_seen SELECT platform,post_id FROM relevance WHERE status='candidate'")
    for platform, post_id, status in results:
        if status != 'candidate':
            continue
        fresh = conn.execute('INSERT OR IGNORE INTO notification_seen VALUES (?,?)', (platform,post_id)).rowcount
        if fresh and config['enabled'] and config['new_post']:
            _enqueue(conn,config,'new_post',platform,post_id,post_id)


def queue_event(conn,event,subject,version='',platform='system',post_id=None):
    if event not in EVENTS or event=='new_post':raise ValueError('Unknown notification event')
    config=settings(conn)
    fresh=conn.execute('INSERT OR IGNORE INTO notification_events_seen VALUES (?,?,?)',(event,subject,str(version))).rowcount
    if fresh and config['enabled'] and config[event]:
        if event=='duplicates':
            from .editorial import table_exists
            if not table_exists(conn,'duplicate_candidates'):return
            for member_platform,member_id in conn.execute('SELECT platform,post_id FROM duplicate_candidates WHERE group_id=?',(post_id or subject,)).fetchall():
                _enqueue(conn,config,event,member_platform,member_id,post_id or subject)
        else:_enqueue(conn,config,event,platform,post_id or subject,post_id or subject)


def queue_ai_review(conn,post,model,policy):
    import hashlib
    from .web_editorial import fingerprint
    version=hashlib.sha256((fingerprint(post)+model+policy).encode()).hexdigest()
    queue_event(conn,'ai_review',post['platform']+':'+post['post_id'],version,post['platform'],post['post_id'])


def smtp_ready():
    return bool(os.environ.get('ASAP_SMTP_HOST') and os.environ.get('ASAP_SMTP_FROM'))


def send_email(recipient, platform, post_id, event="new_post", *, details=None):
    """Credentials from environment only. TLS is mandatory for remote SMTP."""
    host = os.environ['ASAP_SMTP_HOST']
    mode = os.environ.get('ASAP_SMTP_SECURITY','starttls')
    if mode not in ('starttls','ssl'):
        raise ValueError('SMTP security must be starttls or ssl')
    port = int(os.environ.get('ASAP_SMTP_PORT','465' if mode=='ssl' else '587'))
    from .notification_mail import message as build_message
    message=build_message(recipient,platform,post_id,event,details)
    cls = smtplib.SMTP_SSL if mode=='ssl' else smtplib.SMTP
    kwargs = dict(timeout=15)
    if mode=='ssl': kwargs['context']=ssl.create_default_context()
    with cls(host,port,**kwargs) as client:
        if mode=='starttls': client.starttls(context=ssl.create_default_context())
        username = os.environ.get('ASAP_SMTP_USERNAME')
        if username: client.login(username,os.environ.get('ASAP_SMTP_PASSWORD',''))
        client.send_message(message)


def deliver_pending(conn, sender=None, now=None):
    """FR-8: single worker; persistent retry. SMTP delivery is at-least-once.

    A crash after SMTP acceptance but before the sent marker may repeat an email.
    No delivery error changes ingestion, approvals, or publication eligibility.
    """
    now = time.time() if now is None else now
    config = settings(conn)
    conn.commit()
    if not config['enabled'] or (sender is None and not smtp_ready()): return 0
    custom_sender=sender
    sender = sender or send_email
    rows = conn.execute("SELECT id,platform,post_id,recipient,attempts,event,events_json,post_version,queued_at,ready_at FROM notification_outbox WHERE state='pending' AND next_attempt<=? ORDER BY CASE event WHEN 'ai_review' THEN 0 WHEN 'reauth' THEN 1 WHEN 'duplicates' THEN 2 ELSE 3 END,id LIMIT 10", (now,)).fetchall()
    sent = 0
    for key,platform,post_id,recipient,attempts,event,encoded,version,queued_at,ready_at in rows:
        if now<ready_at:continue
        events={e:subject for e,subject in (json.loads(encoded) or {event:post_id}).items() if config.get(e,False)}
        if events and event!='reauth' and version and now-queued_at<600 and any(config[e] for e in ('ai_review','ai_published','ai_rejected')):
            from .editorial import table_exists
            automatic=table_exists(conn,'ai_queue_preferences') and conn.execute('SELECT enabled FROM ai_queue_preferences WHERE id=1').fetchone()
            if automatic and automatic[0]:
                result=conn.execute("SELECT status FROM ai_suggestions WHERE platform=? AND post_id=? AND fingerprint=? ORDER BY id DESC LIMIT 1",(platform,post_id,_post_version(conn,platform,post_id,review=True))).fetchone() if table_exists(conn,'ai_suggestions') else None
                if not result or result[0]=='running':continue
        event=next((e for e in ('ai_review','ai_published','ai_rejected','duplicates','new_post','reauth') if e in events),event)
        if not events or recipient.lower() not in {a.lower() for a in config['recipients']}:
            with conn:conn.execute("UPDATE notification_outbox SET state='cancelled' WHERE id=?",(key,))
            continue
        try:
            if custom_sender is None:
                from .notification_mail import context
                contexts={e:context(conn,e,platform,subject) for e,subject in events.items()}
                details=dict(contexts[event])
                details['resolved']=all(item.get('resolved') for item in contexts.values())
                if len(events)>1:
                    details['events']=list(events)
                    # Keep the individual post visible even for a duplicate group.
                    post_context=context(conn,'new_post',platform,post_id)
                    for field in ('platform','name','excerpt','original','focus_platform','focus_post'):
                        if post_context.get(field):details[field]=post_context[field]
                if details.get('resolved'):
                    with conn:conn.execute("UPDATE notification_outbox SET state='cancelled' WHERE id=?",(key,))
                    continue
                sender(recipient,platform,post_id,event=event,details=details)
            elif len(events)>1:sender(recipient,platform,post_id,event=event,details={'events':list(events)})
            elif event=='new_post':sender(recipient,platform,post_id)
            else:sender(recipient,platform,post_id,event=event)
        except Exception as error:
            with conn:
                conn.execute('UPDATE notification_outbox SET attempts=attempts+1,next_attempt=?,error_type=? WHERE id=?', (now+min(3600,60*2**min(attempts,6)),type(error).__name__,key))
        else:
            with conn:
                conn.execute("UPDATE notification_outbox SET state='sent',attempts=attempts+1,error_type=NULL,sent_at=? WHERE id=?", (now,key))
            sent += 1
    return sent


def summary(conn):
    initialize(conn)
    pending = conn.execute("SELECT count(*) FROM notification_outbox WHERE state='pending'").fetchone()[0]
    sent = conn.execute("SELECT count(*) FROM notification_outbox WHERE state='sent'").fetchone()[0]
    error = conn.execute("SELECT error_type FROM notification_outbox WHERE state='pending' AND error_type IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return dict(pending=pending,sent=sent,error=error[0] if error else '')
