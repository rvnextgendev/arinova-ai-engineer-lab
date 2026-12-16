"""Worker scripts run inside the existing isolated Docker workspace."""
# Profiles are deliberately bounded for local inference. Oversized jobs fail
# explicitly rather than silently dropping the approved task or truncating code.
DIRECT_PROFILES = {
    "compact": {"context": 8192, "output": 3072, "retry_output": 4096},
    "balanced": {"context": 16384, "output": 4096, "retry_output": 6144},
    "extended": {"context": 32768, "output": 6144, "retry_output": 12288},
}
DIRECT = r"""
import ast, json, sys, urllib.request, urllib.error, pathlib, re, time, socket
root = pathlib.Path('/workspace').resolve()
prompt = sys.argv[2]
# Host supplies only bounded numeric settings, not model-generated arguments.
settings = json.loads(sys.argv[4]) if len(sys.argv)>4 else {'context':16384,'output':4096,'retry_output':6144,'timeout':600}
ctx, first, retry = (int(settings[k]) for k in ('context','output','retry_output'))
if not 8192 <= ctx <= 32768 or not 2048 <= first <= retry <= min(12288,ctx-2048):
    raise ValueError('Invalid direct generation profile')
deadline = time.monotonic()+max(10,min(900,int(settings.get('timeout',600))))-5
marker = 'NOVA_USAGE_' + sys.argv[3] + ' '
diag = 'NOVA_DIRECT_' + sys.argv[3] + ' '
def report(status, **fields):
    print(diag+json.dumps({'status':status,**fields}),flush=True)
    print('Direct generation: '+status.replace('_',' '),flush=True)
schema = {'type':'object','required':['files'],'additionalProperties':False,'properties':{'files':{'type':'array','minItems':1,'maxItems':30,'items':{'type':'object','required':['path','content'],'additionalProperties':False,'properties':{'path':{'type':'string'},'content':{'type':'string'}}}}}}
system = ('Generate complete Python standard library source, discoverable unittest tests and README.md. '
          'Return only JSON with files containing full path and content; no placeholders, ellipses or partial functions. '
          'For repairs return only complete changed files; preserve unrelated existing files and working tests. Do not include secrets. '
          'Do not overwrite files whose contents were omitted from the bounded context.')
existing = {}
for p in sorted(root.rglob('*')):
    if (p.is_file() and not p.is_symlink() and p.suffix in {'.py','.md','.txt','.json','.toml'}
        and p.resolve().is_relative_to(root) and not any(x.startswith('.') or x=='__pycache__' for x in p.relative_to(root).parts)):
        if len(existing)>=100:
            report('context_budget_exceeded',reason='workspace contains over 100 files; split task or use repository engine')
            raise RuntimeError('Workspace exceeds direct engine context limits')
        sensitive=any(term in p.name.lower() for term in ('secret','credential','password','token','appsettings'))
        existing[p.relative_to(root).as_posix()] = p.read_text(encoding='utf-8',errors='replace') if p.suffix in {'.py','.md'} and not sensitive and p.stat().st_size<=100000 else None
def message(budget, correction):
    # Conservative byte estimate, not a tokenizer. Preserve the request and
    # manifest intact. Optional file contents are admitted in full, not clipped.
    manifest = list(existing)
    prefix = prompt+'\nWorkspace file names: '+json.dumps(manifest)+'\n'+correction
    limit = (ctx-budget-768)*2
    if len((system+prefix+json.dumps(schema)).encode())>limit:
        report('context_budget_exceeded',context_tokens=ctx,output_limit=budget,reason='approved prompt and manifest exceed conservative input budget')
        raise RuntimeError('Direct context budget exceeded; choose a larger profile or split the requirement')
    included={}
    for name,body in existing.items():
        if body is None:
            continue
        candidate={**included,name:body}
        if len((system+prefix+json.dumps(schema)+json.dumps(candidate)).encode())<=limit:
            included=candidate
    omitted=set(existing)-set(included)
    print('Context: '+str(ctx)+' tokens; output limit '+str(budget)+'; '+str(len(included))+' full files, '+str(len(omitted))+' omitted',flush=True)
    return prefix+'\nFull contents of selected files: '+json.dumps(included),omitted
def validate(content, omitted):
    parsed=json.loads(content)
    files=parsed.get('files') if isinstance(parsed,dict) else None
    if not isinstance(files,list) or not 1<=len(files)<=30:
        raise ValueError('invalid_structure')
    pending={}
    for f in files:
        if not isinstance(f,dict) or not isinstance(f.get('path'),str) or not isinstance(f.get('content'),str):
            raise ValueError('invalid_structure')
        name,body=f['path'],f['content']
        parts=name.split('/')
        if any(not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*',x) or x.endswith('.') or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]} for x in parts):
            raise ValueError('unsafe_output_path')
        path=root.joinpath(*parts)
        if (path.suffix not in {'.py','.md','.txt','.json','.toml'} or not path.resolve().is_relative_to(root)
            or any(q.is_symlink() for q in [path,*path.parents]) or path in pending or name in omitted):
            raise ValueError('unsafe_output_path')
        if not body.strip() or len(body.encode())>100000:
            raise ValueError('incomplete_project')
        if path.suffix=='.py':
            try:
                ast.parse(body,filename=name)
            except (SyntaxError,ValueError) as exc:
                raise ValueError('invalid_python_syntax') from exc
        pending[path]=body
    names={name for name,body in existing.items() if body is not None and body.strip()}|{p.relative_to(root).as_posix() for p in pending}
    if (not any(n.endswith('.py') and not pathlib.PurePosixPath(n).name.startswith('test') for n in names)
        or not any(n.endswith('.py') and pathlib.PurePosixPath(n).name.startswith('test') for n in names)
        or not any(pathlib.PurePosixPath(n).name.lower()=='readme.md' for n in names)):
        raise ValueError('incomplete_project')
    return pending
budget=first
correction=''
for attempt in range(1,3):
    user,omitted=message(budget,correction)
    remaining=deadline-time.monotonic()
    if remaining<10:
        report('provider_timeout',attempt=attempt,reason='no remaining attempt time')
        raise RuntimeError('Direct generation deadline exceeded')
    body={'model':sys.argv[1],'stream':True,'format':schema,'messages':[{'role':'system','content':system},{'role':'user','content':user}],
          'options':{'temperature':0,'num_ctx':ctx,'num_predict':budget}}
    req=urllib.request.Request('http://host.docker.internal:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    print('Requesting direct Ollama generation, attempt '+str(attempt),flush=True)
    print(marker+json.dumps({'state':'start','attempt':attempt}),flush=True)
    started=time.monotonic()
    result={};chunks=[];count=0;next_progress=1000;last_progress=started;ok=False
    status='provider_unavailable';pending=None
    try:
        with urllib.request.urlopen(req, timeout=remaining) as response:
            for line in response:
                if time.monotonic()>deadline:
                    raise TimeoutError('Direct deadline reached')
                if not line.strip():
                    continue
                if len(line)>2000000:
                    status='output_limit_exceeded'
                    raise ValueError(status)
                item=json.loads(line)
                if not isinstance(item,dict) or item.get('error'):
                    status='provider_error'
                    raise ValueError(status)
                chunk=item.get('message',{}).get('content','')
                if not isinstance(chunk,str):
                    status='invalid_structure';raise ValueError(status)
                chunks.append(chunk);count+=len(chunk.encode())
                if count>2000000:
                    status='output_limit_exceeded';raise ValueError(status)
                if count>=next_progress or time.monotonic()-last_progress>=15:
                    print('Receiving model output: '+str(count)+' bytes (not written yet)',flush=True)
                    next_progress=count+1000;last_progress=time.monotonic()
                if item.get('done') is True:
                    result=item
                    break
        if not result:
            status='incomplete_stream';raise ValueError(status)
        if result.get('done_reason')=='length':
            status='output_truncated';raise ValueError(status)
        # Some older local versions omit done_reason but still report done.
        if result.get('done_reason') not in (None,'stop'):
            status='incomplete_stream';raise ValueError(status)
        try:
            pending=validate(''.join(chunks),omitted)
        except json.JSONDecodeError as exc:
            status='invalid_structure';raise ValueError(status) from exc
        except ValueError as exc:
            status=str(exc);raise
        ok=True;status='validated_output'
    except (TimeoutError,socket.timeout):
        status='provider_timeout'
    except urllib.error.HTTPError as exc:
        status='provider_http_error'
        try:
            detail=exc.read(4096).decode(errors='replace').lower()
            if any(term in detail for term in ('out of memory','more system memory','insufficient memory','not enough memory','unable to allocate')):
                status='provider_memory'
            elif 'model' in detail and 'not found' in detail:
                status='provider_model_unavailable'
        except OSError:
            pass
        report(status,attempt=attempt,http_status=exc.code)
    except urllib.error.URLError as exc:
        status='provider_timeout' if isinstance(exc.reason,TimeoutError) else 'provider_unavailable'
    except (ValueError,KeyError,TypeError,AttributeError):
        if status not in {'provider_error','output_truncated','output_limit_exceeded','invalid_structure','incomplete_project','invalid_python_syntax','unsafe_output_path','incomplete_stream'}:
            status='invalid_structure'
    finally:
        print(marker+json.dumps({'state':'end','attempt':attempt,'ok':ok,'ms':round((time.monotonic()-started)*1000,2),
              'prompt_eval_count':result.get('prompt_eval_count'),'eval_count':result.get('eval_count')}),flush=True)
        report(status,attempt=attempt,context_tokens=ctx,output_limit=budget,
               done_reason=result.get('done_reason') if result.get('done_reason') in ('length','stop') else None,
               input_tokens=result.get('prompt_eval_count'),output_tokens=result.get('eval_count'))
    if ok:
        break
    if attempt==2 or status in {'provider_timeout','provider_http_error','provider_memory','provider_model_unavailable','provider_unavailable','provider_error','unsafe_output_path'}:
        raise RuntimeError('Direct generation failed: '+status)
    budget=retry
    correction='Previous output did not satisfy the complete file schema ('+status+'). Return complete concise source, tests and README. Do not repeat truncated or invalid output.'
else:
    raise RuntimeError('Direct generation attempts exhausted')
# Validate all proposed files before modifying the workspace. Incomplete model
# responses never write files; the host still runs compilation and unittest.
for p,content in pending.items():
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(content,encoding='utf-8')
    print('Wrote '+str(p.relative_to(root)),flush=True)
"""

AIDER = r"""
import os, sys, subprocess
os.environ['OLLAMA_API_BASE']='http://host.docker.internal:11434'
os.environ['AIDER_ANALYTICS']='false'
cmd=[sys.executable,'-m','aider','--model','ollama_chat/'+sys.argv[1],
     '--no-git','--no-auto-commits','--no-analytics','--yes-always',
     '--message','Create or repair Python standard library source, unittest tests and README. Preserve unrelated files. '+sys.argv[2]]
raise SystemExit(subprocess.call(cmd,cwd='/workspace'))
"""

OPENCODE = r"""
import os, sys, subprocess, json, tempfile
# OpenCode uses an OpenAI-compatible local Ollama endpoint.
config = {"provider":{"ollama":{"npm":"@ai-sdk/openai-compatible","name":"Local Ollama","options":{"baseURL":"http://host.docker.internal:11434/v1"},"models":{sys.argv[1]:{"name":sys.argv[1]}}}},"permission":{"edit":"allow","bash":"deny","webfetch":"deny","external_directory":"deny"}}
with tempfile.TemporaryDirectory() as d:
    path=os.path.join(d,"opencode.json")
    with open(path,"w") as f: json.dump(config,f)
    os.environ["OPENCODE_CONFIG"]=path
    raise SystemExit(subprocess.call(["opencode","run","--model","ollama/"+sys.argv[1],"Edit actual Python source and add unittest tests. Preserve unrelated files. "+sys.argv[2]],cwd="/workspace"))
"""
