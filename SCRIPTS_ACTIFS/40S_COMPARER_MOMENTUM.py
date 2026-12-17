"""Suivi prospectif de trois portefeuilles virtuels. Aucune écriture du journal officiel."""
from datetime import date, timedelta
from pathlib import Path
import json
import runpy

ROOT = Path(__file__).resolve().parents[1]
FORK = '2026-12-16'
STATE = ROOT/'DONNEES/MOMENTUM_LIBRE.json'


def allowed(log, buy, day):
    recent = [r for r in log if (day-date.fromisoformat(r['date'])).days < 30]
    return (len(recent)<3 and all(r['vente'] != buy and
            (day-date.fromisoformat(r['date'])).days >= 7 for r in recent))


def advance(state, day, decision, prices, pair, previous, valid, fee):
    if state['seance'] and day.isoformat() <= state['seance']:
        if day.isoformat() == state['seance']:
            return
        raise ValueError('Séance antérieure')
    q, log = state['quantites'], state['journal']
    pending = state['attente']
    if pending and day.isoformat() > pending['decision']:
        sell,buy = pending['paire']
        if {sell,buy} <= valid and len(q)>9 and allowed(log,buy,day):
            amount = q[sell]*prices[sell]
            net = amount*(1-fee)/(1+fee)
            added = net/prices[buy]
            q[buy] += added
            log.append(dict(date=day.isoformat(),vente=sell,achat=buy,decision=pending['decision'],
                            vendus=q.pop(sell),ajoutes=added,frais_eur=amount-net))
        state['attente']=None
        state['serie']=0
    if not pair or state['attente'] or len(q)<=9 or not set(pair)<=q.keys() or not set(pair)<=valid:
        pair=None
    n = state['serie'] if pair and state['paire']==pair and state['seance']==previous else 0
    state.update(seance=day.isoformat(),paire=pair,serie=min(n+1,3) if pair else 0)
    if pair and state['serie']==3 and allowed(log,pair[1],decision):
        state['attente']=dict(paire=pair,decision=decision.isoformat())


def build():
    module=runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS/40R_SYNTHESE_MOMENTUM.py'))
    data=module['build']()
    engine=runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS/40M_MOMENTUM_EXPERIENCE.py'))
    adapter=runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS/40E_EXECUTER_MOMENTUM_VIRTUEL.py'))
    rows=module['read']('EXPERIENCE_MOMENTUM_40')
    valid,ok=engine['arbitrage_scope'](rows)
    if not ok: raise ValueError('Seuil non atteint')
    totals=data['bilan_momentum']
    day=date.fromisoformat(totals['seance'])
    decision=date.fromisoformat(data['state']['date_execution'])
    if STATE.exists():
        state=json.loads(STATE.read_text())
    else:
        if str(day)!=FORK: raise ValueError('État libre initial absent')
        q={p['Ticker']:float(p['Quantite']) for p in data['positions'] if p['Statut']=='ACTIF'}
        state=dict(depart=FORK,seance=None,quantites=q,especes=totals['gere']['especes_eur'],
                   journal=[],historique=[],paire=None,serie=0,attente=None)
    prices={}
    for r in rows:
        k=r['Ticker']
        local=935 if totals.get('report') and k==totals['report']['ticker'] else float(r['Cours_devise'])
        currency='SEK' if k=='PLEJD.ST' else r['Devise']
        prices[k]=local/adapter['load_fx'](ROOT/'DONNEES',str(day),currency)[1]
    result=adapter['select_pair'](rows,state['quantites'])
    pair=previous=None
    if result and float(result[1]['Momentum_1m_pct'])-float(result[0]['Momentum_1m_pct'])>=15:
        pair=[r['Ticker'] for r in result]
        previous=str(engine['sessions'](pair[0],day-timedelta(days=20),day-timedelta(days=1))[-1])
    if data['state']['frais_vente_pct']!=2.5 or data['state']['frais_achat_pct']!=2.5:
        raise ValueError('Frais à rapprocher')
    advance(state,day,decision,prices,pair,previous,{r['Ticker'] for r in valid},0.025)
    c=round(sum(n*prices[k] for k,n in state['quantites'].items())+state['especes'],2)
    values=[totals['temoin']['total_eur'],totals['gere']['total_eur'],c]
    history=state['historique']
    item=dict(date=str(day),soldes=values,provisoire=totals['provisoire'])
    if history and history[-1]['date']==str(day):
        if history[-1]!=item: raise ValueError('Révision de séance à contrôler')
    else:
        history.append(item)
    comparison=[]
    for i,name in enumerate(['Témoin statique','Momentum hebdomadaire','Momentum libre régulé']):
        peak=0
        dd=0
        for obs in history:
            v=obs['soldes'][i]
            peak=max(v,peak)
            dd=min(dd,100*(v/peak-1))
        count=[0,sum(r['Type_operation']=='SORTIE' and r['Date_execution']>FORK for r in data['journal']),len(state['journal'])][i]
        comparison.append(dict(nom=name,solde=values[i],performance=100*(values[i]/history[0]['soldes'][i]-1),drawdown=dd,rotations=count))
    data['comparatif']=dict(depart=FORK,lignes=comparison,serie=state['serie'],paire=state['paire'],attente=state['attente'])
    data['valuation']+=f" Comparatif depuis le 16/12/2026 · Libre régulé {c:.2f} € · {state['serie']}/3 confirmations · {len(state['journal'])} rotation(s) libre(s)."
    holdings = [
        {r['Ticker_cotation']:float(r['Quantite_T0']) for r in module['read']('COHORTE_MICRO_CAPS_T0')},
        {r['Ticker']:float(r['Quantite']) for r in data['positions'] if r['Statut']=='ACTIF'},
        state['quantites']]
    for line,qty,cash in zip(comparison,holdings,[0,totals['gere']['especes_eur'],state['especes']]):
        if round(sum(prices[k]*q for k,q in qty.items())+cash,2)!=line['solde']:
            raise ValueError('Solde divergent du détail')
        line['especes']=cash
        line['positions']=[dict(ticker=k,quantite=q,eur=round(prices[k]*q,2)) for k,q in sorted(qty.items())]
    return data,state


if __name__=='__main__':
    data,state=build()
    for path,obj in [('synthese-privee.json',data),('libre-suivant.json',state)]:
        (ROOT/path).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False))
