"""Stream official gzip files into GCS from Cloud Shell, not a laptop.
No local raw-data copy; successful objects have source/hash metadata.
"""
import concurrent.futures
import argparse,hashlib,json,os,pathlib,subprocess,time,urllib.request,uuid
p=argparse.ArgumentParser();p.add_argument('--manifest',default='amazon_2023_categories.json');p.add_argument('--bucket',default=os.environ.get('GCS_BUCKET'),help='target bucket, or set GCS_BUCKET');p.add_argument('--execute',action='store_true');p.add_argument('--include-unknown',action='store_true');p.add_argument('--categories',nargs='*');p.add_argument('--workers',type=int,default=4);a=p.parse_args();assert 1<=a.workers<=4;assert a.bucket,'Pass --bucket or set GCS_BUCKET'
manifest=json.loads(pathlib.Path(a.manifest).read_text())
items=[r for r in manifest['categories'] if (a.include_unknown or r['category']!='Unknown') and (not a.categories or r['category'] in a.categories)]
assert items
print(json.dumps({'mode':'execute' if a.execute else 'plan','categories':len(items),'files':len(items)*2,'bucket':a.bucket,'unknown_included':a.include_unknown}),flush=True)
if not a.execute: raise SystemExit()
if not (os.environ.get('CLOUD_SHELL')=='true' or os.environ.get('DEVSHELL_PROJECT_ID')):
    raise SystemExit('Run inside authenticated Google Cloud Shell; local full-data transfer is disabled.')
def run(args,**kw): return subprocess.run(['gcloud',*args],check=True,**kw)
def ingest(item,kind):
    url=item[kind];name=url.rsplit('/',1)[-1];dest=f'gs://{a.bucket}/raw/{item["category"]}/{name}'
    # Resume only objects explicitly marked complete by this script.
    probe=subprocess.run(['gcloud','storage','objects','describe',dest,'--format=json'],capture_output=True,text=True)
    if probe.returncode==0:
     description=json.loads(probe.stdout)
     meta=description.get('custom_fields',description.get('metadata',{}))
     if meta.get('ingest-complete')=='true' and meta.get('source-url')==url:
      print('SKIP verified completed object '+dest,flush=True);return None
    ok=False
    for attempt in range(1,4):
     temp=f'gs://{a.bucket}/_ingest_tmp/{uuid.uuid4().hex}/{name}'
     proc=None
     try:
      h=hashlib.sha256();n=0;started=time.time();last=0;expected=None;etag=None
      proc=subprocess.Popen(['gcloud','storage','cp','-',temp,'--quiet'],stdin=subprocess.PIPE)
      while expected is None or n<expected:
       end=n+16*1024*1024-1
       if expected is not None:end=min(end,expected-1)
       for segment_attempt in range(5):
        try:
         headers={'Accept-Encoding':'identity','Range':f'bytes={n}-{end}'}
         if etag:headers['If-Match']=etag
         with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=120) as response:
          cr=response.headers.get('Content-Range','')
          if response.status!=206 or not cr.startswith(f'bytes {n}-'):
           raise RuntimeError('Source did not honor exact range: '+cr)
          bounds,total=cr[6:].split('/');lo,hi=map(int,bounds.split('-'));total=int(total)
          if lo!=n or hi> end or (expected is not None and total!=expected):
           raise RuntimeError('Source range/size changed')
          expected=total
          current_etag=response.headers.get('ETag')
          if etag and current_etag!=etag:raise RuntimeError('Source ETag changed')
          etag=current_etag
          block=response.read(hi-lo+2)
          if len(block)!=hi-lo+1:raise RuntimeError('Incomplete range response')
         break
        except Exception:
         if segment_attempt==4:raise
         time.sleep(2**segment_attempt)
       proc.stdin.write(block);h.update(block);n+=len(block)
       if n-last>=64*1024*1024 or n==expected:
        print(json.dumps({'category':item['category'],'kind':kind,'bytes_streamed':n,'expected_bytes':expected}),flush=True);last=n
      proc.stdin.close()
      if proc.wait()!=0:raise RuntimeError('GCS streaming upload failed')
      if n!=expected:raise RuntimeError(f'Incomplete HTTP transfer {n}/{expected}')
      run(['storage','objects','update',temp,'--update-custom-metadata='+f'ingest-complete=true,source-url={url},sha256={h.hexdigest()},source-bytes={n}','--quiet'])
      run(['storage','mv',temp,dest,'--quiet'])
      print(json.dumps({'status':'COMPLETE','category':item['category'],'kind':kind,'bytes':n,'sha256':h.hexdigest(),'seconds':round(time.time()-started,1),'destination':dest}),flush=True)
      ok=True;break
     except Exception as e:
      if proc and proc.poll() is None:
       proc.kill();proc.wait()
      subprocess.run(['gcloud','storage','rm',temp,'--quiet'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
      print(json.dumps({'status':'RETRY','category':item['category'],'kind':kind,'attempt':attempt,'error':str(e)}),flush=True)
    return {'category':item['category'],'kind':kind} if not ok else None

failures=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
    jobs=[pool.submit(ingest,item,kind) for item in items for kind in ('reviews','metadata')]
    for future in concurrent.futures.as_completed(jobs):
        failure=future.result()
        if failure:failures.append(failure)
print(json.dumps({'status':'FAILED' if failures else 'TRANSFER_COMPLETE','failures':failures}),flush=True)
raise SystemExit(bool(failures))
