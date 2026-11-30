"""FR-1/FR-7: app-owned polling and live operations control; independent code."""
import json
import queue
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from run_polling import load_sources
from .polling import poll_due, PollingSource
from .store_poc import ROOT
from .source_config import identity
from .source_auth import authentication


class AppRuntime:
    def __init__(self, db, config_path=None, loader=load_sources):
        self.db=Path(db)
        self.config_path=Path(config_path or self.db.parent/'polling.local.json')
        self.loader=loader
        self.stop_event=threading.Event()
        self.wake=threading.Event()
        self.commands=queue.Queue()
        self.lock=threading.RLock()
        self.poll_lock=threading.RLock()
        self.thread=None
        self.error=None
        self.active=None
        self.auto_reviewer=None
        self.previous={}
        self.pending=set()
        if not self.config_path.exists():
            config=json.loads((ROOT/'config'/'polling.example.json').read_text())
            for item in config['sources']:
                if item['platform']!='linkedin':item['interval_seconds']=1800
            self.save_config(config,validate=False)
        with closing(sqlite3.connect(self.db)) as conn:
            poll_due(conn,[],time.time())

    def read_config(self):
        with self.lock:return json.loads(self.config_path.read_text(encoding='utf-8-sig'))

    def save_config(self, config, validate=True):
        # Server-written fixed path, no secret contents accepted from browser.
        with self.lock:
            self.config_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.config_path.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(config,indent=2),encoding='utf-8')
            try:
                if validate:self.loader(tmp)
                tmp.replace(self.config_path)
            finally:
                tmp.unlink(missing_ok=True)
        self.wake.set()

    def remove_source(self,key):
        from .source_config import find_source
        from .source_connections import remember
        # Finish an active fetch before acknowledging removal; queued fetches
        # for a removed key will be discarded by the worker.
        with self.poll_lock, self.lock:
            config=self.read_config();source=find_source(config,key)
            if source is None:raise ValueError('Source not found')
            remember(source,self.config_path.parent)
            config['sources'].remove(source)
            self.save_config(config)
            self.pending.discard(key)
            # A re-added source starts with empty result counters. Keep stored
            # posts, decisions, checkpoints and provider cooldown/error evidence.
            with closing(sqlite3.connect(self.db,timeout=15)) as conn:
                conn.execute('UPDATE source_poll_state SET fetched_count=0,new_count=0,updated_count=0,unavailable_count=0,unchecked_count=0 WHERE source_key=?',(key,));conn.commit()

    def sources(self):
        with self.lock:return self.loader(self.config_path)

    def start(self):
        if self.thread and self.thread.is_alive():return
        self.stop_event.clear()
        self.thread=threading.Thread(target=self._loop,name='asap-polling',daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set();self.wake.set()
        if self.thread:self.thread.join(timeout=35)

    @property
    def running(self):return bool(self.thread and self.thread.is_alive())

    def resolve(self, key):
        sources=self.sources()
        exact=next((s for s in sources if s.provider.key==key),None)
        if exact:return exact
        matches=[s for s in sources if s.provider.platform==key]
        if len(matches)==1:return matches[0]
        raise ValueError('Select a specific configured source/account')

    def request_fetch(self, key):
        source=self.resolve(key);key=source.provider.key
        with self.lock:
            if key in self.pending or self.active==key:return False
            self.pending.add(key)
        self.commands.put(key);self.wake.set();return True

    def fetch_now(self, key):
        with self.poll_lock:
            source=self.resolve(key)
            source=PollingSource(source.provider,source.interval_seconds or 1800,True)
            self.active=source.provider.key
            try:
                with closing(sqlite3.connect(self.db,timeout=15)) as conn:
                    return poll_due(conn,[source],time.time(),force=True)[0]
            finally:self.active=None

    def tick(self, now=None):
        now=time.time() if now is None else now
        with self.poll_lock:
            sources=self.sources()
            with closing(sqlite3.connect(self.db,timeout=15)) as conn:
                for source in sources:
                    key=source.provider.key; current=(source.enabled,source.interval_seconds)
                    old=self.previous.get(key)
                    if old and old!=current and source.enabled:
                        row=conn.execute('SELECT last_attempt_at,next_poll_at,error_code FROM source_poll_state WHERE source_key=?',(key,)).fetchone()
                        due=0 if not old[0] else (row[0]+source.interval_seconds if row and row[0] is not None else 0)
                        if row and row[2]==429:due=max(due,row[1])
                        with conn:conn.execute('UPDATE source_poll_state SET next_poll_at=? WHERE source_key=?',(due,key))
                    self.previous[key]=current
                if len({source.provider.key for source in sources})!=len(sources):raise ValueError('Duplicate configured source')
                from .notifications import queue_event
                for configured in self.read_config()['sources']:
                    signal=conn.execute('SELECT error_code,error_type,last_attempt_at FROM source_poll_state WHERE source_key=?',(identity(configured),)).fetchone()
                    evidence=dict(configured,**dict(zip(('error_code','error_type','last_attempt_at'),signal or (None,None,None))))
                    if configured.get('connection_id') and authentication(evidence,self.config_path.parent,now)=='Reconnect required':
                        with conn:queue_event(conn,'reauth',identity(configured),configured['connection_id'],configured['platform'],identity(configured))
                outcomes=[]
                for source in sources:
                    self.active=source.provider.key if source.enabled else None
                    try:outcomes.extend(poll_due(conn,[source],now))
                    finally:self.active=None
            from .embed_review import prepare
            from .web_editorial import items
            with closing(sqlite3.connect(self.db,timeout=15)) as conn:
                saved=items(conn) if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='editorial_decisions'").fetchone() else []
            prepare(self.db,[p for p in saved if p['metadata'].get('is_repost') and p['metadata'].get('original_resolution')!='available' and p['editorial_status']!='rejected' and not p.get('source_unavailable')],presentation=True,limit=4)
            if self.auto_reviewer:self.auto_reviewer.tick(self.db)
            self.error=None
            return outcomes

    def snapshot(self):
        # Config lock is held only for reading, not waiting for network fetch.
        config=self.read_config()
        with closing(sqlite3.connect(self.db,timeout=15)) as conn:
            cursor=conn.execute('SELECT * FROM source_poll_state')
            columns=[d[0] for d in cursor.description]
            states={row[0]:dict(zip(columns,row)) for row in cursor}
        from .source_profile import initialize as init_profiles
        with closing(sqlite3.connect(self.db,timeout=15)) as conn:
            init_profiles(conn)
            profiles={(a,b):name for a,b,name in conn.execute('SELECT platform,account_id,name FROM source_profiles')}
            from .source_sync import initialize as init_checks
            init_checks(conn)
            counts={}
            for source in config['sources']:
                platform=source['platform'];account=source.get('account','');key=platform+':'+account
                counts[key]=conn.execute("""SELECT COUNT(*) FROM posts p WHERE p.platform=? AND
                    (p.account_id=? OR p.account_id=? OR EXISTS
                     (SELECT 1 FROM source_post_checks c WHERE c.source_key=? AND c.platform=p.platform AND c.post_id=p.post_id))""",
                    (platform,account,source.get('authorized_account') or account,key)).fetchone()[0]

        rows=[]
        for source in config['sources']:
            platform=source['platform'];key=platform+':'+source.get('account','')
            row=dict(source);row.update(states.get(key,{}));row['stored_count']=counts.get(key,0)
            row['label']=profiles.get((platform,source.get('authorized_account') or source.get('account'))) or profiles.get((platform,source.get('account'))) or row.get('label')
            row['authentication']=authentication(row,self.config_path.parent)
            if row['authentication']=='Authenticated' and platform in ('x','linkedin') and (row.get('error_type')=='ReconnectRequired' or row.get('error_code')==401):
                # A newer successful authorization supersedes this old fetch error.
                row.update(error_type=None,error_code=None)
            row['status']=('Reconnect required' if row['authentication']=='Reconnect required' else 'Not connected' if platform=='linkedin' and not source.get('connection_id') else 'Reconnect LinkedIn' if platform=='linkedin' and (row.get('error_code')==401 or row.get('error_type')=='ReconnectRequired') else 'Fetching' if self.active==key
                else 'Queued' if key in self.pending else 'Error' if row.get('error_type')
                else 'Disabled' if not source.get('enabled') else 'Healthy' if row.get('last_success_at') is not None else 'Waiting')
            rows.append(row)
        return rows

    def _loop(self):
        while not self.stop_event.is_set():
            try:
                while not self.commands.empty():
                    platform=self.commands.get_nowait()
                    try:
                        if any(s.provider.key==platform for s in self.sources()):self.fetch_now(platform)
                    finally:
                        with self.lock:self.pending.discard(platform)
                if not self.stop_event.is_set():
                    self.tick()
                    # FR-8: mail failures retry independently of provider ingestion.
                    from .notifications import deliver_pending
                    with closing(sqlite3.connect(self.db,timeout=15)) as conn:
                        deliver_pending(conn)
            except Exception as error:self.error=type(error).__name__
            self.wake.wait(0.5);self.wake.clear()
