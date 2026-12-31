import numpy as np
from global_land_mask import globe
src=open('/tmp/b.py').read().split("R=json.load")[0]; exec(src)
def cib(a,b,j):
  J=np.unique(j); S=np.array([[np.sum((a-b)[j==x]),np.sum(j==x)] for x in J]); r=np.random.default_rng(1); q=[(lambda s:s[:,0].sum()/s[:,1].sum())(S[r.integers(0,len(J),len(J))]) for _ in range(1000)]; return np.round(np.percentile(q,[2.5,97.5]),2)
def rap(nom,wo,I,E,G,wj,qo,L,e,g,r,qj):
  print('\n=====',nom,'VEILLE',len(wo))
  for n,x in {'ICON actuel':I,'GFS':G,'moy ICON GFS':(I+G)/2,'max ICON GFS':np.maximum(I,G),'moy ICON EC':(I+E)/2,'max ICON EC':np.maximum(I,E),'max 3':np.maximum(np.maximum(I,E),G)}.items():
    show(n,wo,x); print('        IC95 vs ICON',cib(abs(x-wo),abs(I-wo),wj))
  for a,b in((120,168),(168,240)):
    k=(L>=a)&(L<b);o=qo[k];ee,gg,rr,j=e[k],g[k],r[k],qj[k];print(' h',a,b,k.sum())
    for n,x in {'GFS actuel':gg,'EC':ee,'moyenne':(ee+gg)/2,'max EC GFS':np.maximum(ee,gg),'moy retard24':(rr+gg)/2,'max retard24':np.maximum(rr,gg)}.items():
      show(n,o,x); print('        IC95 vs GFS',cib(abs(x-o),abs(gg-o),j),'moities',[round(float(m(abs(x-o)[f])),2) for f in(j>=18,j<18)])
D=Z['DIST']*1.852
for nom,lo,hi in(('10-18,5 km',10,18.52),('18,5-37 km',18.52,38),('10-37 km',10,38)):
  f=lambda q:(D[q[:,1].astype(int)]>=lo)&(D[q[:,1].astype(int)]<hi)
  w=W[f(W)];w=w[np.isfinite(w).all(1)];q=M[f(M)];q=q[np.isfinite(q).all(1)]
  rap(nom,sp(w[:,3],w[:,4]),*[sp(w[:,7+4*i],w[:,8+4*i]) for i in range(3)],w[:,2]//24,sp(q[:,5],q[:,6]),q[:,4],*[sp(q[:,i],q[:,i+1]) for i in(9,13,17)],q[:,3])
Z=np.load('/home/claude/mer.npz');M=Z['M'].astype(float);W=Z['W'].astype(float)
la=np.arange(30.3,39.7,.01);lo_=np.arange(6.2,14.8,.01);A,B=np.meshgrid(la,lo_,indexing='ij');L=globe.is_land(A,B);c=np.argwhere(L);ca,co=la[c[:,0]],lo_[c[:,1]]
D=np.array([np.min(np.hypot((ca-a)*111.2,(co-b)*111.2*np.cos(np.radians(a)))) if not globe.is_land(a,b) else 0 for a,b in zip(Z['LA'],Z['LO'])])
for nom,x in(('MER >=10 km, toute zone',10),('LARGE >37 km',37.04)):
  f=lambda q:D[q[:,1].astype(int)]>=x
  w=W[f(W)];q=M[f(M)];q=q[np.isfinite(q).all(1)];print('points',len(np.unique(w[:,1])))
  rap(nom,sp(w[:,3],w[:,4]),*[w[:,5+2*i]*K for i in range(3)],w[:,2]//24,sp(q[:,5],q[:,6]),q[:,4],*[sp(q[:,i],q[:,i+1]) for i in(7,9,11)],q[:,3])
