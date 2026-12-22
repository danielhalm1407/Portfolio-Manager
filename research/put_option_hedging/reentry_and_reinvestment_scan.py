"""EXPLORATORY: does buying back sooner, or reinvesting sale proceeds, improve the put hedge?

0.90x strike, 8% trigger, 237 one-year windows from fresh_grid's own monthly starts. Three versions
of each re-entry rule: cash held (h_), proceeds put into SPY on the day of sale (now_), and in
thirds 21, 42 and 63 trading days later (stage_). About 45 seconds on four cores.

READ BEFORE TRUSTING IT. The reinvestment lines are an OVERLAY: gross proceeds are added to SPY
after the run, while premium is still paid from a cash balance that may go negative at no interest.
Over one year that is a small amount of leverage. Over 2006-2026 it is large, so those
full-history now_ and stage_ figures are NOT usable. See .paul/HANDOFF-2026-12-22-put-hedge-v2.md.

    PYTHONPATH=src:. python research/put_option_hedging/reentry_and_reinvestment_scan.py out.csv
"""
import sys,numpy as np,pandas as pd
from concurrent.futures import ProcessPoolExecutor
import pipelines.put_hedging_report as p, pipelines.option_grid_sweep as sweep
V={'base IV<=.18':(.18,126),'IV<=.20':(.20,126),'IV<=.22':(.22,126),'IV<=.25':(.25,126),'IV<=.30':(.30,126),'any IV':(9.,126),'.18 max 63d':(.18,63),'.18 max 21d':(.18,21)}
def dd(e): return float((1-e/e.cummax()).max())
def job(a):
    n,s,e=a; spot,iv=p._spy_window(); sg=spot.loc[s:e]
    r=sweep.run_config(floor=.9,monetise_drawdown=.08,spot=sg,iv=iv.loc[s:e],reentry_iv=V[n][0],max_flat_bars=V[n][1],quiet=True)
    q=r['series']; eq=q['equity'].astype(float); S=q['spot'].astype(float); b=r['blotter']; b=b[b.symbol!='SPY']
    sold=b[(b.side<0)&(b.price>0)]
    # keep only early sales: the bar's state turns FLAT on or right after the sale
    st=q['state'].astype(str); idx=list(q.index)
    early=[(t,-x) for t,x in zip(sold.ts,sold.notional) if 'FLAT' in ''.join(st.iloc[idx.index(t):idx.index(t)+3])]
    out={'v':n,'start':s,'flat':float((st=='FLAT').mean()),'sales':len(early),'spent':b[b.side>0].notional.sum()/S.iloc[0]}
    def add(tag,x): out[tag+'ret']=x.iloc[-1]/x.iloc[0]-1; out[tag+'dd']=dd(x)
    add('spy_',S); add('h_',eq)
    now=eq.copy(); stage=eq.copy()
    for t,c in early:
        k=idx.index(t); g=(S/S.iloc[k]-1).where(np.arange(len(S))>=k,0); now=now+c*g
        for m in (21,42,63):
            if k+m<len(S): stage=stage+c/3*((S/S.iloc[k+m]-1).where(np.arange(len(S))>=k+m,0))
    add('now_',now); add('stage_',stage); return out
if __name__=='__main__':
    n=252; jobs=[(v,*w) for v in V for w in p._starts('M',n)]
    with ProcessPoolExecutor(4) as x: d=pd.DataFrame(x.map(job,jobs,chunksize=10))
    d.to_csv(sys.argv[1],index=False)
    sc=lambda d,t:((1+d[t+'ret'])/(1+d.spy_ret))/(d[t+'dd'].clip(lower=.01)/d.spy_dd.clip(lower=.01))
    rows=[]
    for v in V:
        g=d[d.v==v]; z=g[g.sales>0]
        for t in ('h_','now_','stage_'):
            c=g.spy_ret-g[t+'ret']
            rows.append(dict(v=v,t=t,med=sc(g,t).median(),win=(sc(g,t)>1).mean(),lessdd=(g[t+'dd']<g.spy_dd).mean(),dd=g[t+'dd'].median(),dd90=g[t+'dd'].quantile(.9),cost=c.median()*100,cost_mean=c.mean()*100,cost90=c.quantile(.9)*100,flat=g.flat.mean(),flat_if_sold=z.flat.mean(),sold=(g.sales>0).mean(),spent=g.spent.mean()))
    print(pd.DataFrame(rows).round(3).to_string()); print('spy dd med',g.spy_dd.median(),g.spy_dd.quantile(.9))
    for a,b in(('2006-01-09','2026-12-04'),('2007-10','2009-03')):
        for v in V:
            o=job((v,a,b)); print(a,v,{k:round(o[k],3) for k in o if k not in('v','start')})
