"""Prépare hors dépôt public la synthèse Momentum après le contrôle 40M."""
import csv, hashlib, json, importlib.util, math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

root = Path(__file__).resolve().parents[1]
d = root / 'DONNEES'

def read(name):
    with (d / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

# Valeur dérivée en EUR du 18/12 déjà publiée pour Plejd (98,41 € arrondis).
# Cet ancrage ne doit être utilisé que pour la marque reportée historique indiquée.
LEGACY_MARK = ('PLEJD.ST', '2026-09-30', 82.86803155189223)
PRICE_STATUSES = {'CALCULABLE_ZONEBOURSE_VERIFIE','INCOMPLET_SANS_SIGNAL'}


def prices_for_session(previous, quotes, common_date, validate, fx):
    prior_positions = {p['Ticker']:p for p in previous['positions']}
    previous_a = {p['ticker']:p for p in previous['comparatif']['lignes'][0]['positions']}
    previous_balance = previous['bilan_momentum']
    old_reports = {p['ticker']:p for p in (previous_balance.get('reports') or
                     ([previous_balance['report']] if previous_balance.get('report') else []))}
    prices, reports, mark_dates = {}, [], {}
    for ticker, row in quotes.items():
        local_date = row.get('Date_historique')
        # Une place fermée peut avoir une dernière séance distincte, mais exacte.
        # Sans date attendue explicite, l'ancien contrat (date commune) reste en vigueur.
        expected = row.get('Date_cloture_attendue') or common_date
        fresh = (bool(local_date) and local_date == expected and local_date <= common_date
                 and row.get('Statut') in PRICE_STATUSES and bool(row.get('Cours_devise')))
        if fresh:
            if not validate(ticker, row):
                raise ValueError('Preuve du cours frais divergente : '+ticker)
            eur = float(row['Cours_devise']) / fx(local_date, row['Devise'])
            mark_dates[ticker] = local_date
        else:
            p = previous_a.get(ticker, {})
            old = prior_positions.get(ticker, {})
            carried = old_reports.get(ticker, {})
            mark_date = carried.get('date') or p.get('date_cours')
            if not mark_date and old.get('Statut_momentum') in PRICE_STATUSES:
                mark_date = old.get('Date_historique')
            if not mark_date or mark_date > previous_balance['seance'] or p.get('quantite',0)<=0 or p.get('eur',0)<=0:
                raise ValueError('Aucune valeur EUR antérieure documentée pour '+ticker+' ; conserver le dernier bilan')
            eur = p['eur']/p['quantite']
            if (ticker,mark_date)==LEGACY_MARK[:2] and round(LEGACY_MARK[2]*p['quantite'],2)==p['eur']:
                eur=LEGACY_MARK[2]
            reports.append(dict(ticker=ticker,date=mark_date))
            mark_dates[ticker]=mark_date
        if not math.isfinite(eur) or eur<=0:
            raise ValueError('Valeur EUR invalide pour '+ticker)
        prices[ticker]=eur
    return prices, reports, mark_dates


def build(with_marks=False):
    spec = importlib.util.spec_from_file_location('adapter', root/'SCRIPTS_ACTIFS/40E_EXECUTER_MOMENTUM_VIRTUEL.py')
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    adapter.load('07AC_CONTROLER_T0.py').executer()
    state = json.loads((d/'ETAT_MOMENTUM_QUOTIDIEN.json').read_text())
    day = datetime.now(ZoneInfo('Europe/Paris')).date().isoformat()
    ledger = d/'JOURNAL_ARBITRAGES_GERE.csv'
    if state['date_execution'] != day or not state['arbitrage_autorise'] or adapter.sha(ledger) != state['journal_sha256']:
        raise ValueError('Contrôle 40M périmé, seuil insuffisant ou journal divergent')
    data = json.loads((root/'APPLICATION/momentum-data.json').read_text())
    ledger_rows = read('JOURNAL_ARBITRAGES_GERE')
    if len(data['journal']) < 4 or data['journal'] != ledger_rows[:len(data['journal'])]:
        raise ValueError('Journal à rapprocher')
    replay = adapter.replay(root).executer()
    adapter.load('10_EXECUTION_MENSUELLE.py').verifier_plancher(replay['nb_actives'])
    data['journal'] = ledger_rows
    reconstructed = {r['Ticker']:r for r in read('TEST_ETAT_GERE_RECONSTRUIT')}
    active = {r.Ticker:float(r.Quantite) for r in replay['positions'].itertuples() if r.Statut=='ACTIF'}
    baseline = {r['Ticker_cotation']:float(r['Quantite_T0']) for r in read('COHORTE_MICRO_CAPS_T0')}
    rows = read('EXPERIENCE_MOMENTUM_40')
    quotes = {r['Ticker']:r for r in rows}
    verified = {k for k,r in quotes.items() if r['Statut']=='CALCULABLE_ZONEBOURSE_VERIFIE' and r['Arbitrage_autorise']=='OUI'}
    if len(rows)!=40 or len(baseline)!=40 or quotes.keys()!=baseline.keys() or len(active)!=replay["nb_actives"] or not active.keys()<=baseline.keys() or len(verified)<35 or len(verified)!=state['lectures_exploitables']:
        raise ValueError('Couverture ou positions divergentes')
    dates = {quotes[k]['Date_historique'] for k in verified}
    if not dates or any(quotes[k]['Date_historique'] != quotes[k]['Date_cloture_attendue']
                        for k in verified):
        raise ValueError('Clôture locale attendue divergente')
    # La séance du bilan indique la plus récente clôture validée, non une
    # prétendue clôture universelle. Chaque ligne conserve sa date propre.
    date = max(dates)
    if data['bilan_momentum']['seance'] > date:
        raise ValueError('Bilan publié plus récent')
    def validate(k,r):
        raw = d/'ZONEBOURSE_NAVIGATEUR'/day/(k+'.json')
        return raw.is_file() and adapter.sha(raw)==r['SHA256_preuve']
    prices, reports, mark_dates = prices_for_session(data,quotes,date,validate,
        lambda day,currency:adapter.load_fx(d,day,currency)[1])
    report = reports[0] if reports else None
    def balance(holdings,cash=0):
        total = sum(prices[k]*q for k,q in holdings.items()) + cash
        return dict(total_eur=round(total,2),performance_pct=round(total/40-100,6),nombre_positions=len(holdings),especes_eur=cash),total
    managed,a = balance(active,float(replay['cash']))
    static,b = balance(baseline)
    pair = adapter.select_pair(rows,active)
    proposal = 'Plancher de 9 positions atteint' if len(active)==9 else 'Aucune rotation proposée'
    if pair:
        proposal = f"Proposition virtuelle {pair[0]['Societe']} → {pair[1]['Societe']}, non exécutée"
    if len(data['positions'])!=40 or {r['Ticker'] for r in data['positions']}!=baseline.keys():
        raise ValueError('Positions affichées divergentes')
    for pos in data['positions']:
        k = pos['Ticker']
        pos.update(reconstructed[k])
        if (pos['Statut']=='ACTIF')!=(k in active) or (k in active and abs(float(pos['Quantite'])-active[k])>1e-7):
            raise ValueError('Quantité ou statut divergent '+k)
        row = quotes[k]
        for field in pos.keys() & row.keys() - {'Statut','Societe','Devise','ID_position'}:
            if field.startswith(('Variation_', 'Momentum_', 'Date_', 'Signal', 'Rang_', 'Changement_', 'Acceleration_')) or field in ('Source','Limites','Heure_cloture_calendrier_UTC','Nature_cotation','Unite_source'):
                pos[field]=row[field]
        pos['Date_cours_valorisation']=mark_dates[k]
        pos['Statut_momentum']=row['Statut']
        pos['Arbitrage_autorise']='NON'
    state['source_dossier']='Collecte privée du '+day
    ext=data['external_state']
    ext.update(positions_actives=len(active),titulaires_valides_actifs=len(verified & active.keys()),decision='EXTERNES_NON_ACTUALISES')
    data.update(state=state,generated_at=state['asof_utc'],bilan_momentum=dict(seance=date,gere=managed,temoin=static,ecart_eur=round(a-b,2),alpha_points=round((a-b)/40,6),provisoire=bool(reports),report=report,reports=reports))
    note='Bilan provisoire, valeur EUR reportée : '+', '.join(p['ticker']+' ('+p['date']+')' for p in reports)+'. ' if reports else ''
    data['valuation']=f"Momentum du {date} · Géré {a:.2f} € · Témoin {b:.2f} € · Écart net {a-b:+.2f} €. {note}{proposal}. Externes du {ext['date_execution']}."
    if adapter.sha(ledger)!=state['journal_sha256']:
        raise ValueError('Journal modifié')
    return (data,prices,mark_dates) if with_marks else data

if __name__=='__main__':
    data=build()
    print(data['valuation'])
    (root/'synthese-privee.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False))
