# -*- coding: utf-8 -*-
"""Exécution mensuelle MICRO CAPS.
Fenêtre normale : dernière revue du mardi du mois.
Le mardi hebdomadaire prépare ; ce module seul peut journaliser une rotation normale.
Frais validés : 2,5 % vente et 2,5 % achat.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import importlib.util, os
import pandas as pd

BASE=Path(__file__).resolve().parent.parent
SRC=BASE/"SCRIPTS_ACTIFS"
JOURNAL=BASE/"DONNEES/JOURNAL_ARBITRAGES_GERE.csv"
DUELS=BASE/"DONNEES/DUELS_PROCHAIN_EURO.csv"
REVUE=BASE/"DONNEES/REVUE_HEBDOMADAIRE_MCPA_IPS.csv"
PARAMS=BASE/"CONFIG/PARAMETRES_ARBITRAGE_MICRO_CAPS.csv"
COUVERTURE=BASE/"DONNEES/COUVERTURE_ARBITRAGE_GERE.csv"

def charger(nom):
    p=SRC/nom; s=importlib.util.spec_from_file_location(nom.replace(".py",""),p)
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def dernier_mardi(d):
    return d.weekday()==1 and (d.replace(day=d.day)+__import__("datetime").timedelta(days=7)).month!=d.month

def taux():
    p=pd.read_csv(PARAMS).set_index("Parametre")
    return float(p.loc["Frais_achat","Valeur"])/100,float(p.loc["Frais_vente","Valeur"])/100

def journal_avec_ajout(journal_avant, ajout):
    """Préserve le journal historique octet pour octet ; sérialise seulement les nouvelles lignes."""
    fin_de_ligne=b"\r\n" if b"\r\n" in journal_avant.split(b"\n",1)[0]+b"\n" else b"\n"
    separateur=b"" if journal_avant.endswith((b"\n",b"\r")) else fin_de_ligne
    suite=ajout.to_csv(index=False,header=False,lineterminator=fin_de_ligne.decode()).encode("utf-8")
    return journal_avant+separateur+suite

MIN_POSITIONS = 9

def verifier_plancher(nombre):
    if nombre < MIN_POSITIONS:
        raise ValueError("Le portefeuille géré doit conserver au moins 9 positions actives")

def executer(dry_run=False, momentum_context=None):
    charger("07AC_CONTROLER_T0.py").executer()
    maintenant=datetime.now(ZoneInfo("Europe/Paris"))
    if momentum_context is not None:
        if (momentum_context.get('autorisation_date')!=maintenant.date().isoformat()
                or momentum_context.get('mode')!='VIRTUEL_MOMENTUM_COMMANDE_UTILISATEUR'
                or momentum_context.get('valides',0)<35):
            raise RuntimeError('Autorisation momentum datée absente ou périmètre insuffisant')
    force=os.getenv("MICRO_CAPS_FORCE_MENSUEL","0")=="1"
    if momentum_context is None and force and not (dry_run or os.getenv("MICRO_CAPS_DRY_RUN","0")=="1"):
        raise RuntimeError("Forçage hors fenêtre interdit sans exception grave documentée")
    hebdo=os.getenv("MICRO_CAPS_ARBITRAGE_HEBDO","0")=="1"
    if momentum_context is None and not force and not (dernier_mardi(maintenant.date()) or (hebdo and maintenant.weekday()==1)):
        print("Hors fenêtre mensuelle : aucune opération.")
        return pd.DataFrame()

    # Une revue vide n'est pas un motif pour interrompre la valorisation.
    # Publier la couverture des positions ACTIVES sans inventer de scores.
    if momentum_context is None and not REVUE.exists():
        raise RuntimeError("Revue MCPA/IPS absente : aucune decision autorisee.")
    revue_existante=pd.read_csv(REVUE,dtype=str,keep_default_na=False) if momentum_context is None else pd.DataFrame([{"Type":"MOMENTUM"}])
    if revue_existante.empty:
        etat=charger("05C_REPLAY_PORTEFEUILLE_GERE.py").executer()
        actifs=etat["positions"]
        actifs=actifs[actifs["Statut"].astype(str).str.upper().eq("ACTIF")]
        couverture=actifs[["ID_position","Societe","Ticker"]].copy()
        couverture.insert(0,"Date_controle",maintenant.date().isoformat())
        couverture["Statut_MCPA"]="EN_ATTENTE_DATA"
        couverture["Decision_arbitrage"]="AUCUNE_SANS_REVUE_VALIDEE"
        couverture["Operation_virtuelle"]="NON"
        couverture.to_csv(COUVERTURE,index=False)
        print(f"ARBITRAGE SUSPENDU : {len(couverture)} positions actives sans revue MCPA/IPS ; journal inchange.")
        return pd.DataFrame()

    # Recalcule les contrôles/duels sur la revue courante.
    duels=charger("09B_DUEL_PROCHAIN_EURO.py").executer() if momentum_context is None else momentum_context["duels"]
    if duels.empty:
        print("Aucune sortie VENDRE : aucun arbitrage.")
        return pd.DataFrame()

    revue=pd.read_csv(REVUE) if momentum_context is None else pd.DataFrame(momentum_context.get("revue",[]))
    from io import BytesIO
    journal_avant=JOURNAL.read_bytes()
    journal=pd.read_csv(BytesIO(journal_avant))
    replay=charger("05C_REPLAY_PORTEFEUILLE_GERE.py").executer()
    positions=replay["positions"]
    # Le cash residuel legitime ne doit pas bloquer les rotations des positions.
    # Seul le produit net des ventes du jour est realloue automatiquement.
    cash_preexistant=float(replay["cash"])
    if not __import__("math").isfinite(cash_preexistant) or cash_preexistant < -1e-8:
        raise RuntimeError("Cash du replay invalide ou negatif : arbitrage bloque.")

    if momentum_context is None:
        px=charger("03A_MOTEUR_CLOTURES_V3.py")
        fx=charger("03B_MOTEUR_FX_V3.py").tous_les_fx(datetime.now(ZoneInfo("UTC")))
    else:
        from types import SimpleNamespace
        px=SimpleNamespace(derniere_cloture_validee=lambda ticker,asof: {'cours_cloture':momentum_context['prix'][ticker]})
        fx=momentum_context['fx']
    ta,tv=taux()
    date_exec=maintenant.date().isoformat()
    existants=set(journal["ID_operation"].astype(str)) if len(journal) else set()
    lignes=[]; seq=1
    if len(journal):
        same=journal[journal["Date_execution"].astype(str)==date_exec]
        if len(same):seq=int(pd.to_numeric(same["Sequence_execution"]).max())+1

    def pos_active(idp):
        z=positions[(positions["ID_position"].astype(str)==str(idp)) & (positions["Statut"].astype(str).str.upper()=="ACTIF")]
        if len(z)!=1: raise RuntimeError(f"Position source active introuvable/non unique : {idp}")
        return z.iloc[0]

    def prix_fx(ticker,devise):
        p=px.derniere_cloture_validee(str(ticker),datetime.now(ZoneInfo("UTC")))
        if devise not in fx: raise RuntimeError(f"FX absent : {devise}")
        return float(p["cours_cloture"]),float(fx[devise]["fx_vers_eur"])

    def base_row(opid,typ):
        return {c:"" for c in journal.columns} | {
            "ID_operation":opid,"Date_decision":date_exec,"Date_execution":date_exec,
            "Sequence_execution":seq,"Type_operation":typ,"Statut_operation":"EXECUTEE",
            "Commentaire":momentum_context["commentaire"] if momentum_context is not None else ""
        }

    for source,grp in duels.groupby("ID_position_source",sort=False):
        if (grp["Statut_duel"]=="CONSERVER").all():
            continue
        # 09B peut décider une sortie vers CASH quand aucune destination
        # admissible n\x27existe. Le replay 05C sait conserver ce produit net.
        # Ne jamais fabriquer un achat pour forcer un réinvestissement.
        cash_seul = (len(grp)==1 and str(grp.iloc[0]["Statut_duel"])=="CASH"
                     and str(grp.iloc[0]["ID_position_destination"])=="CASH"
                     and str(grp.iloc[0]["Type_destination"])=="CASH"
                     and abs(float(grp.iloc[0]["Part_allocation"])-1.0)<1e-10)
        if not cash_seul and not (grp["Statut_duel"]=="ALLOCATION_DETERMINEE").all():
            raise RuntimeError(f"Duel non exécutable pour {source}.")
        if not cash_seul and abs(pd.to_numeric(grp["Part_allocation"],errors="raise").sum()-1.0)>1e-10:
            raise RuntimeError(f"Répartition non équilibrée pour {source}.")
        ps=pos_active(source)
        cours_s,fx_s=prix_fx(ps["Ticker"],str(ps["Devise"]).upper())
        q=float(ps["Quantite"]); brut=q*cours_s*fx_s; frais_s=brut*tv; net=brut-frais_s
        opid=f"MC_{date_exec.replace('-','')}_{str(source)}_SORTIE"
        if opid in existants: raise RuntimeError(f"Opération déjà journalisée : {opid}")
        row=base_row(opid,"SORTIE")
        row.update({"ID_ligne_sortante":source,"Societe_sortante":ps["Societe"],"Ticker_sortant":ps["Ticker"],
          "Devise_sortante":ps["Devise"],"Cours_execution_sortie":cours_s,"FX_sortie_vers_EUR":fx_s,
          "Frais_sortie_EUR":frais_s,"Quantite_vendue":q,"Capital_realise_EUR":net,
          "Motif":"Rotation momentum sur commande utilisateur" if momentum_context is not None else "Arbitrage mensuel après revues hebdomadaires","Decision_comite":"VENDRE"})
        lignes.append(row); seq+=1

        if cash_seul:
            # Vente seule : les espèces restent disponibles dans le portefeuille géré.
            continue
        for k,(_,d) in enumerate(grp.iterrows(),1):
            montant=net*float(d["Part_allocation"])
            iddst=str(d["ID_position_destination"])
            typdst=str(d["Type_destination"]).upper()
            if typdst=="TITULAIRE":
                pdst=pos_active(iddst); soc=pdst["Societe"]; ticker=pdst["Ticker"]; devise=str(pdst["Devise"]).upper()
                typop="RENFORCEMENT"
            elif typdst=="CHALLENGER":
                z=revue[revue["ID_position"].astype(str)==iddst]
                if len(z)!=1: raise RuntimeError(f"Challenger introuvable/non unique : {iddst}")
                z=z.iloc[0]; soc=z["Societe"]; ticker=z["Ticker"]; devise=str(z["Devise"]).upper()
                typop="ENTREE"
            else:
                raise RuntimeError(f"Destination non exécutable : {typdst}")
            cours_e,fx_e=prix_fx(ticker,devise)
            frais_e=montant*ta/(1+ta)
            opid2=f"MC_{date_exec.replace('-','')}_{str(source)}_{k}"
            if opid2 in existants: raise RuntimeError(f"Opération déjà journalisée : {opid2}")
            row=base_row(opid2,typop); row["Sequence_execution"]=seq
            row.update({"ID_ligne_entrante":iddst if typop=="RENFORCEMENT" else "",
              "Societe_entrante":soc,"Ticker_entrant":ticker,"Devise_entrante":devise,
              "Montant_EUR":montant,"Cours_execution_entree":cours_e,"FX_entree_vers_EUR":fx_e,
              "Frais_entree_EUR":frais_e,"Quantite_achetee":(montant-frais_e)/(cours_e*fx_e),
              "Motif":"Allocation du capital libéré après frais","Decision_comite":typop})
            lignes.append(row); seq+=1

    cash_cursor=cash_preexistant
    for row in lignes:
        row['Cash_avant_EUR']=cash_cursor
        if row['Type_operation']=='SORTIE':cash_cursor+=float(row['Capital_realise_EUR'])
        else:cash_cursor-=float(row['Montant_EUR'])
        row['Cash_apres_EUR']=cash_cursor
    ajout=pd.DataFrame(lignes,columns=journal.columns)
    if ajout.empty: return ajout
    types = ajout["Type_operation"]
    verifier_plancher(int(positions["Statut"].eq("ACTIF").sum()) - int(types.eq("SORTIE").sum()) + int(types.eq("ENTREE").sum()))
    if dry_run or os.getenv("MICRO_CAPS_DRY_RUN","0")=="1":
        print(f"DRY RUN : {len(ajout)} opération(s), journal inchangé.")
        return ajout
    nouveau=journal_avec_ajout(journal_avant,ajout)
    # Vérifier le journal candidat AVANT publication : un échec n'altère jamais le journal.
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as temp:
        candidate=Path(temp)/"JOURNAL.csv";candidate.write_bytes(nouveau)
        recep=charger("05C_REPLAY_PORTEFEUILLE_GERE.py")
        recep.JOURNAL=candidate;recep.OUTPUT=Path(temp)/"REPLAY.csv"
        verifier_plancher(recep.executer()["nb_actives"])
    if JOURNAL.read_bytes()!=journal_avant:
        raise RuntimeError("Journal modifié pendant le contrôle ; aucune écriture.")
    tmp=JOURNAL.with_suffix(".tmp");tmp.write_bytes(nouveau);tmp.replace(JOURNAL)
    print(f"Arbitrage mensuel journalisé : {len(ajout)} opération(s).")
    return ajout

if __name__=="__main__":
    executer()

# réception syntaxique
