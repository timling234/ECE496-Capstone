"""Flask portal and authenticated workspace dispatch over the existing editorial core.

The adapter retains the proven editorial handlers without an internal HTTP proxy.
Every request receives its own handler and server-selected workspace dependencies.
"""
from contextlib import closing
import html
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlencode
from flask import Flask, Response, abort, g, redirect, request
from werkzeug.middleware.proxy_fix import ProxyFix
from .accounts import Accounts
from .dev_tools import DevTools
from .google_login import GoogleLogin
from .linkedin import Credentials, OAuth
from .web_app import make_handler, page, esc
from .workspaces import Workspace, Workspaces
from .portal_ui import auth_page, home_page
from .social_oauth import SocialOAuth
from .ai_automation import AutomationReviewer,initialize as initialize_ai
from .ai_settings import ModelManager,CATALOG,save as save_ai_settings

COOKIE = 'asap_portal'


def create_app(db, password, runtime=None, *, start_workers=False, google=None, secure=None, trust_proxy=False):
    db = Path(db)
    app = Flask(__name__, static_folder=str(Path(__file__).parent/'static'), static_url_path='/assets')
    app.config.update(MAX_CONTENT_LENGTH=16384)
    if trust_proxy:
        # Only enable behind exactly one trusted reverse proxy (Caddy).
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    secure = os.environ.get('ASAP_COOKIE_SECURE') == '1' if secure is None else secure
    accounts = Accounts(db.parent / 'accounts.sqlite3')
    google = google or GoogleLogin()
    default = Workspace(db, runtime, OAuth(Credentials(db.parent / 'linkedin_credentials')))
    workspaces = Workspaces(db.parent / 'workspaces', accounts, default, start_workers)
    handler_class = make_handler(db, password, port=5000, runtime=runtime, linkedin_oauth=default.oauth)
    social = SocialOAuth()
    connection_jobs = {}
    connection_lock = threading.RLock()
    reviewer = AutomationReviewer()
    models = ModelManager(reviewer.model)
    legacy_sessions = {}
    cache_lock = threading.RLock()
    app.extensions.update(accounts=accounts, workspaces=workspaces, google=google, social=social,reviewer=reviewer,models=models)
    if start_workers:
        workspaces.restore()

    for workspace in [default]+[workspaces.get(uid) for uid in accounts.ids()]:
        from .ai_evaluation import initialize as init_evaluation
        with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
            init_evaluation(conn)
            conn.execute("UPDATE ai_evaluations SET status='error' WHERE status='running'");conn.commit()
        reviewer.recover(workspace.db)
        models.recover(workspace.db)
    workspaces.auto_reviewer=reviewer
    for workspace in [default]+list(workspaces.active.values()):
        if workspace.runtime:workspace.runtime.auto_reviewer=reviewer

    def document(title, body, status=200):
        nav = '<nav><a href="/">ASAP</a>'
        nav += '<a href="/app">My workspace</a><a href="/account">Account</a>' if g.get('user') else '<a href="/signin">Sign in</a><a href="/register">Create account</a>'
        nav += '</nav>'
        return Response(page(title, nav + body), status=status, content_type='text/html; charset=utf-8')

    def set_cookie(response, token, authenticated=False):
        response.set_cookie(COOKIE, token, max_age=28800 if authenticated else 600,
                            secure=secure, httponly=True, samesite='Lax', path='/')
        return response

    def anonymous():
        if not g.session:
            token = accounts.new_session()
            g.token, g.session = token, accounts.session(token)
            g.new_cookie = token
        return g.session

    def csrf_field():
        return '<input type="hidden" name="csrf" value="' + esc(anonymous()['csrf']) + '">'

    def check_csrf():
        if not g.session or not secrets.compare_digest(request.form.get('csrf', ''), g.session['csrf']):
            abort(403)

    def throttle(action, maximum=8, period=60):
        if not accounts.limit(action + ':' + (request.remote_addr or ''), maximum, period):
            abort(429)

    def signed_in(user):
        token = accounts.new_session(user['id'], g.token)
        workspaces.get(user['id'])
        response = set_cookie(redirect('/admin', 303), token, True)
        # A workspace sign-in cannot inherit a previous shared-admin login.
        response.delete_cookie('asap_session_5000', path='/')
        return response

    @app.before_request
    def context():
        # Cache before any CSRF/form parsing so the legacy adapter sees the same bytes.
        g.request_body = request.get_data(cache=True) if request.method == 'POST' else b''
        g.token = request.cookies.get(COOKIE, '')
        g.session = accounts.session(g.token)
        g.user = accounts.user(g.session['user_id']) if g.session and g.session['user_id'] else None
        g.new_cookie = None

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'public, max-age=86400' if request.endpoint=='static' else 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers.setdefault('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; img-src https: http:; form-action 'self' https://www.linkedin.com https://x.com https://bsky.social; base-uri 'none'; frame-src 'self' https://www.linkedin.com; script-src 'self'; connect-src 'self'")
        if not request.path.endswith('/feed'):
            response.headers['X-Frame-Options'] = 'SAMEORIGIN' if request.path.endswith('/embed-demo') or request.path=='/demo-feed' else 'DENY'
        if secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        if g.get('new_cookie'):
            set_cookie(response, g.new_cookie)
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    @app.errorhandler(429)
    def unavailable(error):
        return document('Request unavailable', '<p>Refresh the page and try again. If requests are limited, wait a minute.</p>', error.code)

    def account_gateway(register=False, error=''):
        session=anonymous()
        return Response(auth_page(register=register,google_ready=google.ready,
                                  csrf=session['csrf'],error=error,
                                  email=request.form.get('email','') if request.method=='POST' else ''),
                        content_type='text/html; charset=utf-8')

    @app.get('/')
    def home():
        if g.user:
            return redirect('/admin',303)
        return Response(home_page(),content_type='text/html; charset=utf-8')

    @app.route('/register', methods=['GET', 'POST'])
    @app.route('/signin', methods=['GET', 'POST'])
    def sign_in():
        register = request.path == '/register'
        if g.user:
            return redirect('/admin', 303)
        error = ''
        if request.method == 'POST':
            check_csrf(); throttle('register' if register else 'signin', 5 if register else 8)
            email, password = request.form.get('email', ''), request.form.get('password', '')
            if len(password) > 256:
                abort(400)
            try:
                if register:
                    if password != request.form.get('confirm_password'):
                        raise ValueError('Passwords do not match.')
                    user = accounts.register(email, password)
                else:
                    user = accounts.authenticate(email, password)
                    if not user:
                        raise ValueError('Email or password is incorrect.')
                return signed_in(user)
            except ValueError as exc:
                error = str(exc)
        return account_gateway(register=register,error=error)

    @app.get('/app')
    def dashboard():
        if not g.user:
            return redirect('/signin', 303)
        return redirect('/admin',303)

    @app.get('/account')
    def account():
        if not g.user:
            return redirect('/signin', 303)
        body = '<section class="panel"><p>Email: ' + esc(g.user['email']) + '</p><p>Google: ' + ('Linked' if g.user['google_sub'] else 'Not linked') + '</p>'
        if google.ready and not g.user['google_sub']:
            body += '<form method="post" action="/auth/google/link">' + csrf_field() + '<button>Link Google with this email</button></form>'
        body += '<form method="post" action="/logout">' + csrf_field() + '<button>Sign out</button></form></section>'
        return document('Your account', body)

    @app.route('/auth/google', methods=['GET'])
    @app.post('/auth/google/link')
    def google_start():
        if not google.ready:
            return document('Google sign-in setup pending', '<p>Email and password sign-in is available. The administrator still needs to configure Google OAuth.</p>', 503)
        link_user = None
        if request.method == 'POST':
            if not g.user:
                abort(403)
            check_csrf(); link_user = g.user['id']
        throttle('google-start')
        anonymous()
        state, nonce, verifier = accounts.start_oauth(g.token, link_user)
        return redirect(google.authorize(state, nonce, verifier), 303)

    @app.get('/auth/google/callback')
    def google_callback():
        if not google.ready or not g.session:
            abort(400)
        try:
            if any(len(request.args.getlist(k)) != 1 for k in ('state', 'code')) or 'error' in request.args:
                raise ValueError('Google authorization was declined or invalid. Start again.')
            pending = accounts.consume_oauth(request.args['state'], g.token)
            if pending['link_user'] and (not g.user or g.user['id'] != pending['link_user']):
                raise ValueError('Sign in again before linking Google.')
            claims = google.exchange(request.args['code'], pending['verifier'], pending['nonce'])
            user = accounts.google_user(claims, pending['link_user'])
            return signed_in(user)
        except ValueError as exc:
            # Only our own validation messages are displayed; library exceptions may
            # contain tokens or provider payloads and must remain private.
            message = str(exc) if str(exc).startswith(('Google authorization', 'Google sign-in expired', 'Sign in ', 'Link the ', 'This Google ', 'Google must ', 'Registration capacity')) else 'Google sign-in could not be verified. Start again.'
            return document('Google sign-in unsuccessful', '<p>' + esc(message) + '</p><a href="/signin">Return to sign in</a>', 400)
        except Exception:
            return document('Google sign-in unsuccessful', '<p>Google could not complete sign-in. Start again from the sign-in page.</p>', 400)

    def portal_session():
        with cache_lock:
            # Keep LinkedIn transient Page selection tied to the exact login session.
            now = time.time()
            for key in list(legacy_sessions):
                if legacy_sessions[key]['expires'] <= now:
                    del legacy_sessions[key]
            session = legacy_sessions.setdefault(g.session['token_hash'], {})
            session.update(csrf=g.session['csrf'], expires=g.session['expires'], authenticated=True, user_id=g.user['id'])
            return session

    class Adapter(handler_class):
        def __init__(self, workspace):
            self.db, self.runtime, self.linkedin_oauth = workspace.db, workspace.runtime, workspace.oauth
            self.config_path = workspace.runtime.config_path if workspace.runtime else workspace.db.parent / 'polling.local.json'
            self.devtools = None
            if workspace.runtime and request.path in ('/admin','/dev-task'):
                with cache_lock:
                    if not hasattr(workspace,'devtools'):
                        workspace.devtools=DevTools(workspace.runtime,enabled=True)
                    self.devtools=workspace.devtools
            self.ai_config = reviewer.config(workspace.db)
            self.ai_ready = reviewer.model.ready or self.ai_config['connection']['provider']=='cloud'
            self.ai_panel = None
            if request.path=='/admin' and request.args.get('view') in ('settings','pending','testing'):
                installed={};model_error=''
                if request.args.get('view') in ('settings','testing'):
                    try:installed=models.installed()
                    except Exception:model_error='Local model service unavailable. Try again later.'
                with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
                    initialize_ai(conn)
                    batches=conn.execute('SELECT id,status,mode,total,done,applied,error FROM ai_batches ORDER BY id DESC LIMIT 5').fetchall()
                    downloads=conn.execute('SELECT model,status,progress,error FROM ai_model_downloads ORDER BY id DESC LIMIT 5').fetchall()
                    from .ai_evaluation import latest
                    evaluation=latest(conn)
                    conn.commit()
                self.ai_panel=dict(evaluation=evaluation,config=self.ai_config,installed=installed,catalog=CATALOG,error=model_error,batches=batches,downloads=downloads)

            self.feed_url = request.host_url.rstrip('/') + ('/u/'+g.user['id']+'/feed' if g.user else '/feed')
            self.path = request.full_path.rstrip('?')
            self.headers = request.headers
            self.rfile = io.BytesIO(g.request_body)
            self.client_address = (request.remote_addr or '', 0)
            self.response = None
            if g.user:
                self.session = portal_session
        def send(self, status, body, cookie=None):
            self.response = Response(body, status=status, content_type='text/html; charset=utf-8')
            if cookie:
                self.response.headers.add('Set-Cookie', cookie)
            return self.response
        def redirect(self, path, cookie=None):
            self.response = redirect(path, 303)
            if cookie:
                self.response.headers.add('Set-Cookie', cookie)
            return self.response

    @app.get('/demo-feed')
    def demo_feed():
        from .demo_content import sample_posts
        from .feed_ui import feed_body,appearance_overrides
        from .web_app import safe_url
        settings=dict(accent='#215e95',font_size=14,show_origin=1)
        settings.update(appearance_overrides({k:request.args.getlist(k) for k in request.args}))
        body='<p class="demo-banner"><b>Mock website for testing purpose</b> · Authorized MSRG reference snapshots and fictional samples; not a live MSRG feed.</p>'
        body+=feed_body(sample_posts(request.host_url.rstrip('/')),settings,esc,safe_url)
        return Response(page('ASAP sample feed',body,settings),content_type='text/html; charset=utf-8')

    @app.get('/console.js')
    def console_script():
        return Response(Path(__file__).with_name('console.js').read_text(), content_type='text/javascript; charset=utf-8')

    @app.get('/llm/evaluation-report')
    def evaluation_report():
        workspace=workspaces.get(g.user['id']) if g.user else default
        session=Adapter(workspace).session()
        if not session or not session.get('authenticated'):abort(403)
        from .ai_evaluation import latest,markdown
        with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
            result=latest(conn);conn.commit()
        if not result:abort(404)
        raw=request.args.get('format')=='json'
        response=Response(json.dumps(result,ensure_ascii=False,indent=2) if raw else markdown(result['report']),content_type='application/json' if raw else 'text/markdown; charset=utf-8')
        response.headers['Content-Disposition']='attachment; filename="asap-ai-comparison.'+('json' if raw else 'md')+'"'
        response.headers['Cache-Control']='no-store'
        return response

    @app.post('/llm/suggest')
    def ai_suggest():
        workspace=workspaces.get(g.user['id']) if g.user else default
        session=Adapter(workspace).session()
        if not session or not session.get('authenticated'):
            abort(403)
        if not secrets.compare_digest(request.form.get('csrf',''),session['csrf']):
            abort(403)
        throttle('ai-review:'+str(g.user['id'] if g.user else 'admin'),3,60)
        try:
            reviewer.submit(workspace.db,request.form.get('platform',''),request.form.get('post_id',''),g.user['id'] if g.user else 'admin')
            view=request.form.get('return_view','pending')
            if view not in ('approved','pending','rejected'):view='pending'
            return redirect('/admin?'+urlencode(dict(view=view,notice='AI review started. Results update automatically.')),303)
        except ValueError as exc:
            return document('AI review unavailable','<p>'+esc(exc)+'</p><a href="/admin?view=pending">Back to review queue</a>',400)

    @app.post('/llm/evaluate')
    @app.post('/llm/connection')
    @app.post('/llm/queue')
    @app.post('/llm/settings')
    @app.post('/llm/download')
    @app.post('/llm/batch')
    @app.post('/llm/cancel')
    def ai_controls():
        workspace=workspaces.get(g.user['id']) if g.user else default
        session=Adapter(workspace).session()
        if not session or not session.get('authenticated'):abort(403)
        if not secrets.compare_digest(request.form.get('csrf',''),session['csrf']):abort(403)
        throttle('ai-controls:'+str(g.user['id'] if g.user else 'admin'),6,60)
        try:
            if request.path=='/llm/evaluate':
                from .cloud_ai import make_model
                from .review_ai import LocalModel
                from .ai_evaluation import start
                names=request.form.getlist('evaluation_models')
                if not 1<=len(names)<=12 or len(set(names))!=len(names):raise ValueError('Select 1–12 different models')
                cfg=reviewer.config(workspace.db);selected=[]
                try:installed=models.installed()
                except Exception:
                    if cfg['connection']['provider']!='cloud':raise
                    installed={}
                for name in names:
                    if name.startswith('cloud:') and cfg['connection']['provider']=='cloud' and name=='cloud:'+cfg['connection']['cloud_model']:
                        with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:model=make_model(conn,reviewer.model,cfg)
                    elif name in installed:model=LocalModel(reviewer.model.url,name)
                    else:raise ValueError('Choose an installed model or the configured cloud model')
                    selected.append((name,model))
                start(workspace.db,selected,reviewer.slot)
                return redirect('/admin?view=testing&notice=Comparison+started.+Results+update+automatically.',303)
            if request.path=='/llm/connection':
                from .ai_credentials import add,remove
                with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
                    if request.form.get('action')=='remove':
                        remove(conn,request.form.get('key_id',''));notice='API key removed.'
                    elif request.form.get('action')=='add':
                        label,count=add(conn,request.form);notice=label+' connection checked. '+str(count)+' models available; choose a model above.'
                    else:raise ValueError('Click Add to register an API key')
                return redirect('/admin?'+urlencode(dict(view='settings',notice=notice)),303)
            if request.path=='/llm/queue':
                with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
                    initialize_ai(conn)
                    conn.execute('INSERT OR REPLACE INTO ai_queue_preferences VALUES (1,?)',(int(request.form.get('enabled')=='on'),));conn.commit()
                if workspace.runtime:workspace.runtime.wake.set()
                return redirect('/admin?view=pending&notice=Automatic+queue+review+setting+saved.',303)
            if request.path=='/llm/settings':
                from .ai_credentials import selection,activate
                cfg=reviewer.config(workspace.db);values=request.form.copy();chosen=values.get('model','')
                with closing(sqlite3.connect(workspace.db,timeout=15)) as conn:
                    if chosen.startswith('cloud:'):
                        selection(conn,chosen)
                        values['model']=cfg['local_model'];installed={cfg['local_model']:0}
                    else:installed=models.installed(force=True)
                    save_ai_settings(conn,values,installed)
                    activate(conn,chosen);conn.commit()
                return redirect('/admin?view=settings&notice=AI+settings+saved.',303)
            if request.path=='/llm/download':
                models.download(workspace.db,request.form.get('model',''))
                return redirect('/admin?view=settings&notice=Download+requested.+Progress+updates+automatically.+Apply+the+model+when+complete.',303)
            if request.path=='/llm/cancel':
                reviewer.cancel(workspace.db,request.form.get('batch_id',''))
                return redirect('/admin?view=pending&notice=Batch+stop+requested.',303)
            reviewer.run_batch(workspace.db,g.user['id'] if g.user else 'admin',request.form.get('mode','advice'))
            return redirect('/admin?view=pending&notice=AI+batch+started.+Results+update+automatically.',303)
        except ValueError as exc:
            if request.path=='/llm/connection':
                return redirect('/admin?'+urlencode(dict(view='settings',error='1',notice=str(exc))),303)
            return document('Local AI request unavailable','<p>'+esc(exc)+'</p><a href="/admin?view=settings">Local AI settings</a>',400)
        except Exception:
            if request.path=='/llm/connection':
                return redirect('/admin?'+urlencode(dict(view='settings',error='1',notice='Could not update the API connection. Check the platform and key, then try again.')),303)
            return document('Local AI unavailable','<p>Check the local model service and try again.</p><a href="/admin?view=settings">Back to settings</a>',400)

    @app.get('/bluesky/client-metadata.json')
    def bluesky_client_metadata():
        return social.bluesky_metadata()

    @app.post('/<provider>/connect')
    def social_start(provider):
        if provider=='linkedin':
            return editorial('linkedin/connect')
        if provider not in ('x','bluesky'):
            abort(404)
        workspace = workspaces.get(g.user['id']) if g.user else default
        session = Adapter(workspace).session()
        if not session or not session.get('authenticated'):
            return redirect('/signin',303)
        if not secrets.compare_digest(request.form.get('csrf',''),session['csrf']):
            abort(403)
        throttle('social-connect',5)
        try:
            url, nonce = social.begin(provider,session,workspace,g.session['token_hash'] if g.user else None)
            response = redirect(url,303)
            response.set_cookie('asap_connect_'+provider,nonce,max_age=600,secure=secure,
                                httponly=True,samesite='Lax',path='/'+provider+'/callback')
            return response
        except Exception:
            message = ('The administrator needs to configure X website authorization.' if provider=='x' and not os.environ.get('X_CLIENT_ID')
                       else 'Authorization could not start. Return to Sources and try again later.')
            return document('Connection unavailable','<p>'+esc(message)+'</p><a href="/admin?view=sources">Back to Sources</a>',400)

    def bluesky_callback():
        # One exchange per login attempt. A repeated provider redirect joins the
        # existing job rather than consuming the one-time code a second time.
        state=request.args.get('state','')
        owner=g.session['token_hash'] if g.user else None
        nonce=request.cookies.get('asap_connect_bluesky','')
        with connection_lock:
            for key,old in list(connection_jobs.items()):
                if old['expires']<time.time() and old['status']!='connecting':
                    del connection_jobs[key]
            job=connection_jobs.get(state)
            if job:
                if job['owner']!=owner or not nonce or not secrets.compare_digest(job['nonce'],nonce):
                    abort(400)
            else:
                if request.args.get('progress')=='1':return app.json.response(dict(status='expired',target='/admin?view=sources&notice=Connection+expired.+Please+Authenticate+again.'))
                try:
                    if any(len(request.args.getlist(k))!=1 for k in ('state','code','iss')) or 'error' in request.args:
                        raise ValueError('Invalid callback')
                    if len(connection_jobs)>=200:raise ValueError('Too many connections')
                    pending=social.consume('bluesky',state,nonce,owner)
                    legacy=Adapter(pending['workspace']).oauth_session_cookie(pending['session']) if pending['owner'] is None else None
                    job=dict(owner=owner,nonce=nonce,status='connecting',expires=time.time()+600,legacy=legacy)
                    connection_jobs[state]=job
                    code,issuer=request.args['code'],request.args['iss']
                    def finish():
                        try:
                            social.complete(pending,code,issuer)
                            result='complete'
                        except Exception:
                            result='error'
                        with connection_lock:job['status']=result
                    threading.Thread(target=finish,daemon=True).start()
                except Exception:
                    return document('Connection unsuccessful','<p>The connection expired or was declined. Please return to Sources and Authenticate again.</p><a href="/admin?view=sources">Back to Sources</a>',400)
            status=job['status']
        target='/admin?view=sources&'+('notice=Account+connected.+Automatic+polling+remains+off+for+new+sources.' if status=='complete' else 'notice=Bluesky+could+not+be+connected.+Please+Authenticate+again.')
        if request.args.get('progress')=='1':
            response=app.json.response(dict(status=status,target=target if status!='connecting' else None))
        elif status=='error':
            response=document('Connection unsuccessful','<p>Bluesky could not be connected. Please return to Sources and Authenticate again.</p><a href="/admin?view=sources">Back to Sources</a>',400)
        elif status=='complete':
            response=redirect(target,303)
        else:
            from .feed_ui import platform_icon
            poll='/bluesky/callback?'+urlencode(dict(state=state,progress='1'))
            response=Response('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Connecting · ASAP</title>
                <style>*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f7f9fc;color:#172b45;font-family:system-ui,-apple-system,sans-serif}main{text-align:center;padding:40px 24px;max-width:460px}.brand{font-size:13px;font-weight:700;letter-spacing:.18em;color:#64748b;margin-bottom:32px}.connection-icon{width:64px;height:64px;margin:0 auto 20px}.connection-icon svg{display:block;width:100%;height:100%}.spinner{width:32px;height:32px;margin:0 auto 24px;border:3px solid #dce5ef;border-top-color:#2563eb;border-radius:50%;animation:spin .9s linear infinite}h1{font-size:22px;font-weight:600;letter-spacing:-.03em;margin:0 0 12px}p{font-size:14px;line-height:1.6;color:#69768a;margin:0}@keyframes spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.spinner{animation-duration:2s}}</style></head>
                <body><main data-connection-poll="'''+esc(poll)+'''" role="status" aria-live="polite"><div class="brand">ASAP</div><div class="connection-icon" aria-hidden="true">'''+platform_icon('bluesky')+'''</div><div class="spinner" aria-hidden="true"></div><h1>Connecting to Bluesky</h1><p id="connection-message">Finishing your connection.<br>Please don’t refresh your browser.</p></main><script src="/assets/connection-progress.js?v=1" defer></script></body></html>''',content_type='text/html; charset=utf-8')
        if job.get('legacy'):response.headers.add('Set-Cookie',job['legacy'])
        response.headers['Cache-Control']='no-store'
        response.headers['Referrer-Policy']='no-referrer'
        return response

    @app.get('/<provider>/callback')
    def social_callback(provider):
        # LinkedIn retains its existing callback handler.
        if provider=='linkedin':
            return editorial('linkedin/callback')
        if provider not in ('x','bluesky'):
            abort(404)
        if provider=='bluesky':
            return bluesky_callback()
        try:
            if any(len(request.args.getlist(k))!=1 for k in ('state',)) or len(request.args.getlist('code'))>1:
                raise ValueError('Invalid callback')
            pending = social.consume(provider,request.args['state'],request.cookies.get('asap_connect_'+provider,''),
                                     g.session['token_hash'] if g.user else None)
            if 'error' in request.args or not request.args.get('code'):
                raise ValueError('Authorization declined')
            if provider=='bluesky' and len(request.args.getlist('iss'))!=1:
                raise ValueError('Missing issuer')
            # Strict legacy cookies are absent during a cross-site redirect.
            # Reissue the same verified session as Lax so the following Sources
            # navigation retains login; CSRF remains required for every mutation.
            legacy_cookie = Adapter(pending['workspace']).oauth_session_cookie(pending['session']) if pending['owner'] is None else None
            social.complete(pending,request.args['code'],request.args.get('iss',''))
            response = redirect('/admin?view=sources&notice=Account+connected.+Automatic+polling+remains+off+for+new+sources.',303)
            if legacy_cookie:
                response.headers.add('Set-Cookie',legacy_cookie)
        except Exception:
            response = document('Connection unsuccessful','<p>The connection was declined, expired, or could not be verified. Return to Sources to start again. Bluesky Authenticate currently supports bsky.social hosted accounts.</p><a href="/admin?view=sources">Back to Sources</a>',400)
        response.delete_cookie('asap_connect_'+provider,path='/'+provider+'/callback')
        return response

    @app.route('/u/<uid>/feed')
    @app.route('/u/<uid>/embed-demo')
    def public_workspace(uid):
        try:
            workspace = workspaces.get(uid)
        except ValueError:
            abort(404)
        handler = Adapter(workspace)
        handler.path = ('/feed' if request.path.endswith('/feed') else '/embed-demo')+('?' + request.query_string.decode('ascii',errors='ignore') if request.query_string else '')
        # Public feeds must not inherit an authenticated viewer's workspace context.
        handler.do_GET()
        response = handler.response
        if request.path.endswith('/embed-demo'):
            response.set_data(response.get_data().replace(b'src="/feed', ('src="/u/' + uid + '/feed').encode()))
        return response

    @app.route('/<path:path>', methods=['GET', 'POST'])
    def editorial(path):
        if path == 'logout' and g.user:
            check_csrf()
            with cache_lock:
                previous = legacy_sessions.pop(g.session['token_hash'], None)
                if previous:
                    previous['authenticated'] = False
            accounts.logout(g.token)
            response = redirect('/signin', 303)
            response.delete_cookie(COOKIE, path='/')
            response.delete_cookie('asap_session_5000', path='/')
            return response
        # /feed and /embed-demo retain the original deployment's public identity.
        workspace = default if path in ('feed', 'embed-demo') or not g.user else workspaces.get(g.user['id'])
        if path == 'login' and g.user:
            return redirect('/admin', 303)
        if path == 'linkedin/callback':
            state = request.args.get('state', '')
            # Strict administrator cookies are deliberately absent on this cross-site
            # callback. Route only by an existing opaque state, then the core verifies
            # the nonce, expiry and the initiating session before any network call.
            candidates = [default] + list(workspaces.active.values())
            for candidate in candidates:
                with candidate.oauth.lock:
                    pending = candidate.oauth.pending.get(state)
                if pending:
                    session = pending['session']
                    if session.get('user_id'):
                        with closing(accounts.connect()) as conn:
                            alive = conn.execute('SELECT 1 FROM sessions WHERE user_id=? AND csrf=? AND expires>?', (session['user_id'], session['csrf'], time.time())).fetchone()
                        if not alive:
                            session['authenticated'] = False
                        if not g.user or g.user['id'] != session['user_id'] or g.session['csrf'] != session['csrf']:
                            return document('LinkedIn connection expired', '<p>Return to Sources in the account that started this connection.</p>', 400)
                    workspace = candidate
                    break
        if g.user and request.method == 'POST' and path == 'notifications':
            check_csrf()
            if not g.user['email_verified']:
                return document('Verify your notification address', '<p>Link Google with your account email before enabling email notifications. A verified workspace owner can manage notification recipients.</p>', 403)
        handler = Adapter(workspace)
        if request.method == 'POST':
            handler.do_POST()
        else:
            handler.do_GET()
        response = handler.response
        if response is None:
            abort(500)
        if g.user and response.content_type.startswith('text/html') and path == 'admin':
            uid = g.user['id']
            content = response.get_data().replace(b'href="/feed"', ('href="/u/' + uid + '/feed"').encode()).replace(b'href="/embed-demo"', ('href="/u/' + uid + '/embed-demo"').encode())
            content = content.replace(b'<h1>ASAP Admin</h1>', ('<h1>ASAP Workspace</h1><span>' + esc(g.user['email']) + '</span>').encode())
            response.set_data(content)
        return response

    return app
