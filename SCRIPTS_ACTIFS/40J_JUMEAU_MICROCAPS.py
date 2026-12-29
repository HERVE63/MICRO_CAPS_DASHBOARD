#!/usr/bin/env python3
"""Registre indépendant du jumeau Micro Caps. Aucun accès réseau ou écriture implicite."""
import argparse
from copy import deepcopy
from datetime import date
import json
from math import isfinite
from pathlib import Path

FEES = 2.5
MIN_COVERAGE = 35
MAX_PARTICIPATION = 0.01
MAX_SPREAD_PCT = 2.0
RULE = 'MC-JUMEAU-1'


def number(val, positive=False):
    if isinstance(val, bool) or not isinstance(val, (float, int)) or not isfinite(val) or val < 0 or (positive and val == 0):
        raise ValueError('Valeur négative, nulle ou non numérique selon le champ')
    return val


def close_date(s):
    if not isinstance(s, str) or date.fromisoformat(s).isoformat() != s:
        raise ValueError('Séance au format AAAA-MM-JJ requise')
    return s


def evaluate(state, snapshot, decision=None):
    """Prend un instantané privé validé en amont et rend un nouvel état publiable.

    Les identifiants de preuve, cours exacts et autres données brutes ne sont jamais
    copiés dans la sortie. Un duel proposé à S ne peut être simulé qu'à S+1 ou plus.
    """
    s = deepcopy(state)
    day = close_date(snapshot['seance'])
    if day <= close_date(s['seance']):
        raise ValueError('Séance déjà traitée ou antérieure : aucune réécriture')
    if s['strategie'] != RULE or (s['frais_vente_pct'], s['frais_achat_pct']) != (FEES, FEES):
        raise ValueError('Barème ou stratégie non reconnus')
    member = set(s['univers'])
    if len(member) != 40:
        raise ValueError('Référentiel Micro Caps incomplet')
    marks = snapshot['cotations']
    good, mark_dates = {}, {}
    for ticker, row in marks.items():
        if ticker not in member:
            continue
        local = row.get('seance')
        if row.get('source') != 'ZONEBOURSE_PREMIUM' or not local or local != (row.get('seance_attendue') or day) or close_date(local)>day or not row.get('preuve') or row.get('cloture_validee') is not True:
            continue
        good[ticker] = number(row['cours_eur'], positive=True)
        mark_dates[ticker] = local
    # La base historique n'est jamais déplacée au premier 40/40 : l'origine reste le clone B.
    first = next(iter(s['historique']), None)
    if first is None:
        raise ValueError('Instantané de départ absent : aucune nouvelle base calculée')
    s.setdefault('capital_base_eur', number(first['solde_eur'], positive=True))
    s.setdefault('reference_base_eur', number(first['reference_eur'], positive=True))
    s.setdefault('base_provisoire', first['provisoire'])
    eligible = {ticker for ticker in good if marks[ticker].get('signal_valide') is True}
    s['valides'] = len(eligible)
    s['valorisees_fraiches'] = len(good)
    s['seance'] = day
    s['provisoire'] = len(good) != 40 or snapshot['reference_verifiee'] is not True
    s['reference_eur'] = round(number(snapshot['reference_eur'], positive=True), 2)
    s['source'] = 'Clôtures Zonebourse Premium · valorisation indépendante'
    s.setdefault('spread_cumule_eur', 0)
    byticker = {p['ticker']:p for p in s['positions']}
    if len(byticker) != len(s['positions']) or not set(byticker)<=member:
        raise ValueError('Portefeuille hors périmètre')
    if any(number(p['quantite'], positive=True) <= 0 for p in byticker.values()):
        raise ValueError('Quantité invalide')
    s['liquidites_eur'] = number(s['liquidites_eur'])
    # Les distributions, divisions et droits déjà résolus sont à intégrer au dossier
    # de la séance avant tout mouvement. Ce premier prototype n'invente aucune créance.
    unknown = set(snapshot['operations_titres_non_rapprochees'])
    if unknown & set(byticker):
        s['provisoire'] = True
    pending = s['attente']
    if pending:
        sell, buy = pending['paire']
        execution_date = mark_dates.get(sell)
        same_local = execution_date is not None and execution_date == mark_dates.get(buy)
        wait_for_close = same_local and {sell,buy}<=eligible and execution_date<=pending['seance']
        blocked = (not same_local or execution_date<=pending['seance'] or len(eligible)<MIN_COVERAGE or day<=pending['seance'] or
                   sell not in byticker or not {sell,buy}<=eligible or bool({sell,buy}&unknown))
        for ticker in (sell,buy):
            row = marks.get(ticker,{})
            if row.get('spread_pct') is None or row.get('mediane_eur_20j') is None or row.get('controle_operation_titre') is not True:
                blocked = True
            elif number(row['spread_pct']) > MAX_SPREAD_PCT or not number(row['mediane_eur_20j']):
                blocked = True
        if not blocked:
            gross = byticker[sell]['quantite']*good[sell]
            if any(gross > marks[t]['mediane_eur_20j']*MAX_PARTICIPATION for t in (sell,buy)):
                blocked = True
        if wait_for_close:
            pass  # La place était fermée : conserver la décision jusqu'à une nouvelle clôture.
        elif blocked:
            s['revues'].append(dict(seance=day,statut='SIMULATION ANNULÉE',paire=pending['paire'],
                                    note='Clôtures, opération sur titre, spread ou liquidité non validés à la séance d’exécution.'))
        else:
            sell_spread = gross*(marks[sell]['spread_pct']/200)
            net_sale = gross-sell_spread
            sell_fee = net_sale*FEES/100
            buy_notional = (net_sale-sell_fee)/(1+FEES/100)
            buy_fee = buy_notional*FEES/100
            purchase = good[buy]*(1+marks[buy]['spread_pct']/200)
            added = buy_notional/purchase
            spread = sell_spread + (purchase-good[buy])*added
            fees = sell_fee+buy_fee
            byticker.pop(sell)
            dst = byticker.setdefault(buy,dict(ticker=buy,societe=buy,quantite=0))
            dst['quantite'] += added
            s['frais_cumules_eur'] += fees
            s['spread_cumule_eur'] += spread
            s['journal'].append(dict(seance=execution_date,seance_decision=pending['seance'],vente=sell,
                                     achat=buy,quantite_achetee=added,frais_eur=round(fees,2),spread_eur=round(spread,2)))
        if not wait_for_close:
            s['attente'] = None
    for ticker, p in byticker.items():
        p['actuel'] = ticker in good and ticker not in unknown
        if p['actuel']:
            p['valeur_eur'] = round(p['quantite']*good[ticker],2)
            p['date_cours'] = mark_dates[ticker]
        elif 'valeur_eur' not in p:
            raise ValueError('Cours non vérifié pour une nouvelle ligne')
    s['positions'] = [byticker[ticker] for ticker in sorted(byticker)]
    s['solde_eur'] = round(sum(p['quantite']*good[p['ticker']] if p['actuel'] else p['valeur_eur'] for p in s['positions'])+s['liquidites_eur'],2)
    if not s['provisoire'] and not s.get('premiere_seance_complete'):
        s['premiere_seance_complete'] = day
    s['performance_provisoire'] = bool(s['base_provisoire'] or s['provisoire'])
    s['base100'] = 100*s['solde_eur']/s['capital_base_eur']
    s['reference_base100'] = 100*s['reference_eur']/s['reference_base_eur']
    series = [r['base100'] for r in s['historique'] if r['base100'] is not None]
    if s['base100'] is not None:
        series.append(s['base100'])
    peak, repli = 0, 0
    for item in series:
        peak = max(peak,item)
        repli = min(repli,100*(item/peak-1))
    s['repli_pct'] = repli if len(series)>1 else None
    s['repli_provisoire'] = bool(s['performance_provisoire'] or any(r.get('performance_provisoire',r['provisoire']) for r in s['historique']))
    s['historique'].append({k:s[k] for k in ('seance','solde_eur','reference_eur','provisoire','valides','base100','reference_base100','performance_provisoire')})
    if decision:
        pair = decision['paire']
        if not isinstance(pair, list) or len(pair)!=2 or pair[0]==pair[1] or pair[0] not in byticker or not set(pair)<=member:
            raise ValueError('Duel hors périmètre')
        fields = ('momentum_confirme','qualite_cash_justifiee','valorisation_justifiee','operation_titre_rapprochee','liquidite_confirmee')
        ok = (len(eligible)>=MIN_COVERAGE and set(pair)<=eligible and mark_dates.get(pair[0])==mark_dates.get(pair[1]) and not (set(pair)&unknown)
              and all(decision.get(k) is True for k in fields) and bool(decision.get('preuve_privee')))
        status = 'DIFFÉRÉ · AUCUN ARBITRAGE'
        if ok and s['attente'] is None:
            status = 'SIMULATION À LA PROCHAINE CLÔTURE VALIDÉE'
            s['attente'] = dict(seance=day,paire=pair)
        s['revues'].append(dict(seance=day,statut=status,paire=pair,note=decision['resume_public']))
    return s


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('etat',type=Path)
    parser.add_argument('instantane_prive',type=Path)
    parser.add_argument('--decision',type=Path)
    args = parser.parse_args()
    rd = lambda p:json.loads(p.read_text(encoding='utf-8'))
    print(json.dumps(evaluate(rd(args.etat),rd(args.instantane_prive),rd(args.decision) if args.decision else None),
                     ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
