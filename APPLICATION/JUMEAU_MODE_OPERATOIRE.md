# Jumeau Micro Caps — MC-JUMEAU-1

Ce module n’écrit ni dans A/B/C ni dans le journal historique. La pastille existante
pointe vers `jumeau.html` ; elle conserve son chemin et ses commandes. Le module
est un protocole prospectif : pas de recalcul rétrospectif des arbitrages, pas
de remise à zéro, aucun ordre réel.

- **Cohorte pilote :** les 40 Micro Caps existantes. Copie indépendante des 38 lignes
  du B à la clôture du 18 décembre 2026 ; 3 861,83 € et 0 € d'espèces, provisoires
  à cause de Plejd. Les totaux historiques ne sont pas recalculés à partir des
  lignes arrondies. La base 100, commune au B et au jumeau, reste fixée au
  18 décembre. Elle est provisoire tant que le point de départ n'est pas
  rapproché. Une clôture ultérieure complète améliore la qualité du solde
  courant sans remettre le compteur à zéro. Un titre périmé conserve sa
  dernière valeur vérifiée en euros, mais ne peut pas être arbitré.
- **Méthode prospective :** Momentum 1/2/3 mois pour proposer un duel. Vérifier la
  qualité du cash après investissements, la valorisation par rapport aux pairs,
  la date des cours, la convention d’ajustement des opérations sur titres et
  la liquidité. Justifier chaque contrôle dans un dossier privé. Premier duel :
  ROK Resources vers Firan, différé (remboursement de capital, vérifier le
  détachement). En particulier aucune créance ROK antérieure à la copie n'est
  ajoutée par défaut. Les splits, distributions et droits futurs nécessitent
  un rapprochement explicite avant un mouvement.
- **Exécution :** distincte de la clôture du signal. Une simulation au plus sur
  un passage confirmé, uniquement avec 35/40 ou plus et les deux cours
  frais/valeurs valides ; frais contractuels 2,5 % par côté. Le spread réel
  observé est simulé par demi-écart sur chaque côté et suivi séparément.
  Seuils de l’essai : maximum 2 % de spread observé sur chaque ligne et taille
  brute de la rotation au plus égale à 1 % de la médiane des montants échangés
  sur 20 séances de chaque ligne. Les dossiers externes ne sont pas encore
  admissibles dans cette première version.
- **Sortie :** seuls le portefeuille virtuel dérivé en euros, sa base 100
  comparée à B, le repli maximal sur clôtures vérifiées, les frais/spread
  agrégés et les décisions publiques sont exportés. Rien de privé, aucun JSON
  de capture ni donnée d’accès. Une clôture incomplète reste visible mais aucune
  performance n’est certifiée ce jour-là. L'estimation de performance reste
  visible et explicitement provisoire si l'origine ou la séance est incomplète ;
  la baisse maximale est estimée si elle traverse des marques provisoires.
  Aucun recalage rétroactif des valeurs de départ. Le statut provisoire porte
  sur la valorisation, pas sur l’intégrité du journal.

## Rejouer sans effet

```sh
python -B tests/test_40j_jumeau_microcaps.py
python -B SCRIPTS_ACTIFS/40J_JUMEAU_MICROCAPS.py APPLICATION/jumeau-data.json \
  /chemin/prive/seance.json --decision /chemin/prive/duel.json > /chemin/prive/jumeau-candidat.json
```

Entrée privée : `seance` (date cible), `reference_eur` (total B même séance),
`reference_verifiee` (booléen), `operations_titres_non_rapprochees` (liste de
tickers), `cotations` (objet par ticker). Chaque cotation contient
`seance`, `source=ZONEBOURSE_PREMIUM`, `preuve` (référence privée non publiée),
`cloture_validee` (booléen attestant la séance locale exacte), `cours_eur`
(non arrondi), `signal_valide` (booléen séparé des cours valides : ancrages suffisants et aucune suspension), `spread_pct`, `mediane_eur_20j`, `controle_operation_titre`.
Les preuves doivent être documentées avant l’appel, le script ne consulte aucun
site. Pour le duel, voir les champs explicites du test unitaire ; le résumé
public `resume_public` est à relire avant publication.

Le passage existant peut générer ce JSON candidat, vérifier les bornes, le
journal et l’invariance des fichiers A/B/C, puis remplacer uniquement
`APPLICATION/jumeau-data.json` sur la branche repair, après contrôle de la
séance et du rendu. Le lanceur du jumeau n’est pas branché automatiquement et
une session Premium sans intervention reste à éprouver. Aucun workflow nouveau
ni abonnement, aucune donnée Zonebourse brute, aucune modification de `main`.
