"""Private, read-only reuse of already captured exact Zonebourse dates.
Latest close must itself come from the current input. No network or Git writes.
"""
import argparse,json,re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
import importlib.util
_engine_spec = importlib.util.spec_from_file_location("momentum_40m",Path(__file__).with_name("40M_MOMENTUM_EXPERIENCE.py"))
eng = importlib.util.module_from_spec(_engine_spec)
_engine_spec.loader.exec_module(eng)

MARK=re.compile(r'(?:Marché Fermé|Cours en clôture|Temps réel|Cours en différé|Temps Différé)[^\n]*?(\d\d/\d\d/\d{4})[^\n]*\n[\d\s,.]+ (USD|CAD|EUR|GBp|GBX|GBP|SEK)\t')
ISIN=re.compile(r'\n([A-Z]{2}[A-Z0-9]{9}\d)\n')
def identity(r):
    u=urlsplit(r['url'])
    if (u.scheme,u.netloc)!=('https','www.zonebourse.com') or not u.path.startswith('/cours/action/') or r['method']!='LECTURE_INDIVIDUELLE_NAVIGATEUR':
        raise ValueError('Source non autorisée')
    match=MARK.search(r['body']); isin=ISIN.search(r['body'])
    if not match or not isin:
        raise ValueError('Identité ou unité absente')
    unit=match[2]
    return (r['ticker'],isin[1],u.path.rstrip('/'),'GBX' if unit=='GBp' else unit),datetime.strptime(match[1],'%d/%m/%Y').date()

def when(r): return datetime.fromisoformat(r['consulted_at'].replace('Z','+00:00'))

def prepare(current,archives,asof):
    ident, header_day=identity(current)
    now=when(current)
    if now>asof: raise ValueError('Preuve du futur')
    ticker=ident[0]; target=eng.reference_close(ticker,asof)
    if target not in eng.parse_history(current):
        raise ValueError('Clôture récente absente du relevé courant')
    assembled={}; conflict=set()
    for rec,label in [(current,'current')]+list(archives):
        try:
            ii,day=identity(rec)
            if ii!=ident or when(rec)>now: continue
            rows=eng.parse_history(rec)
            if any(d>day for d in rows): continue
            for batch in rec['history']:
                for line in batch['text'].splitlines():
                    raw=line.split('\t',1)[0]
                    if not re.fullmatch(r'\d{2}/\d{2}/\d{4}',raw): continue
                    d=datetime.strptime(raw,'%d/%m/%Y').date()
                    if d>target or d>header_day or d not in rows: continue
                    if label!='current' and d==target: continue
                    fingerprint=(rows[d]['close'],rows[d]['volume'])
                    if d in assembled and assembled[d][2]!=fingerprint:
                        conflict.add(d)
                    elif d not in assembled:
                        assembled[d]=(line,label,fingerprint)
        except (ValueError,TypeError,KeyError):
            if label=='current': raise
    if not assembled or target not in assembled:
        raise ValueError('Clôture récente non exploitable')
    merged=dict(current,history=[{'requested':'Clôtures exactes Zonebourse et provenance par date','text':'\n'.join(assembled[d][0] for d in sorted(assembled,reverse=True) if d not in conflict)}])
    v=eng.calculate(merged,ticker,asof)
    provenance={d.isoformat():assembled[d][1] for d in sorted(assembled) if d not in conflict}
    merged['provenance_historique']=provenance
    return merged,v,provenance,sorted(str(d) for d in conflict)

def enrich(current,archives,asof):
    _,result,origins,conflicts=prepare(current,archives,asof)
    return result,origins,conflicts

if __name__ == '__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--releve',type=Path,required=True,help='Fichier navigateur de la séance en cours de contrôle')
    args.add_argument('--archive',type=Path,required=True,help='Dossier privé contenant les sous-dossiers datés')
    args.add_argument('--asof',required=True,help='Date et heure avec fuseau, ISO 8601')
    opt=args.parse_args()
    asof=datetime.fromisoformat(opt.asof.replace('Z','+00:00'))
    if asof.tzinfo is None: args.error('--asof doit inclure son fuseau')
    read=lambda p: json.loads(p.read_text(encoding='utf-8'))
    current=read(opt.releve)
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,20}', current['ticker']): args.error('Ticker invalide')
    archives=[]
    for p in sorted(opt.archive.glob('????-??-??/'+current['ticker']+'.json')):
        try: archives.append((read(p),p.parent.name))
        except (ValueError,OSError): continue
    v, provenance, conflicts=enrich(current,archives,asof)
    anchors={k:provenance.get(a['date']) if a else None for k,a in json.loads(v['Ancrages']).items()}
    print(json.dumps({'ticker':current['ticker'],'statut':v['Statut'],'date_cloture':v['Date_historique'],
        'provenance_ancrages':anchors,'conflits':conflicts,'limites':v['Limites']},ensure_ascii=False,indent=2))
    raise SystemExit(0 if v['Statut']=='CALCULABLE_ZONEBOURSE_VERIFIE' else 2)
