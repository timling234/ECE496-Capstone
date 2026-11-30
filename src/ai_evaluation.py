"""Bounded model x prompt comparison. No editorial writes or social API calls."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import threading
import time
from .review_ai import LocalModel,POLICY,LEGACY_POLICY,PUBLICATION_POLICY,CHECKLIST_POLICY
from .store_poc import ROOT

PROMPTS={'baseline':LEGACY_POLICY,'publication':PUBLICATION_POLICY,'checklist':CHECKLIST_POLICY}
PROMPT_LABELS={'baseline':'Prompt 1','publication':'Prompt 2','checklist':'Prompt 3 (default)'}


def initialize(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS ai_evaluations (id INTEGER PRIMARY KEY,status TEXT NOT NULL,created_at REAL NOT NULL,report TEXT NOT NULL)')


def latest(conn):
    initialize(conn)
    row=conn.execute('SELECT id,status,report FROM ai_evaluations ORDER BY id DESC LIMIT 1').fetchone()
    return dict(id=row[0],status=row[1],report=json.loads(row[2])) if row else None


def cases():
    return json.loads((ROOT/'config/ai_comparison_cases.json').read_text())['cases']


def compare(models,samples=None,progress=None,prompts=None):
    samples=samples or cases();results=[];summary=[];prompts=prompts or PROMPTS
    for label,model in models:
        for prompt,policy in prompts.items():
            model.policy=policy;rows=[]
            for case in samples:
                started=time.monotonic();post=dict(text=case['text'],platform=case.get('platform','linkedin'),created_at=None,metadata=case.get('metadata',{}))
                try:
                    model.last_usage={}
                    output=model.review(post,apply_rules=False)
                    actual=output['recommendation'];reason=output['reason'];usage=getattr(model,'last_usage',{})
                except Exception:
                    actual='error';reason='Request failed; no retry. Check model availability, credentials and quota.';usage={}
                from .publishing_policy import recommendation
                rule=recommendation(post)
                row=dict(model=label,prompt=prompt,id=case['id'],expected=case['expected'],actual=actual,correct=actual==case['expected'],reason=reason,seconds=round(time.monotonic()-started,3),usage=usage,rule_decision=rule['recommendation'] if rule else None)
                rows.append(row);results.append(row)
                if progress:progress(results)
                # Stop this configuration after an error instead of spending quota on repeats.
                if actual=='error':break
            n=len(rows);valid=[r for r in rows if r['actual']!='error']
            summary.append(dict(model=label,prompt=prompt,attempted=n,total=len(samples),correct=sum(r['correct'] for r in rows),accuracy=round(sum(r['correct'] for r in rows)/len(samples),3),false_approve=sum(r['expected']!='approve' and r['actual']=='approve' for r in rows),false_reject=sum(r['expected']!='reject' and r['actual']=='reject' for r in rows),needs_review=sum(r['actual']=='needs_review' for r in rows),errors=sum(r['actual']=='error' for r in rows),mean_seconds=round(statistics.mean(r['seconds'] for r in valid),3) if valid else None,prompt_tokens=sum(r['usage'].get('prompt_tokens',0) for r in rows),completion_tokens=sum(r['usage'].get('completion_tokens',0) for r in rows),cost='No metered API charge' if isinstance(model,LocalModel) and not hasattr(model,'request_model') else 'Not available; provider pricing not configured'))
            if rows[-1]['actual']=='error':break
    return dict(scope='Text-only model inference, fixed publishing rules bypassed and reported separately. No posts fetched, published, rejected or deleted.',labels='Expected labels are draft reference judgments based on project requirements; confirm with Tim before claiming a human-validated benchmark.',cases=len(samples),case_sha256=hashlib.sha256(json.dumps(samples,sort_keys=True).encode()).hexdigest(),prompts=prompts,summary=summary,results=results)


def start(db,models,slot=None):
    if not 1<=len(models)<=12:raise ValueError('Select 1–12 models')
    if slot and not slot.acquire(blocking=False):raise ValueError('AI is busy. Wait for the current review or comparison to finish.')
    try:
        return _start(db,models,slot)
    except Exception:
        if slot:slot.release()
        raise


def _start(db,models,slot):
    with closing(sqlite3.connect(db,timeout=15)) as conn:
        initialize(conn);conn.execute('BEGIN IMMEDIATE')
        if conn.execute("SELECT 1 FROM ai_evaluations WHERE status='running'").fetchone():raise ValueError('A comparison is already running')
        job=conn.execute("INSERT INTO ai_evaluations(status,created_at,report) VALUES ('running',?,?)",(time.time(),json.dumps(dict(results=[],summary=[])))).lastrowid;conn.commit()
    def work():
        def update(rows):
            with closing(sqlite3.connect(db,timeout=15)) as conn:
                conn.execute('UPDATE ai_evaluations SET report=? WHERE id=?',(json.dumps(dict(results=rows,summary=[])),job));conn.commit()
        try:
            report=compare(models,progress=update)
            state='complete_with_errors' if any(r['actual']=='error' for r in report['results']) else 'complete'
        except Exception:
            state='error';report=dict(summary=[],results=[],error='Comparison interrupted; no automatic retry.')
        with closing(sqlite3.connect(db,timeout=15)) as conn:
            conn.execute('UPDATE ai_evaluations SET status=?,report=? WHERE id=?',(state,json.dumps(report),job));conn.commit()
        if slot:slot.release()
    threading.Thread(target=work,daemon=True,name='asap-ai-comparison').start()
    return job


def markdown(report):
    lines=['# ASAP model and prompt comparison','',report.get('scope','Comparison in progress.'),'',report.get('labels',''),'','## Appendix — model performance summary','','| Model | Prompt | Attempted / cases | Correct / cases | Errors | False approve | False reject | Needs review | Mean seconds | Tokens in/out |','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    if report.get('findings'):
        index=lines.index('## Appendix — model performance summary')
        lines[index:index]=['## Findings and recommendation','']+['- '+v for v in report['findings']]+['']
    for r in report.get('summary',[]):
        model=r['model'].replace('|','/').replace('\n',' ')
        lines.append(f"| {model} | {PROMPT_LABELS.get(r['prompt'],r['prompt'])} | {r['attempted']}/{r['total']} | {r['correct']}/{r['total']} | {r['errors']} | {r['false_approve']} | {r['false_reject']} | {r['needs_review']} | {r['mean_seconds']} | {r['prompt_tokens']}/{r['completion_tokens']} |")
    if report.get('validation50'):
        followup=report['validation50'];score=followup['summary'][0]
        lines+=['','## Follow-up — current default on 50 new cases','',f"Gemma 4 E2B with Prompt 3 matched {score['correct']}/{score['total']} draft reference labels ({score['accuracy']:.0%}). Mean judgment time: {score['mean_seconds']} seconds. False approvals: {score['false_approve']}; false rejections: {score['false_reject']}; request failures: {score['errors']}.",'',followup['labels'],'']
        for row in followup['results']:
            if not row['correct']:lines.append(f"- {row['id']}: expected {row['expected']}, got {row['actual']}. {row['reason']}")
    if report.get('resources'):
        lines+=['','## Appendix — RAM and preheat','','RAM is the model runner process RSS snapshot immediately after preloading, in decimal GB. It is not peak system or GPU memory. Preheat is one empty-prompt load after unloading that model; filesystem cache may remain warm. Cloud server RAM and preheat are not exposed.','','| Model | Process RAM (GB) | Preheat (s) |','|---|---:|---:|']
        for name,item in report['resources']['measurements'].items():
            lines.append(f"| {name} | {item.get('resident_process_rss_gb','Unavailable')} | {item.get('preheat_seconds','Unavailable')} |")
        for name in sorted({r['model'] for r in report.get('summary',[]) if r['model'].startswith('deepseek')}):
            lines.append(f'| {name} | Not exposed | Not exposed |')
    lines+=['','Single pass per configuration; exploratory comparison, not a statistical ranking. Expected labels are provisional and some refined-prompt examples overlap the evaluation cases; this is not a held-out generalization test. False approvals include approving cases expected to need human review. Errors and unattempted cases are not successes. Local inference has no metered API charge; Server compute cost is not measured. Cloud token totals require provider usage metadata.','', '## Errors and disagreements','']
    for r in report.get('results',[]):
        if not r['correct']:lines.append(f"- {r['model']} / {r['prompt']} / {r['id']}: expected {r['expected']}, got {r['actual']}. {r['reason']}")
    return '\n'.join(lines)+'\n'


def panel(ai,csrf,esc):
    cfg=ai['config'];connection=cfg['connection'];names=list(ai['installed'])
    if connection['provider']=='cloud':names.append('cloud:'+connection['cloud_model'])
    body='<section class="panel"><h2>Model &amp; prompt comparison</h2><p>Compare up to 12 models using the same 20 reference cases and three prompts (60 judgments per model). Prompt 1 is the legacy baseline; Prompt 2 is the previous publication policy; Prompt 3 adds the checklist and is the current default. Comparisons do not change production settings. Fixed rules are scored separately. No social API calls or editorial changes.</p><form method="post" action="/llm/evaluate"><input type="hidden" name="csrf" value="'+csrf+'">'
    body+=''.join('<label style="display:block"><input type="checkbox" name="evaluation_models" value="'+esc(name)+'">'+esc(name)+'</label>' for name in names)
    body+='<p>Cloud comparisons use the configured API and may incur charges. Unavailable models are not downloaded automatically.</p><button '+('disabled' if not names or ai.get('evaluation',{} ) and ai['evaluation']['status']=='running' else '')+'>Run comparison</button></form>'
    result=ai.get('evaluation')
    if result:
        body+='<p>'+esc(result['status'])+' · '+str(len(result['report'].get('results',[])))+' judgments</p><p><a href="/llm/evaluation-report">Download report + appendix</a> · <a href="/llm/evaluation-report?format=json">Raw results</a></p>'
        if result['report'].get('summary'):body+='<pre style="white-space:pre-wrap">'+esc(markdown(result['report']).split('## Errors')[0])+'</pre>'
    return body+'</section>'
