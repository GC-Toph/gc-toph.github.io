"""Optional Faiss example. Requires faiss-cpu. Not executed in authoring environment."""
import faiss
import numpy as np
faiss.omp_set_num_threads(1)
rng=np.random.default_rng(42)
d,k=32,10
train=rng.normal(size=(10000,d)).astype('float32')
x=rng.normal(size=(5000,d)).astype('float32')
q=rng.normal(size=(100,d)).astype('float32')
flat=faiss.IndexFlatL2(d); flat.add(x); _,truth=flat.search(q,k)
hnsw=faiss.IndexHNSWFlat(d,16); hnsw.hnsw.efConstruction=80; hnsw.add(x); hnsw.hnsw.efSearch=64
ivf=faiss.IndexIVFFlat(faiss.IndexFlatL2(d),d,64); ivf.train(train); ivf.add(x); ivf.nprobe=8
pq=faiss.IndexIVFPQ(faiss.IndexFlatL2(d),d,64,8,4); pq.train(train); pq.add(x); pq.nprobe=8
for name,index in [('HNSW',hnsw),('IVF-Flat',ivf),('IVF-PQ',pq)]:
    _,pred=index.search(q,k)
    print(name, np.mean([len(set(g)&(set(p)-{-1}))/k for g,p in zip(truth,pred)]))
