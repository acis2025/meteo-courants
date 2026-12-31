import numpy as np
Z=np.load('/home/claude/repo/essai_ecmwf/mer.npz');M=Z['M'].astype(float);W=Z['W'].astype(float);K=1.943844
m=np.nanmean
def show(n,o,p,dir=None):
  F=o>=15; d=p-o; al=p>=15
  print(f'{n:14} err {m(abs(d)):.2f} biais {m(d):+.2f} | fort(n={F.sum()}) err {m(abs(d[F])):.2f} biais {m(d[F]):+.2f} | detecte {100*m(al[F]):.0f}% fausses {100*m(~F[al]):.0f}%'+('' if dir is None else f' | dir {m(dir):.0f}'))
sp=lambda a,b:np.hypot(a,b)*K
def ad(u,v,x,y): c=abs(np.degrees(np.arctan2(u*y-v*x,u*x+v*y))); return c[np.hypot(x,y)*K>=7]
print('VEILLE, large + cotes'); o=sp(W[:,3],W[:,4])
for i,n in enumerate(('ICON','ECMWF','GFS')): show(n,o,W[:,5+2*i]*K)
L=M[:,4];o=sp(M[:,5],M[:,6])
for a,b in((0,48),(48,120),(120,168),(168,240)):
  k=(L>=a)&(L<b)&np.isfinite(M[:,7:13]).all(1); q=M[k];oo=o[k]; print('\nh',a,b,k.sum())
  e=sp(q[:,7],q[:,8]);g=sp(q[:,9],q[:,10]); 
  show('GFS',oo,g,ad(q[:,9],q[:,10],q[:,5],q[:,6]));show('ECMWF',oo,e,ad(q[:,7],q[:,8],q[:,5],q[:,6]));show('moyenne',oo,(e+g)/2,ad(q[:,7]+q[:,9],q[:,8]+q[:,10],q[:,5],q[:,6]));show('max>=15',oo,np.where(np.maximum(e,g)>=15,np.maximum(e,g),e)); 
  r=sp(q[:,11],q[:,12]);f=np.isfinite(r);show('EC retard24',oo[f],r[f]);show('moy retard24',oo[f],((r+g)/2)[f])
