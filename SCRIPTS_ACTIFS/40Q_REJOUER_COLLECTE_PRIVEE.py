#!/usr/bin/env python3
"""Valide un lot de relevés Zonebourse déjà obtenus, dans une copie jetable.
Aucun accès réseau, ordre, signal public, commit ou modification du dépôt source.
"""
import argparse
import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path
import re
import shutil
import tempfile
from zoneinfo import ZoneInfo
from contextlib import redirect_stdout
import io


def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def runner(repo,inbox,asof):
    if asof.tzinfo is None:
        raise ValueError("Le fuseau de --asof est obligatoire")
    if not inbox.is_dir():
        raise ValueError("Dossier d’entrée privée introuvable")
    day=asof.astimezone(ZoneInfo("Europe/Paris")).date().isoformat()
    intake=module(Path(__file__).with_name("40P_CONTROLER_REUTILISATION_ANCRAGES.py"),"intake")
    source_ledger=repo/"DONNEES/JOURNAL_ARBITRAGES_GERE.csv"
    before=sha(source_ledger)
    accepted={}
    denied={}
    with tempfile.TemporaryDirectory(prefix="microcaps-review-") as directory:
        root=Path(directory)
        for sub in ("DONNEES","CONFIG","SCRIPTS_ACTIFS","HISTORIQUE"):
            src=repo/sub
            target=root/sub
            target.mkdir()
            for f in src.iterdir():
                if f.is_file() and not f.is_symlink() and f.suffix in (".csv",".json",".py"):
                    shutil.copy2(f,target/f.name)
        for kind,bucket in (("titulaires","ZONEBOURSE_NAVIGATEUR"),("candidats","ZONEBOURSE_EXTERNES")):
            archive=root/"DONNEES"/bucket
            archive.mkdir()
            for batch in sorted((repo/"DONNEES"/bucket).glob("????-??-??")):
                if not batch.is_dir() or batch.is_symlink() or batch.name>day:
                    continue
                dest=archive/batch.name
                dest.mkdir()
                for f in batch.glob("*.json"):
                    if f.is_file() and not f.is_symlink():
                        shutil.copy2(f,dest/f.name)
            today=archive/day
            today.mkdir(exist_ok=True)
            usage={}
            for f in sorted((inbox/kind).glob("*.json")):
                if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,20}",f.stem) or not f.is_file() or f.is_symlink():
                    continue
                try:
                    current=read(f)
                    if current.get("ticker")!=f.stem:
                        raise ValueError("Ticker différent du nom du fichier")
                    histories=[(read(p),p.parent.name) for p in archive.glob("????-??-??/"+f.name) if p.parent.name<day]
                    # 40P assemble exactement les dates observées, sans inventer
                    # de clôture récente ni ignorer les divergences des sources.
                    merged, checked, provenance, conflicts=intake.prepare(current,histories,asof)
                    if checked["Statut"]!="CALCULABLE_ZONEBOURSE_VERIFIE":
                        raise ValueError(checked["Limites"])
                    with (today/f.name).open("w",encoding="utf-8") as h:
                        json.dump(merged,h,ensure_ascii=False)
                    usage[f.stem]={"date":checked["Date_historique"],"dates_reutilisees":sum(s!="current" for s in provenance.values()),"conflits":len(conflicts)}
                except (ValueError,TypeError,KeyError,OSError) as exc:
                    denied[kind+"/"+f.stem]=str(exc)
            accepted[kind]=usage
        ledger=root/"DONNEES/JOURNAL_ARBITRAGES_GERE.csv"
        evaluator=module(root/"SCRIPTS_ACTIFS/41M_CONFRONTATION_EXTERNES.py","review")
        with redirect_stdout(io.StringIO()):
            result=evaluator.main(root=root,asof=asof,execute=False)
        universe=read(root/"DONNEES/ETAT_MOMENTUM_QUOTIDIEN.json")
        if sha(ledger)!=before or sha(source_ledger)!=before or result["journal_modifie"] or result["operations_ajoutees"]:
            raise RuntimeError("Échec du contrôle d’intégrité du journal")
        if len(accepted["titulaires"])>universe["lectures_exploitables"]:
            # Le moteur peut écarter un ticker suspendu ou hors cohorte.
            # Un import accepté n’est jamais promu à la place du moteur.
            alert="Des relevés valides ne sont pas retenus dans le périmètre du moteur."
        else:
            alert=None
        return {"date_execution":day,"releves_acceptes":accepted,"releves_refuses":denied,
            "titulaires_valides_T0":universe["lectures_exploitables"],"seuil":universe["seuil_minimum_valides"],
            "candidats_externes_valides":result["dossiers_momentum_complets"],"comparaisons":result["duels_calcules"],
            "decision":result["decision"],"mode":"REJEU_PRIVE_SANS_EXECUTION","journal_verifie_inchange":True,"note":alert}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--depot",type=Path,required=True)
    p.add_argument("--entree-privee",type=Path,required=True,help="Dossier avec titulaires/ et candidats/")
    p.add_argument("--asof",required=True)
    a=p.parse_args()
    print(json.dumps(runner(a.depot.resolve(),a.entree_privee.resolve(),datetime.fromisoformat(a.asof.replace("Z","+00:00"))),ensure_ascii=False,indent=2))
