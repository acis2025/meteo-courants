import re
src=open('d.py').read(); pre=src.split("def lire")[0]; exec(pre)
A2=src[src.index("la=np"):src.index("a=lire")]; exec(A2)
def sh(n,o,x):
    print('  %-22s ecart %.2f biais %+.2f dans5 %.0f%% >=15annonces %.0f%% fausses %.0f%% port %.1f%% rate %.1f%%'%(n,abs(x-o).mean(),(x-o).mean(),100*(abs(x-o)<=5).mean(),100*(x[o>=15]>=15).mean(),100*(o[x>=15]<15).mean(),100*(o[x>=15]<12).mean(),100*(x[o>=20]<15).mean()))
def ci(d,j):
    J=np.unique(j);S=np.array([[d[j==k].sum(),(j==k).sum()] for k in J]);r=np.random.default_rng(1)
    return np.percentile([(lambda s:s[:,0].sum()/s[:,1].sum())(S[r.integers(0,len(J),len(J))]) for _ in range(2000)],[2.5,97.5]).round(2)
Z=np.load('/home/claude/wt2i/essai_icon2i/previsions.npz');X=Z['X'].astype(float);LA,LO=Z['LA'],Z['LO']
D=np.array([dist(a,b) for a,b in zip(LA,LO)]);p=X[:,1].astype(int)
sp=lambda m,d:X[:,5+6*m+2*(d-1)]*K
ob=np.hypot(X[:,3],X[:,4])*K; od=np.degrees(np.arctan2(-X[:,3],-X[:,4]))%360
zones={'mer>=10km, 34,5-39N':D[p]>=10,'Tunisie-Italie':(D[p]>=10)&(LA[p]>=35.5)&(LA[p]<=38.3)&(LO[p]>=8)&(LO[p]<=13),'large >37km':D[p]>=37,'10-37km':(D[p]>=10)&(D[p]<37)}
for z,m in zones.items():
  for d in(1,2,3):
    F=[sp(i,d) for i in range(4)]; n2=d<3
    k=m&np.isfinite(F[1]+F[2]+F[3])&(np.isfinite(F[0]) if n2 else True); o=ob[k];I2,I,E,G=(f[k] for f in F);j=X[k,2]//24
    print('==',z,'J+%d'%d,k.sum(),'mesures>=20:',(o>=20).sum()); act=(I+E)/2
    L={'GFS':G,'ICON-EU':I,'ECMWF':E,'ACTUEL moy ICON/EC':act}
    if n2: L.update({'ICON-2I seul':I2,'moy 2I/EC':(I2+E)/2,'moy 2I/ICON/EC':(I2+I+E)/3})
    L['moy ICON/EC/GFS']=(I+E+G)/3
    for n,x in L.items(): sh(n,o,x); 
    for n in('ICON-2I seul','moy 2I/EC','moy 2I/ICON/EC'):
        if n in L: print('   IC vs actuel',n,ci(abs(L[n]-o)-abs(act-o),j))
    if d<4:
        dd=lambda m:np.abs((X[k,6+6*m+2*(d-1)]-od[k]+180)%360-180)[o>=10]
        print('   direction mediane', {n:round(float(np.median(dd(i))),1) for i,n in enumerate(('2I','EU','EC','GFS')) if n2 or i})
