"""Educational L2 indexes, not production implementations."""
import heapq
import math
import numpy as np
from sklearn.cluster import KMeans


def l2(a,b):
    return np.maximum((a*a).sum(1)[:,None]+(b*b).sum(1)[None,:]-2*a@b.T,0)


def topk(scores,ids,k):
    ids=np.asarray(ids,dtype=np.int64)
    return ids[np.lexsort((ids,scores))[:k]]


def exact(x,q,k):
    return topk(l2(q[None],x)[0],np.arange(len(x)),k)


def recall(gt,pred):
    return float(np.mean([len(set(g)&set(p))/len(g) for g,p in zip(gt,pred)]))


def kmeans(x,k,seed=0):
    return KMeans(n_clusters=k,n_init=1,max_iter=20,random_state=seed).fit(x).cluster_centers_.astype('float32')


class IVF:
    def __init__(self,x,train,nlist):
        self.x=x; self.centers=kmeans(train,nlist)
        self.assignment=l2(x,self.centers).argmin(1)
        self.lists=[np.flatnonzero(self.assignment==i) for i in range(nlist)]

    def probes(self,q,p):
        return topk(l2(q[None],self.centers)[0],np.arange(len(self.centers)),p)

    def search(self,q,k,p):
        ids=np.concatenate([self.lists[i] for i in self.probes(q,p)])
        return topk(l2(q[None],self.x[ids])[0],ids,k)


class PQ:
    def __init__(self,train,m,bits=4):
        assert train.shape[1]%m==0 and 1<=bits<=8
        self.m=m; self.ds=train.shape[1]//m; self.bits=bits
        self.books=np.stack([kmeans(train[:,j*self.ds:(j+1)*self.ds],2**bits,j) for j in range(m)])

    def encode(self,x):
        return np.stack([l2(x[:,j*self.ds:(j+1)*self.ds],self.books[j]).argmin(1) for j in range(self.m)],axis=1).astype('uint8')

    def decode(self,codes):
        return np.concatenate([self.books[j,codes[:,j]] for j in range(self.m)],axis=1)

    def adc(self,q,codes):
        table=((self.books-q.reshape(self.m,1,self.ds))**2).sum(2)
        return table[np.arange(self.m)[None,:],codes].sum(1)


class IVFPQ(IVF):
    def __init__(self,x,train,nlist,m,bits=4):
        super().__init__(x,train,nlist)
        a=l2(train,self.centers).argmin(1)
        self.pq=PQ(train-self.centers[a],m,bits)
        self.codes=self.pq.encode(x-self.centers[self.assignment])

    def search(self,q,k,p,rerank=0):
        probes=self.probes(q,p)
        ids=np.concatenate([self.lists[i] for i in probes])
        scores=np.concatenate([self.pq.adc(q-self.centers[i],self.codes[self.lists[i]]) for i in probes])
        chosen=topk(scores,ids,max(k,rerank))
        return topk(l2(q[None],self.x[chosen])[0],chosen,k) if rerank else chosen


class HNSW:
    """Simplified HNSW, with diversity heuristic and bounded heap search."""
    def __init__(self,x,M=12,efc=50,seed=7):
        self.x=x; self.M=M; self.efc=efc
        self.rng=np.random.default_rng(seed); self.layers=[]; self.entry=None
        for i in range(len(x)): self.add(i)

    def dist(self,q,i):
        v=q-self.x[i]; return float(v@v)

    def search_layer(self,q,ep,ef,l):
        g=self.layers[l]; seen=set(ep)
        c=[(self.dist(q,i),i) for i in ep]; heapq.heapify(c)
        w=[(-d,-i) for d,i in c]; heapq.heapify(w)
        while c:
            d,u=heapq.heappop(c)
            if len(w)>=ef and (d,u)>(-w[0][0],-w[0][1]): break
            for v in g[u]:
                if v in seen: continue
                seen.add(v); dv=self.dist(q,v)
                if len(w)<ef or (dv,v)<(-w[0][0],-w[0][1]):
                    heapq.heappush(c,(dv,v)); heapq.heappush(w,(-dv,-v))
                    if len(w)>ef: heapq.heappop(w)
        return [i for d,i in sorted((-d,-i) for d,i in w)]

    def select(self,q,ids,cap):
        chosen=[]; rejected=[]
        for i in sorted(set(ids),key=lambda i:(self.dist(q,i),i)):
            di=self.dist(q,i)
            if all(self.dist(self.x[i],j)>=di for j in chosen):
                chosen.append(i)
                if len(chosen)==cap: return chosen
            else: rejected.append(i)
        return (chosen+rejected)[:cap]

    def add(self,i):
        level=int(-math.log(max(float(self.rng.random()),1e-15))/math.log(self.M))
        old=len(self.layers)-1
        while len(self.layers)<=level: self.layers.append({})
        for l in range(level+1): self.layers[l][i]=[]
        if self.entry is None: self.entry=i; return
        ep=[self.entry]; q=self.x[i]
        for l in range(old,level,-1): ep=self.search_layer(q,ep,1,l)
        for l in range(min(old,level),-1,-1):
            g=self.layers[l]; found=self.search_layer(q,ep,self.efc,l)
            g[i]=self.select(q,found,self.M)
            for v in g[i]: g[v]=self.select(self.x[v],g[v]+[i],2*self.M if l==0 else self.M)
            ep=found[:1]
        if level>old: self.entry=i

    def search(self,q,k,ef):
        ep=[self.entry]
        for l in range(len(self.layers)-1,0,-1): ep=self.search_layer(q,ep,1,l)
        return np.array(self.search_layer(q,ep,max(ef,k),0)[:k],dtype='int64')
