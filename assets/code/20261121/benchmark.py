import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[key]='1'
import csv,json,platform,time
from pathlib import Path
import numpy as np, sklearn
from ann import exact,recall,IVF,PQ,IVFPQ,HNSW,topk
ROOT=Path(__file__).resolve().parent.parent
rng=np.random.default_rng(42)
n,d,nq,nt,k=2500,32,100,4000,10
centers=rng.normal(0,2,(24,d)).astype('float32')
def sample(size): return (centers[rng.integers(0,24,size)]+rng.normal(0,1.4,(size,d))).astype('float32')
train,x,queries=sample(nt),sample(n),sample(nq)
gt=[exact(x,q,k) for q in queries]; rows=[]
def measure(name,param,fn,build,bytes_per):
    for q in queries[:10]: fn(q)
    times=[]; preds=[]
    for q in queries:
        t=time.perf_counter_ns(); ids=fn(q); times.append((time.perf_counter_ns()-t)/1e6); preds.append(ids)
    rows.append(dict(index=name,param=param,recall=recall(gt,preds),p50_ms=float(np.percentile(times,50)),p95_ms=float(np.percentile(times,95)),p99_ms=float(np.percentile(times,99)),qps=1000/float(np.mean(times)),build_s=build,logical_bytes_per_vector=bytes_per))
def build(fn):
    t=time.perf_counter(); obj=fn(); return obj,time.perf_counter()-t
measure('Flat','exact',lambda q:exact(x,q,k),0,4*d)
ivf,t=build(lambda:IVF(x,train,32))
for p in [1,2,4,8,16,32]: measure('IVF-Flat',str(p),lambda q,p=p:ivf.search(q,k,p),t,4*d+8)
assert all(np.array_equal(ivf.search(q,k,32),g) for q,g in zip(queries,gt))
for m in [4,8,16]:
    start=time.perf_counter(); pq=PQ(train,m,4); codes=pq.encode(x); t=time.perf_counter()-start
    measure('PQ',str(m),lambda q:topk(pq.adc(q,codes),np.arange(n),k),t,(m*4+7)//8)
    assert np.allclose(pq.adc(queries[0],codes),((pq.decode(codes)-queries[0])**2).sum(1),rtol=1e-5,atol=1e-4)
ipq,t=build(lambda:IVFPQ(x,train,32,8,4))
for p in [1,2,4,8,16,32]:
    for r in [0,40]: measure('IVF-PQ'+('-R' if r else ''),str(p),lambda q,p=p,r=r:ipq.search(q,k,p,r),t,12+(4*d if r else 0))
h,t=build(lambda:HNSW(x,8,40)); edges=sum(len(ns) for g in h.layers for ns in g.values())
for ef in [10,20,40,80,160]: measure('HNSW',str(ef),lambda q,ef=ef:h.search(q,k,ef),t,4*d+4*edges/n)
with (ROOT/'results/benchmark.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
meta=dict(seed=42,n=n,d=d,nq=nq,nt=nt,k=k,distribution='24-component Gaussian mixture',python=platform.python_version(),numpy=np.__version__,sklearn=sklearn.__version__,platform=platform.platform(),threads=1,notes='Single run; warmup 10; logical bytes not RSS; Python teaching implementation.')
try: meta['cpu']=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name'))
except Exception: pass
(ROOT/'results/environment.json').write_text(json.dumps(meta,indent=2))
print('rows:',len(rows))
