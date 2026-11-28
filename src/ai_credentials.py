"""Explicit API-key registration and cached model discovery. Never expose secrets."""
import json
import time
import uuid
from urllib.parse import urlparse
import requests
from . import cloud_ai

PROVIDERS={
    'openai':('OpenAI','https://api.openai.com/v1'),
    'openrouter':('OpenRouter','https://openrouter.ai/api/v1'),
    'deepseek':('DeepSeek','https://api.deepseek.com'),
    'gemini':('Google Gemini','https://generativelanguage.googleapis.com/v1beta/openai'),
    'anthropic':('Anthropic Claude','https://api.anthropic.com/v1'),
    'groq':('Groq','https://api.groq.com/openai/v1'),
    'mistral':('Mistral AI','https://api.mistral.ai/v1'),
    'xai':('xAI Grok','https://api.x.ai/v1'),
    'together':('Together AI','https://api.together.ai/v1'),
    'custom':('Other OpenAI-compatible API',''),
}


def initialize(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS ai_credentials (id TEXT PRIMARY KEY,platform TEXT NOT NULL,base_url TEXT NOT NULL,secret TEXT NOT NULL,models TEXT NOT NULL,verified_at REAL NOT NULL)')


def platform_for(url):
    return next((name for name,(_,base) in PROVIDERS.items() if base and urlparse(base).hostname==urlparse(url).hostname),'custom')


def saved(conn,active):
    initialize(conn)
    # Preserve pre-existing connections without making an unsolicited API request.
    secret=active[3]
    if secret and not conn.execute('SELECT 1 FROM ai_credentials WHERE base_url=? AND secret=?',(active[1],secret)).fetchone():
        conn.execute('INSERT INTO ai_credentials VALUES(?,?,?,?,?,0)',(uuid.uuid4().hex,platform_for(active[1]),active[1],secret,json.dumps([active[2]] if active[2] else [])))
    result=[]
    for identity,platform,url,token,models,verified in conn.execute('SELECT * FROM ai_credentials ORDER BY verified_at DESC,id'):
        result.append(dict(id=identity,platform=platform,label=PROVIDERS.get(platform,PROVIDERS['custom'])[0],base_url=url,models=json.loads(models),verified=bool(verified),active=bool(secret and token==secret and url==active[1])))
    return result


def get_json(base,path,key):
    # Reuse the review client's DNS pinning and redirect restrictions.
    try:
        endpoint,host=cloud_ai.pinned_endpoint(base)
        endpoint=endpoint.removesuffix('/chat/completions')+path
        with requests.Session() as session:
            session.trust_env=False
            session.mount('https://',cloud_ai.PinnedTLSAdapter(host))
            with session.get(endpoint,headers=cloud_ai.api_headers(host,key),timeout=(4,7),allow_redirects=False,stream=True) as response:
                if response.status_code!=200:
                    raise ValueError('API verification failed (HTTP '+str(response.status_code)+'). Check the platform and key. Nothing was added; no retry was made.')
                raw=bytearray()
                for chunk in response.iter_content(8192):
                    raw.extend(chunk)
                    if len(raw)>2097152:raise ValueError('Provider model list is too large. Nothing was added.')
        data=json.loads(raw)
        if not isinstance(data,dict):raise ValueError('Provider returned an invalid response. Nothing was added.')
        return data
    except (requests.RequestException,OSError,UnicodeError,json.JSONDecodeError):
        raise ValueError('Could not verify this API connection. Nothing was added; check the platform and key before trying again.') from None


def add(conn,values):
    platform=values.get('platform','')
    if platform not in PROVIDERS:raise ValueError('Choose an API platform')
    url=PROVIDERS[platform][1] or values.get('base_url','').strip().rstrip('/')
    cloud_ai.validate_url(url)
    key=values.get('api_key','').strip()
    if not key or len(key)>4096 or any(c.isspace() for c in key):raise ValueError('Enter a valid API key')
    initialize(conn)
    if conn.execute('SELECT COUNT(*) FROM ai_credentials').fetchone()[0]>=10:raise ValueError('Remove an unused API key before adding another')
    # OpenRouter's public model catalog alone does not authenticate the key.
    if urlparse(url).hostname=='openrouter.ai':
        info=get_json(url,'/key',key)
        if not isinstance(info.get('data'),dict):raise ValueError('API key could not be verified. Nothing was added.')
    data=get_json(url,'/models',key)
    rows=data.get('data')
    if not isinstance(rows,list):raise ValueError('This API does not provide a compatible model list. Nothing was added.')
    models=sorted({row['id'] for row in rows if isinstance(row,dict) and isinstance(row.get('id'),str) and 0<len(row['id'])<=150})
    if not models or len(models)>5000:raise ValueError('No usable models returned. Nothing was added.')
    # Validation precedes encryption/persistence; errors never echo provider payloads.
    secret=cloud_ai.cipher(conn).encrypt(key.encode()).decode()
    with conn:
        conn.execute('INSERT INTO ai_credentials VALUES(?,?,?,?,?,?)',(uuid.uuid4().hex,platform,url,secret,json.dumps(models),time.time()))
    return PROVIDERS[platform][0],len(models)


def selection(conn,value):
    initialize(conn)
    try:_,identity,model=value.split(':',2)
    except ValueError:raise ValueError('Choose an available model') from None
    row=conn.execute('SELECT base_url,secret,models FROM ai_credentials WHERE id=?',(identity,)).fetchone()
    if not row or model not in json.loads(row[2]):raise ValueError('Choose a model from an added API key')
    return row[0],model,row[1]


def activate(conn,value):
    if value.startswith('cloud:'):
        url,model,secret=selection(conn,value)
        conn.execute("INSERT OR REPLACE INTO ai_connection VALUES(1,'cloud',?,?,?)",(url,model,secret))
    else:conn.execute("UPDATE ai_connection SET provider='local' WHERE id=1")


def remove(conn,identity):
    initialize(conn)
    row=conn.execute('SELECT base_url,secret FROM ai_credentials WHERE id=?',(identity,)).fetchone()
    if not row:raise ValueError('API key not found')
    with conn:
        conn.execute("UPDATE ai_connection SET provider='local',base_url='',model='',secret='' WHERE base_url=? AND secret=?",row)
        conn.execute('DELETE FROM ai_credentials WHERE id=?',(identity,))
