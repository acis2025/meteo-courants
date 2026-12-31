src=open('/tmp/b.py').read().split("for nom,sel in")[0]; exec(src)
for nom,sel in (('0-10',lambda q:D[q[:,1].astype(int)]<=10),('0-10 ASCAT seul, 5-10',lambda q:(D[q[:,1].astype(int)]<=10)&(D[q[:,1].astype(int)]>=5)&(q[:,0]>=R_i0)&(q[:,0]<=R_i1)),('0-10 Gabes-Sfax',lambda q:(D[q[:,1].astype(int)]<=10)&(LA[q[:,1].astype(int)]<35.3))):
  R_i0,R_i1=8,11
  if 'ASCAT' in nom: print(sorted(set(W[:,0])),{i:int((W[:,0]==i).sum()) for i in set(W[:,0])})
  w=W[sel(W)]; w=w[np.isfinite(w).all(1)]; o=sp(w[:,3],w[:,4]); I,E,G=[sp(w[:,7+4*i],w[:,8+4*i]) for i in range(3)]; In=sp(w[:,5],w[:,6]); Gn=sp(w[:,13],w[:,14]);j=w[:,2]//24
  print('\n==',nom,'VEILLE',len(w)); C={'ICON (actuel)':I,'ICON natif':In,'GFS':G,'moy ICON GFS':(I+G)/2,'max ICON GFS':np.maximum(I,G),'max I,G si>=15':np.where(np.maximum(I,G)>=15,np.maximum(I,G),I),'max natifs I,G':np.maximum(In,Gn),'max ICON EC':np.maximum(I,E),'max 3':np.maximum(np.maximum(I,E),G),'moy 3':(I+E+G)/3}
  for n,x in C.items():
    show(n,o,x); 
    if n!='ICON (actuel)': print('      IC95 - ICON',ci(abs(x-o),abs(I-o),j))
  q0=M[sel(M)]; q0=q0[np.isfinite(q0).all(1)]
  for a,b in((120,168),(168,240)):
    q=q0[(q0[:,4]>=a)&(q0[:,4]<b)];o=sp(q[:,5],q[:,6]);u=lambda i:sp(q[:,i],q[:,i+1]);e,g,r=u(9),u(13),u(17);j=q[:,3];print(' h',a,b,len(q))
    for n,x in {'GFS':g,'moyenne':(e+g)/2,'max':np.maximum(e,g),'max>=15':np.where(np.maximum(e,g)>=15,np.maximum(e,g),e),'max retard24':np.maximum(r,g),'moy si<15 max':np.where(np.maximum(e,g)>=15,np.maximum(e,g),(e+g)/2),'idem retard24':np.where(np.maximum(r,g)>=15,np.maximum(r,g),(r+g)/2)}.items():
      show(n,o,x); F20=o>=20; print('      IC95 - GFS',ci(abs(x-o),abs(g-o),j),'biais>=20:',round(m((x-o)[F20]),1),'detecte20',round(100*m(x[F20]>=20)),' moities',[round(m(abs(x-o)[f]),2) for f in (j>=18,j<18)])
