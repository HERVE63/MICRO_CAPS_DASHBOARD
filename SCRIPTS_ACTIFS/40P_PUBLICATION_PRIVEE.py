"""Préparer une publication filtrée, atomique et vérifiable. Aucun accès réseau."""
import argparse, csv, hashlib, html, json, re, shutil, subprocess
from pathlib import Path
from datetime import date

ROOT=Path(__file__).resolve().parents[1]
ALLOW={'APPLICATION/momentum-data.json','APPLICATION/index.html','index.html',
       'DONNEES/MOMENTUM_LIBRE.json','DONNEES/JOURNAL_ARBITRAGES_GERE.csv',
       'DONNEES/REVUES_HEBDOMADAIRES_MOMENTUM.json','DONNEES/TEST_ETAT_GERE_RECONSTRUIT.csv',
       'DONNEES/ETAT_MOMENTUM_QUOTIDIEN.json'}
PRIVATE={'DONNEES/EXPERIENCE_MOMENTUM_40.csv','DONNEES/PREPARATION_HEBDOMADAIRE_MOMENTUM_40.csv'}
RAW={'cours_source','cours_devise','volume_derniere_seance','volume_moyen_20j','ancrages','sha256_preuve','history','body','cotations','preuve_privee','preuve','close','volume'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,obj):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def allowed(path):
    return path in ALLOW or bool(re.fullmatch(r'DONNEES/ARBITRAGE_MOMENTUM_\d{4}-\d{2}-\d{2}\.json',path))
def raw_keys(value):
    if isinstance(value,dict):
        for k,v in value.items():
            if k.lower() in RAW:yield k
            yield from raw_keys(v)
    elif isinstance(value,list):
        for v in value:yield from raw_keys(v)
def indices(d, proof):
    s=d['bilan_momentum']['seance']; old=d.get('indices',{})
    result={'seance':s,'depuis_decembre':[None]*3,'depuis_octobre':[None]*3,
            'convention':old.get('convention','Indices de prix en devise locale ; pas de dividendes ou de change.'),
            'sources':old.get('sources',[])}
    if proof:
        if proof['dates']!=['2026-10-01','2026-12-16',s]:raise ValueError('Dates indices divergentes')
        names=['S&P 500','Nasdaq-100','STOXX Europe 600']
        for k,n in enumerate(names):
            a,b,c=proof['niveaux'][n]
            if min(a,b,c)<=0:raise ValueError('Niveau indice invalide')
            result['depuis_decembre'][k]=100*(c/b-1);result['depuis_octobre'][k]=100*(c/a-1)
        result['sources']=proof['urls'];result['convention']=proof['note']
    return result
def validate_main(d,prev):
    s=d['bilan_momentum']['seance'];date.fromisoformat(s)
    if s<=prev['bilan_momentum']['seance']:raise ValueError('Séance non nouvelle')
    if not 35<=d['state']['lectures_exploitables']<=40 or len(d['positions'])!=40:raise ValueError('Couverture')
    ls=d['comparatif']['lignes']
    if len(ls)!=3 or len(ls[0]['positions'])!=40 or any(len(l['positions'])<9 for l in ls[1:]):raise ValueError('Positions')
    if d['journal'][:len(prev['journal'])]!=prev['journal']:raise ValueError('Journal B réécrit')
    if d['journal_libre'][:len(prev['journal_libre'])]!=prev['journal_libre']:raise ValueError('Journal C réécrit')
    if {r['ticker']:r['quantite'] for r in ls[0]['positions']}!={r['ticker']:r['quantite'] for r in prev['comparatif']['lignes'][0]['positions']}:raise ValueError('Témoin modifié')
    for line in ls:
        if abs(sum(r['eur'] for r in line['positions'])+line['especes']-line['solde'])>len(line['positions'])*.00501+.011:raise ValueError('Solde divergent')
    bad=list(raw_keys(d))
    if bad:raise ValueError('Champs de données brutes dans la synthèse : '+','.join(sorted(set(bad))))
def replace_once(s,pattern,fn):
    result,n=re.subn(pattern,fn,s,flags=re.S)
    if n!=1:raise ValueError('Bloc HTML absent ou dupliqué : '+pattern)
    return result
def render(root,kind,path,input=None):
    cmd=['node',str(root/'SCRIPTS_ACTIFS/40P_RENDER.js'),kind,str(path)]
    if input:cmd.append(str(input))
    return json.loads(subprocess.check_output(cmd,text=True))
def prepare(root,out,publication,proof=None,jumeau=None):
    if publication.exists():raise ValueError('Dossier publication déjà présent')
    previous=read(root/'APPLICATION/momentum-data.json')
    m=read(out/'manifest.json')
    d=read(out/'APPLICATION/momentum-data.json');validate_main(d,previous)
    if m['seance']!=d['bilan_momentum']['seance']:raise ValueError('Date du manifeste divergente')
    publication.mkdir(parents=True)
    for f in m['fichiers']:
        name=f['path']
        if sha(root/name)!=f['avant'] or sha(out/name)!=f['apres']:raise ValueError('Empreinte invalide '+name)
        if name in PRIVATE:continue
        if not allowed(name):raise ValueError('Sortie non autorisée '+name)
        dest=publication/name;dest.parent.mkdir(parents=True,exist_ok=True)
        if name.startswith('DONNEES/ARBITRAGE_MOMENTUM_'):
            audit=read(out/name)
            audit['references_T0_sha256']={Path(k).name:v for k,v in audit.get('references_T0_sha256',{}).items()}
            if list(raw_keys(audit)):raise ValueError('Audit brut à filtrer en privé')
            write(dest,audit)
        else:shutil.copyfile(out/name,dest)
    d['indices']=indices(d,proof)
    d['fonctionnement']['publication']='RESULTATS_CALCULES'
    write(publication/'APPLICATION/momentum-data.json',d)
    if (publication/'DONNEES/ETAT_MOMENTUM_QUOTIDIEN.json').exists():write(publication/'DONNEES/ETAT_MOMENTUM_QUOTIDIEN.json',d['state'])
    session=d['bilan_momentum']['seance'];fr=date.fromisoformat(session).strftime('%d/%m/%Y')
    embedded=json.dumps(d,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
    for name in ('index.html','APPLICATION/index.html'):
        p=publication/name
        s=p.read_text()
        s=replace_once(s,r'(<script id="initial" type="application/json">).*?(</script>)',lambda m:m[1]+embedded+m[2])
        p.write_text(s)
        rr=render(root,'momentum',p)
        holdings=rr['holdings']['innerHTML']
        assert fr in holdings and '40 positions' in holdings and 'perf-up' in holdings and 'perf-down' in holdings
        assert all(str(len(l['positions']))+' positions' in holdings for l in d['comparatif']['lignes'])
        assert f"{d['state']['lectures_exploitables']}/40" in rr['scope']['textContent']
        assert str(len(d['journal']))+' écritures' in rr['journal-summary']['textContent']
        s=replace_once(s,r'(<div id="holdings">).*?(</div>)(?=<div id="cards")',lambda m:m[1]+holdings+m[2])
        for id in ('date','scope','valuation','internal-review','journal-summary'):
            v=rr.get(id,{}).get('textContent','')
            if v:s=replace_once(s,r'(<(?:p|div)\b[^>]*\bid="'+id+r'"[^>]*>).*?(</(?:p|div)>)',lambda m:m[1]+html.escape(v)+m[2])
        p.write_text(s)
        assert json.loads(re.search(r'<script id="initial" type="application/json">(.*?)</script>',s,re.S)[1])==d
        assert holdings in s
    if jumeau:
        j=jumeau
        prior=read(root/'APPLICATION/jumeau-data.json')
        if j['seance']!=session or j['seance']<=prior['seance'] or j['capital_base_eur']!=prior['capital_base_eur'] or j['historique'][:len(prior['historique'])]!=prior['historique'] or j['journal'][:len(prior['journal'])]!=prior['journal'] or j['reference_eur']!=d['bilan_momentum']['gere']['total_eur'] or list(raw_keys(j)):raise ValueError('Jumeau divergent')
        target=publication/'APPLICATION/jumeau-data.json';write(target,j)
        rr=render(root,'jumeau',root/'APPLICATION/jumeau-view.js',target)
        if fr not in rr['status'] or fr not in rr['view']:raise ValueError('Rendu jumeau divergent')
        s=(root/'jumeau.html').read_text()
        s=replace_once(s,r'(<p id="snapshot"[^>]*>).*?(</p>)',lambda m:m[1]+'Instantané de secours · clôture du '+fr+m[2])
        s=replace_once(s,r'(<div id="view">).*?(</div></main>)',lambda m:m[1]+rr['view']+m[2])
        (publication/'jumeau.html').write_text(s)
    records=[dict(path=str(p.relative_to(publication)),avant=sha(root/p.relative_to(publication)),apres=sha(p)) for p in sorted(publication.rglob('*')) if p.is_file()]
    write(publication.parent/(publication.name+'-manifest.json'),{'seance':session,'fichiers':records,'note':'Copie filtrée. Commit avec contrôle de concurrence seulement après inspection.'})
    return d
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('sortie',type=Path);p.add_argument('publication',type=Path);p.add_argument('--indices',type=Path);p.add_argument('--jumeau',type=Path)
    a=p.parse_args();d=prepare(ROOT,a.sortie,a.publication,read(a.indices) if a.indices else None,read(a.jumeau) if a.jumeau else None)
    print(json.dumps({'seance':d['bilan_momentum']['seance'],'positions':[len(x['positions']) for x in d['comparatif']['lignes']],'couverture':d['state']['lectures_exploitables'],'statut':'SORTIE_FILTREE_VALIDEE'},ensure_ascii=False))
