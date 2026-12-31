import json,random,datetime as dt
R=json.load(open('/home/claude/repo/essai_ecmwf/resultats_regle.json'))
print({k:v for k,v in R.items() if k.startswith('ERREUR')},R['A_lues'],R['C']['relecture_exacte'],R['C'].get('vent_max_kt'),R['C']['messages_apres'],R.get('C_part_renforcee'))
B=json.load(open('/home/claude/repo/essai_ecmwf/brut.json'));S=B['stations']
P={(m,r,h):v for m,r,h,v in B['prev']};O={(s,t):o for s,t,o,_ in B['obs']}
reg={'GFS':lambda e,g:g,'ECMWF':lambda e,g:e,'max si>=15':lambda e,g:max(e,g) if max(e,g)>=15 else e,'max si>=20':lambda e,g:max(e,g) if max(e,g)>=20 else e,
'moyenne':lambda e,g:(e+g)/2,'moy si>=15':lambda e,g:max(e,(e+g)/2) if max(e,g)>=15 else e}
m=lambda z:sum(z)/len(z) if z else float('nan')
def rows(st,lo,hi):
  for (mo,r,h),v in P.items():
    if mo!='ecmwf' or not lo<=h//24<=hi or ('gfs',r,h) not in P: continue
    t=(dt.datetime.strptime(r,'%Y%m%d%H')+dt.timedelta(hours=h)).strftime('%Y%m%d%H')
    for s in st:
      if (s,t) in O: yield r,O[(s,t)],v[S.index(s)][0],P[('gfs',r,h)][S.index(s)][0]
I=['LICD','LICG'];C=[s for s in S if s not in I]
for nom,st in(('COTES',C),('ILES',I)):
 for lo,hi in((5,6),(7,9),(5,9)):
  X=list(rows(st,lo,hi)); print('\n',nom,f'J+{lo}..{hi}',len(X),'forts15',sum(x[1]>=15 for x in X),'forts20',sum(x[1]>=20 for x in X))
  for n,f in reg.items():
   d=[(r,o,f(e,g)) for r,o,e,g in X]; F=[p-o for _,o,p in d if o>=15]
   hit=sum(o>=15 and p>=15 for _,o,p in d); al=sum(p>=15 for *_,p in d); ev=sum(o>=15 for _,o,_ in d)
   def ci(ref):
    q={}
    for (r,o,e,g),(_,_,p) in zip(X,d): q.setdefault(r,[]).append(abs(p-o)-abs(ref(e,g)-o))
    k=list(q);R=random.Random(1);z=sorted(m([x for _ in k for x in q[R.choice(k)]]) for _ in range(500));return [round(z[12],2),round(z[487],2)]
   print(f'{n:11} err {m([abs(p-o) for _,o,p in d]):.2f} biais {m([p-o for _,o,p in d]):+.2f} | fort err {m([abs(x) for x in F]):.2f} biais {m(F):+.2f} | detecte {100*hit/ev:.0f}% fausses {100*(1-hit/max(al,1)):.0f}% ({al}) vsGFS {ci(reg["GFS"])} vsEC {ci(reg["ECMWF"])}')
import math
Od={(s,t):(o,d) for s,t,o,d in B['obs']}
D={k:[] for k in('G','E','M')}
for (mo,r,h),v in P.items():
  if mo!='ecmwf' or not 5<=h//24<=9 or ('gfs',r,h) not in P: continue
  t=(dt.datetime.strptime(r,'%Y%m%d%H')+dt.timedelta(hours=h)).strftime('%Y%m%d%H')
  for i,s in enumerate(S):
    o=Od.get((s,t))
    if o and o[0]>=7 and o[1] is not None:
      e,g=v[i],P[('gfs',r,h)][i]; x=sum(a*math.sin(math.radians(b)) for a,b in(e,g)); y=sum(a*math.cos(math.radians(b)) for a,b in(e,g))
      for n,q in(('G',g[1]),('E',e[1]),('M',math.degrees(math.atan2(x,y)))): z=abs(q-o[1])%360; D[n].append(min(z,360-z))
print('direction',{k:round(m(v),1) for k,v in D.items()},len(D['G']))
