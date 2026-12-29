"""Préparer un commit quotidien complet en copie isolée, sans toucher aux entrées."""
import csv
import hashlib
import importlib.util
import json
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def load(root, name):
    spec = importlib.util.spec_from_file_location(name, root / 'SCRIPTS_ACTIFS' / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def weekly_due(day, history):
    if day.weekday() != 1:
        return False
    week = day.isocalendar()[:2]
    return not any(datetime.fromisoformat(r['date']).date().isocalendar()[:2] == week
                   for r in history)


def process(work, now):
    day = now.astimezone(ZoneInfo('Europe/Paris')).date()
    config = json.loads((work / 'CONFIG/CHAINE_MOMENTUM_QUOTIDIENNE.json').read_text())
    if config['branche'] != 'repair/microcaps-chain-20261030' or not config['autorisation_virtuelle']:
        raise ValueError('Mandat quotidien absent')
    d = work / 'DONNEES'
    if not (d / 'MOMENTUM_LIBRE.json').exists():
        raise ValueError('État C absent, aucune réinitialisation autorisée')
    protected = {p: p.read_bytes() for p in (d/'COHORTE_MICRO_CAPS_T0.csv', d/'ETAT_INITIAL_PORTEFEUILLE_GERE.csv')}
    ledger = d / 'JOURNAL_ARBITRAGES_GERE.csv'
    before = ledger.read_bytes()
    engine = load(work, '40M_MOMENTUM_EXPERIENCE.py')
    state = engine.main(work, now)
    if not state['arbitrage_autorise'] or state['lectures_exploitables'] < 35:
        raise ValueError('Seuil de 35/40 non atteint, aucun arbitrage ni nouveau bilan publié')
    audit_path = d / 'REVUES_HEBDOMADAIRES_MOMENTUM.json'
    history = json.loads(audit_path.read_text()) if audit_path.exists() else []
    adapter = load(work, '40E_EXECUTER_MOMENTUM_VIRTUEL.py')
    if weekly_due(day, history):
        rows = engine.read(d / 'EXPERIENCE_MOMENTUM_40.csv')
        active = adapter.replay(work).executer()['positions']
        tickers = active.loc[active.Statut == 'ACTIF', 'Ticker'].tolist()
        pair = adapter.select_pair(rows, tickers)
        if pair:
            if pair[0]['Date_historique'] != pair[1]['Date_historique']:
                raise ValueError('Dates de prix divergentes')
            name = 'AUTORISATION_MOMENTUM_QUOTIDIENNE_TEMPORAIRE.json'
            write(work/'CONFIG'/name, dict(date=str(day), date_prix=pair[0]['Date_historique'],
                  maximum_rotations=1, type='COMMANDE_UTILISATEUR_VIRTUELLE'))
            result = adapter.execute(work, now, authorization=name)
            history.append(dict(date=str(day), statut='EXECUTEE', audit='ARBITRAGE_MOMENTUM_'+str(day)+'.json'))
        else:
            history.append(dict(date=str(day), statut='SANS_ROTATION', motif='Aucun couple admissible selon 40E ou plancher atteint'))
        write(audit_path, history)
        state = engine.main(work, now)
    data, free = load(work, '40S_COMPARER_MOMENTUM.py').build()
    # 40M vérifie les sources; son compteur ne décrit pas les opérations
    # de la revue exécutée ensuite. Rapprocher l'affichage du journal/audit.
    today = next((r for r in history if r['date']==str(day)), None)
    if today and today['statut']=='EXECUTEE':
        review = json.loads((d/today['audit']).read_text())
        data['internal_review'] = {k: review[k] for k in
            ('date_decision','date_prix','rotation','operations_ajoutees','frais_EUR')}
        data['internal_review'].update(statut='EXECUTEE', motif=(
            'Rotation virtuelle '+review['rotation']['sortie']+' → '+review['rotation']['renforcement']
            +f"; frais {review['frais_EUR']:.2f} € ; clôtures du {review['date_prix']}."))
        data['state'].update(transactions=review['operations_ajoutees'],
            statut='REVUE_HEBDOMADAIRE_EXECUTEE')
    elif today and today['statut']=='SANS_ROTATION':
        data['internal_review'] = dict(date_decision=str(day), statut='SANS_ROTATION',
            motif=today['motif'])
        data['state'].update(transactions=0, statut='REVUE_HEBDOMADAIRE_SANS_ROTATION')
    data['state']['arbitrage_automatique']='VIRTUEL_AUTORISE_CONDITIONNEL'
    write(d/'ETAT_MOMENTUM_QUOTIDIEN.json', data['state'])
    data['journal_libre'] = free['journal']
    data['revues_hebdomadaires'] = history
    data['fonctionnement'] = dict(collecte='QUOTIDIENNE_APRES_CLOTURE', minimum_positions=9,
        seuil_valides=35, date_controle=str(day), publication='A_VERIFIER_SUR_LA_PASTILLE')
    for i, line in enumerate(data['comparatif']['lignes']):
        if len(line['positions']) < (40 if i == 0 else 9):
            raise ValueError('Nombre de positions invalide')
    if any(p.read_bytes() != content for p, content in protected.items()):
        raise ValueError('Témoin ou état initial modifié')
    if not ledger.read_bytes().startswith(before.rstrip(b'\r\n')):
        raise ValueError('Journal historique réécrit')
    write(d / 'MOMENTUM_LIBRE.json', free)
    write(work / 'APPLICATION/momentum-data.json', data)
    embedded = json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    for path in (work/'index.html', work/'APPLICATION/index.html'):
        page = path.read_text()
        page, count = re.subn(r'(<script id="initial" type="application/json">)[\s\S]*?(</script>)',
                              lambda m: m[1]+embedded+m[2], page)
        if count != 1:
            raise ValueError('Bloc initial HTML absent ou dupliqué')
        path.write_text(page)
    return data


def main(root=ROOT, now=None):
    now = now or datetime.now(ZoneInfo('Europe/Paris'))
    output = root / 'SORTIE_QUOTIDIENNE'
    if output.exists():
        raise ValueError('Sortie précédente présente, la rapprocher du commit avant une nouvelle préparation')
    with tempfile.TemporaryDirectory(prefix='microcaps-') as tmp:
        work = Path(tmp)/'work'
        shutil.copytree(root, work, ignore=shutil.ignore_patterns('.git', '__pycache__', 'SORTIE_QUOTIDIENNE'))
        data = process(work, now)
        paths = ['APPLICATION/momentum-data.json', 'APPLICATION/index.html', 'index.html',
                 'DONNEES/MOMENTUM_LIBRE.json', 'DONNEES/JOURNAL_ARBITRAGES_GERE.csv',
                 'DONNEES/REVUES_HEBDOMADAIRES_MOMENTUM.json', 'DONNEES/TEST_ETAT_GERE_RECONSTRUIT.csv',
                 'DONNEES/ETAT_MOMENTUM_QUOTIDIEN.json', 'DONNEES/EXPERIENCE_MOMENTUM_40.csv',
                 'DONNEES/PREPARATION_HEBDOMADAIRE_MOMENTUM_40.csv']
        paths += [str(p.relative_to(work)) for p in (work/'DONNEES').glob('ARBITRAGE_MOMENTUM_*.json')]
        bundle = Path(tmp)/'bundle'
        bundle.mkdir()
        records = []
        for name in paths:
            p = work/name
            if not p.exists():
                continue
            old = root/name
            if old.exists() and old.read_bytes() == p.read_bytes():
                continue
            (bundle/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, bundle/name)
            records.append(dict(path=name, avant=hashlib.sha256(old.read_bytes()).hexdigest() if old.exists() else None,
                                apres=hashlib.sha256(p.read_bytes()).hexdigest()))
        write(bundle/'manifest.json', dict(seance=data['bilan_momentum']['seance'], fichiers=records,
              instruction='Un seul commit sur repair/microcaps-chain-20261030 après contrôle des empreintes avant.'))
        shutil.move(str(bundle), output)
    print(json.dumps(dict(seance=data['bilan_momentum']['seance'], sortie=str(output),
                          publication='NON_EFFECTUEE'), ensure_ascii=False))


if __name__ == '__main__':
    main()
