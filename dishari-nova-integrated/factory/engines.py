"""Worker scripts run inside the existing isolated Docker workspace."""
DIRECT = r"""
import json, sys, urllib.request, pathlib, re, time
root = pathlib.Path('/workspace').resolve()
prompt = sys.argv[2]
existing = {}
for p in root.rglob('*'):
    if p.is_file() and not p.is_symlink() and p.suffix in {'.py','.md'} and p.resolve().is_relative_to(root) and not any(x.startswith('.') for x in p.relative_to(root).parts):
        if p.stat().st_size <= 12000 and len(existing) < 12:
            existing[str(p.relative_to(root))] = p.read_text(errors='replace')
schema = {'type':'object','required':['files'],'additionalProperties':False,'properties':{'files':{'type':'array','minItems':1,'maxItems':30,'items':{'type':'object','required':['path','content'],'additionalProperties':False,'properties':{'path':{'type':'string'},'content':{'type':'string'}}}}}}
body = {'model':sys.argv[1], 'stream':False, 'format':schema,
        'messages':[{'role':'system','content':'Generate Python standard library source, unittest tests and README. Return JSON object with files array of objects containing path and content. Preserve unrelated files. Do not include secrets.'},
                    {'role':'user','content':prompt+'\nCurrent files: '+json.dumps(existing)}],
        'options':{'temperature':0,'num_ctx':4096,'num_predict':2048}}
req = urllib.request.Request('http://host.docker.internal:11434/api/chat', data=json.dumps(body).encode(), headers={'Content-Type':'application/json'})
print('Requesting direct Ollama generation', flush=True)
for attempt in range(2):
    req = urllib.request.Request('http://host.docker.internal:11434/api/chat', data=json.dumps(body).encode(), headers={'Content-Type':'application/json'})
    marker = 'NOVA_USAGE_' + sys.argv[3] + ' '
    print(marker + json.dumps({'state':'start','attempt':attempt+1}), flush=True)
    started = time.monotonic()
    result, ok = {}, False
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            result=json.loads(response.read(2000000))
        ok = True
    finally:
        data = result if isinstance(result, dict) else {}
        print(marker + json.dumps({'state':'end','attempt':attempt+1,'ok':ok,
              'ms':round((time.monotonic()-started)*1000,2),
              'prompt_eval_count':data.get('prompt_eval_count'),
              'eval_count':data.get('eval_count')}), flush=True)
    try:
        parsed=json.loads(result['message']['content'])
        files=parsed.get('files') if isinstance(parsed,dict) else None
        if not isinstance(files,list) or not 1 <= len(files) <= 30 or not all(isinstance(f,dict) and isinstance(f.get('path'),str) and isinstance(f.get('content'),str) for f in files):
            raise ValueError('Expected files array with path and content')
        break
    except (ValueError, KeyError, TypeError) as exc:
        print('Invalid structured response, attempt '+str(attempt+1)+': '+str(exc),flush=True)
        if attempt == 1:
            raise RuntimeError('Ollama did not return the required source file schema') from exc
        body['messages'].append({'role':'user','content':'Return only the required JSON object with files array. Every item must have path and content strings. Include source, tests and README.'})
if not isinstance(files,list) or not 1 <= len(files) <= 30:
    raise ValueError('Invalid file count')
pending={}
for f in files:
    name=f['path']; content=f['content']
    if not isinstance(name,str) or not isinstance(content,str) or len(content.encode())>100000:
        raise ValueError('Invalid file')
    parts=name.split('/')
    if any(not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', x) or x.endswith('.') or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]} for x in parts):
        raise ValueError('Unsafe path')
    p=root.joinpath(*parts)
    if p.suffix not in {'.py','.md','.txt','.json','.toml'} or not p.resolve().is_relative_to(root) or any(q.is_symlink() for q in [p,*p.parents]) or p in pending:
        raise ValueError('Unsafe or duplicate output')
    pending[p]=content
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
