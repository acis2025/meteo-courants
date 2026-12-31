import numpy as np, json, random
exec(open('/tmp/a.py').read().split("print('VEILLE")[0].replace('mer.npz','cotes.npz'))
R=json.load(open('/home/claude/repo/essai_ecmwf/cotes.json'));print({k:v for k,v in R.items() if k in('mesures','points','noeuds','erreurs','openmeteo_erreurs','mesures_par_satellite','duree_s')})
D=Z['DIST'];LA=Z['LA']
def ci(a,b,j):  # difference d'erreur par jour, IC95
  J=np.unique(j); S=np.array([[np.sum((a-b)[j==x]),np.sum(j==x)] for x in J]); r=np.random.default_rng(1); q=[(lambda s:s[:,0].sum()/s[:,1].sum())(S[r.integers(0,len(J),len(J))]) for _ in range(1000)]; return np.round(np.percentile(q,[2.5,97.5]),2)
for nom,sel in (('0-10 MILLES',lambda p:D[p]<=10),('10-20 milles',lambda p:D[p]>10),('0-10 GABES-SFAX (lat<35.3)',lambda p:(D[p]<=10)&(LA[p]<35.3)),('0-10 NORD-SAHEL',lambda p:(D[p]<=10)&(LA[p]>=35.3))):
  print('\n=====',nom)
  w=W[sel(W[:,1].astype(int))]; w=w[np.isfinite(w).all(1)]; o=sp(w[:,3],w[:,4]); print('veille n',len(w),'points',len(np.unique(w[:,1])))
  c={}
  for i,n in enumerate(('ICON','ECMWF','GFS')):
    for j,t in enumerate((' natif',' grille client')):
      c[n+t]=w[:,5+4*i+2*j:7+4*i+2*j]
  A=c['ICON grille client'];B=c['ECMWF grille client'];G=c['GFS grille client']
  for n,x in c.items(): show(n[:20],o,sp(x[:,0],x[:,1]),ad(x[:,0],x[:,1],w[:,3],w[:,4]))
  s=lambda x:sp(x[:,0],x[:,1]); mo=(s(A)+s(B))/2; show('moy ICON+EC',o,mo,ad(*(A+B).T,w[:,3],w[:,4])); show('max ICON,EC',o,np.maximum(s(A),s(B)))
  j=w[:,2]//24; print('IC95 moyICON+EC - ICON',ci(abs(mo-o),abs(s(A)-o),j),' ICON-GFS',ci(abs(s(A)-o),abs(s(G)-o),j))
  q0=M[sel(M[:,1].astype(int))]; q0=q0[np.isfinite(q0).all(1)]
  for a,b in((24,120),(120,168),(168,240)):
    q=q0[(q0[:,4]>=a)&(q0[:,4]<b)];o=sp(q[:,5],q[:,6]); print(' heures',a,b,'n',len(q))
    u=lambda i:sp(q[:,i],q[:,i+1]); e,ec,g,r=u(7),u(9),u(13),u(17); mm=(ec+g)/2; mr=(r+g)/2
    show('GFS (actuel)',o,g,ad(q[:,13],q[:,14],q[:,5],q[:,6])); show('EC natif',o,e); show('EC grille',o,ec,ad(q[:,9],q[:,10],q[:,5],q[:,6])); show('MOYENNE',o,mm,ad(q[:,9]+q[:,13],q[:,10]+q[:,14],q[:,5],q[:,6])); show('moy retard24',o,mr); show('max>=15',o,np.where(np.maximum(ec,g)>=15,np.maximum(ec,g),ec))
    print('IC95 moyenne-GFS',ci(abs(mm-o),abs(g-o),q[:,3]),' moy retard24-GFS',ci(abs(mr-o),abs(g-o),q[:,3]))
    for t,f in(('moitie 1',q[:,3]>=18),('moitie 2',q[:,3]<18)): print('  ',t,'GFS',round(m(abs(g-o)[f]),2),'EC',round(m(abs(ec-o)[f]),2),'moy',round(m(abs(mm-o)[f]),2))
