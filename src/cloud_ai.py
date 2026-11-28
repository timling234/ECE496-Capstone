"""Workspace-scoped OpenAI-compatible API connections; no automatic probes/retries."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
from urllib.parse import urlparse
from cryptography.fernet import Fernet
import requests
from .review_ai import LocalModel


def initialize(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS ai_connection (id INTEGER PRIMARY KEY CHECK(id=1), provider TEXT NOT NULL DEFAULT 'local', base_url TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', secret TEXT NOT NULL DEFAULT '')")


def config(conn):
    initialize(conn)
    row=conn.execute('SELECT provider,base_url,model,secret FROM ai_connection WHERE id=1').fetchone() or ('local','','','')
    from .ai_credentials import saved
    return dict(provider=row[0],base_url=row[1],cloud_model=row[2],key_configured=bool(row[3]),keys=saved(conn,row),revision=hashlib.sha256('|'.join(row).encode()).hexdigest())


def cipher(conn):
    db=conn.execute('PRAGMA database_list').fetchone()[2]
    if not db:raise ValueError('API credentials require persistent workspace storage')
    path=Path(db).parent/'.ai-secret.key'
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:pass
    else:
        with os.fdopen(fd,'wb') as stream:stream.write(Fernet.generate_key())
    return Fernet(path.read_bytes())


def validate_url(url,resolve=False):
    p=urlparse(url)
    if (p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment or p.port not in (None,443) or len(url)>500):
        raise ValueError('Use a public HTTPS API base URL, for example https://api.example.com/v1')
    if p.hostname.lower()=='localhost' or p.hostname.lower().endswith(('.local','.internal','.localhost')):
        raise ValueError('Cloud API must use a public host; use Local for Server models')
    try:addresses=[ipaddress.ip_address(p.hostname)]
    except ValueError:
        addresses=[ipaddress.ip_address(r[4][0]) for r in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)] if resolve else []
    if any(not address.is_global for address in addresses):raise ValueError('Cloud API must use a public address')
    return url.rstrip('/')


def save(conn,values):
    old=config(conn);provider=values.get('provider','local')
    if provider not in ('local','cloud'):raise ValueError('Choose Local or Cloud API')
    url=values.get('base_url','').strip().rstrip('/');model=values.get('cloud_model','').strip()
    key=values.get('api_key','').strip()
    if len(key)>4096 or any(c in key for c in '\r\n'):raise ValueError('Invalid API key')
    stored=conn.execute('SELECT secret FROM ai_connection WHERE id=1').fetchone()
    secret=stored[0] if stored else ''
    # Never silently forward an existing key to a newly entered endpoint.
    if url!=old['base_url'] and not key:secret=''
    if key:secret=cipher(conn).encrypt(key.encode()).decode()
    if values.get('clear_api_key')=='on':secret=''
    if provider=='cloud':
        validate_url(url)
        if not model or len(model)>150 or not secret:raise ValueError('Cloud API requires a base URL, model name and API key')
    with conn:conn.execute('INSERT OR REPLACE INTO ai_connection VALUES (1,?,?,?,?)',(provider,url,model,secret))


class PinnedTLSAdapter(requests.adapters.HTTPAdapter):
    def __init__(self,hostname):
        self.hostname=hostname
        super().__init__(max_retries=0)

    def init_poolmanager(self,*args,**kwargs):
        kwargs.update(assert_hostname=self.hostname,server_hostname=self.hostname)
        return super().init_poolmanager(*args,**kwargs)


def pinned_endpoint(url):
    # Resolve once and connect to that validated address, preserving TLS identity.
    # This also prevents a user-supplied DNS name rebinding to a Server-only service.
    validate_url(url)
    p=urlparse(url)
    addresses=[ipaddress.ip_address(r[4][0]) for r in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)]
    if not addresses or any(not a.is_global for a in addresses):raise ValueError('Cloud API must use a public address')
    address=str(addresses[0]);authority='['+address+']' if ':' in address else address
    return 'https://'+authority+p.path.rstrip('/')+'/chat/completions',p.hostname


def api_headers(host,key):
    headers={'Authorization':'Bearer '+key,'Host':host}
    if host=='api.anthropic.com':headers['anthropic-version']='2026-10-21'
    return headers


class CloudModel(LocalModel):
    def __init__(self,url,model,key,policy):
        self.url=url;self.request_model=model;self.policy=policy;self.key=key;self.ready=bool(url and model and key)
        self.model=model+' [cloud:'+hashlib.sha256(url.encode()).hexdigest()[:8]+']'
        self.last_usage={}

    def generate(self,system,content,schema,tokens=400):
        endpoint,hostname=pinned_endpoint(self.url)
        payload=dict(model=self.request_model,stream=False,temperature=0,max_tokens=tokens,messages=[{'role':'system','content':system+' Return JSON matching this schema: '+json.dumps(schema)},{'role':'user','content':content}])
        anthropic=hostname=='api.anthropic.com'
        if anthropic:
            endpoint=endpoint.removesuffix('/chat/completions')+'/messages'
            payload=dict(model=self.request_model,stream=False,max_tokens=tokens,
                         system=payload['messages'][0]['content'],messages=payload['messages'][1:])
        self.last_usage={}
        with requests.Session() as session:
            session.trust_env=False
            session.mount('https://',PinnedTLSAdapter(hostname))
            with session.post(endpoint,json=payload,headers=api_headers(hostname,self.key),timeout=(5,120),allow_redirects=False,stream=True) as response:
                if response.status_code!=200:raise ValueError('Cloud AI request failed (HTTP '+str(response.status_code)+'). Check credentials, model and quota; no retry was made.')
                raw=bytearray()
                for chunk in response.iter_content(4096):
                    raw.extend(chunk)
                    if len(raw)>131072:raise ValueError('Cloud AI response too large')
        data=json.loads(raw)
        if anthropic:
            blocks=data.get('content',[])
            if data.get('stop_reason')!='end_turn' or not blocks or any(b.get('type')!='text' for b in blocks):raise ValueError('Cloud AI response incomplete')
            usage=data.get('usage',{})
            self.last_usage={target:usage[source] for source,target in [('input_tokens','prompt_tokens'),('output_tokens','completion_tokens')] if isinstance(usage.get(source),int)}
            if len(self.last_usage)==2:self.last_usage['total_tokens']=sum(self.last_usage.values())
            value=''.join(b['text'] for b in blocks).strip()
        else:
            choice=data['choices'][0]
            if choice.get('finish_reason') not in ('stop',None) or choice['message'].get('tool_calls'):raise ValueError('Cloud AI response incomplete')
            self.last_usage={k:v for k,v in data.get('usage',{}).items() if k in ('prompt_tokens','completion_tokens','total_tokens') and isinstance(v,int)}
            value=choice['message']['content'].strip()
        if value.startswith('```'):value=value.split('\n',1)[1].rsplit('```',1)[0].strip()
        return json.loads(value)


def make_model(conn,local,cfg):
    connection=config(conn)
    if connection['provider']=='cloud':
        row=conn.execute('SELECT secret FROM ai_connection WHERE id=1').fetchone()
        key=cipher(conn).decrypt(row[0].encode()).decode() if row and row[0] else ''
        return CloudModel(connection['base_url'],connection['cloud_model'],key,cfg['policy'])
    return LocalModel(local.url,cfg.get('local_model',cfg['model']),policy=cfg['policy'])
