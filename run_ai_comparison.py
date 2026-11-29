"""Run all installed local models against three prompts; checkpoint and reuse exact results."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import requests
from src.ai_evaluation import PROMPTS, cases, compare, markdown
from src.review_ai import LocalModel


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:11434')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--reuse',type=Path,action='append',default=[])
    args=parser.parse_args()
    samples=cases();case_hash=hashlib.sha256(json.dumps(samples,sort_keys=True).encode()).hexdigest()
    sources=[]
    for path in [*args.reuse,args.output]:
        if path.exists():
            source=json.loads(path.read_text())
            if source.get('case_sha256')==case_hash:sources.append((str(path),source))
    with requests.Session() as session:
        session.trust_env=False
        response=session.get(args.url+'/api/tags',timeout=10);response.raise_for_status()
        installed=response.json()['models']
    grouped={}
    for item in installed:
        if 'cloud' in item['name'].lower() or item.get('remote_model') or item.get('remote_host'):continue
        grouped.setdefault(item['digest'],[]).append(item['name'])
    report=dict(scope='Text-only model inference, fixed publishing rules bypassed and reported separately. No posts fetched, published, rejected or deleted.',labels='Draft reference labels based on project requirements; not independently human-validated.',cases=len(samples),case_sha256=case_hash,prompts=PROMPTS,summary=[],results=[],models=[],status='running',started_at=time.time(),new_requests=0,reused_judgments=0)
    def save():
        args.output.parent.mkdir(parents=True,exist_ok=True)
        temporary=args.output.with_suffix('.tmp');temporary.write_text(json.dumps(report,ensure_ascii=False,indent=2));temporary.replace(args.output)
        args.output.with_suffix('.md').write_text(markdown(report))
    for digest,aliases in grouped.items():
        name=sorted(aliases,key=lambda n:(n.startswith('jarvis-'),n))[0]
        report['models'].append(dict(model=name,digest=digest,aliases=aliases))
        for prompt,policy in PROMPTS.items():
            cached=None
            for path,old in reversed(sources):
                if old.get('prompts',{}).get(prompt)!=policy:continue
                for alias in aliases:
                    rows=[r for r in old.get('results',[]) if r['model']==alias and r['prompt']==prompt]
                    summary=next((s for s in old.get('summary',[]) if s['model']==alias and s['prompt']==prompt),None)
                    if len(rows)==len(samples) and summary and not summary['errors']:
                        cached=(path,rows,summary);break
                if cached:break
            if cached:
                path,rows,summary=cached
                report['results'].extend(dict(r,model=name,reused_from=path) for r in rows)
                report['summary'].append(dict(summary,model=name));report['reused_judgments']+=len(rows)
                print(name,prompt,'reused',len(rows),flush=True);save();continue
            print(name,prompt,'running',flush=True)
            model=LocalModel(args.url,name)
            before=len(report['results'])
            def progress(rows):
                report['results'][before:]=rows
                save()
            part=compare([(name,model)],samples,progress,prompts={prompt:policy})
            report['summary'].extend(part['summary']);report['new_requests']+=len(part['results']);save()
            print(name,prompt,part['summary'][0]['correct'],'/',len(samples),flush=True)
            if any(r['actual']=='error' for r in part['results']):break
    report['status']='complete_with_errors' if any(r['actual']=='error' for r in report['results']) else 'complete'
    report['finished_at']=time.time();save()
    print(report['status'],'new:',report['new_requests'],'reused:',report['reused_judgments'],flush=True)

if __name__=='__main__':main()
