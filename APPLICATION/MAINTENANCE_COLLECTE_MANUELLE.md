# Chaîne quotidienne privée → synthèse mobile

- Conserver la branche `repair/microcaps-chain-20261030` ; ne pas modifier main. Repartir du dernier commit et de son journal, sans réinitialiser T0. Ne pas traiter une séance déjà publiée.
- Collecter manuellement les historiques datés en interface Zonebourse Premium ; conserver les preuves, le manifeste de collecte, les FX BCE et les indices dans l’archive privée `Micro_Caps_preuves_privees_AAAA-MM-JJ.zip` (date de consultation). Réutiliser les preuves existantes avant toute nouvelle collecte. Ne jamais republier les historiques, volumes, ancres ou exports Premium bruts sur GitHub.
- Installer les dépendances de `requirements-microcaps-momentum.txt`, puis appeler le moteur existant `40D_CHAINE_QUOTIDIENNE.py` selon son aide, dans une copie privée du dernier commit. Ne pas fabriquer de cotations ou confirmations intermédiaires ; respecter jours de bourse et tolérances, Plejd constante. Ne pas introduire de signal ou règle d’arbitrage nouveau. Calculer le Jumeau avec son moteur et son journal existants.
- Préparer la sortie publiable dans un nouveau dossier avec `python SCRIPTS_ACTIFS/40P_PUBLICATION_PRIVEE.py SORTIE_QUOTIDIENNE DOSSIER_PUBLICATION --indices PREUVES_INDICES.json --jumeau SNAPSHOT_JUMEAU.json` (Node.js requis). Les indices absents restent indisponibles, jamais reportés sous une date nouvelle. Le comparatif conserve les bases historiques affichées (01/10 et 16/12). Le fichier Jumeau doit être calculé sur la même séance.
- Tester `python -m unittest discover -s tests -p 'test_40p_publication.py'`. Vérifier le manifeste, la branche et les journaux. Publier exclusivement la liste filtrée dont les empreintes sont validées, en un commit atomique, avec contrôle du SHA de départ. Conserver les entrées et sorties privées dans Library, et vérifier les deux vues mobiles en lecture réelle. Si une étape échoue, garder le dernier état valide ; pas de doublon ni de nouvelle alerte identique.

## Calendriers distincts – correctif du 29 décembre 2026

Le bilan prend comme date la plus récente des clôtures locales vérifiées. Une
ligne est fraîche si elle correspond à la dernière séance attendue de sa
propre place, antérieure au jour du contrôle, y compris si cette place était
fermée un jour où d’autres étaient ouvertes. La preuve et le taux BCE de
la date locale restent obligatoires ; l'absence réelle conserve la dernière
marque EUR documentée, sans modifier la quantité. Aucun report n'est antidaté.
Pour une rotation B, les deux clôtures doivent avoir la même date. Pour C,
les confirmations sont comptées sur les séances locales distinctes de la paire,
et l'exécution exige deux nouvelles clôtures communes strictement après la
décision. Le jumeau accepte, dans l’instantané privé, `seance_attendue` pour
documenter une date locale différente de celle du bilan et conserve
`date_cours` réelle. Lorsqu'une place est fermée, une décision en attente
n'est pas exécutée avec une clôture antérieure. Barème, seuil de couverture,
T0, journaux historiques et autres filtres inchangés.

## Clôture de l’événement ROK Resources — Jumeau, décision du 31/12/2026

Le remboursement de capital ROK.V de 0,03 CAD/action, détaché le 10/12/2026,
est clos dans le Jumeau à la demande du propriétaire : son démarrage est
postérieur au détachement, donc aucune créance ni entrée de liquidités.
La régularisation P&L non réalisée est documentée dans
`APPLICATION/jumeau-data.json` sous `regularisations_comptables`.
La marque ROK du 30/12 (80,66 €) remplace celle reportée du 18/12 (76,62 €),
sans nouvel arbitrage ni nouvelle séance et sans modifier la base initiale.
Le solde constaté passe de 3 974,48 à 3 978,52 €.

Dès la prochaine collecte, ne pas réintroduire ce même événement clos dans
`operations_titres_non_rapprochees` ; reprendre chaque clôture ROK fraîche,
validée par Zonebourse Premium avec FX BCE de la date, de la même façon que
les autres positions. Conserver l’historique de régularisation au fil des
publications et ne jamais créditer le remboursement rétroactivement.
Tout **nouvel** événement ROK non rapproché reste soumis intégralement aux
protections existantes, et les critères de spread, liquidité et décision
indépendante restent inchangés. Aucun changement de T0, frais, règles ou
moteurs A/B/C. Plejd reste reportée jusqu'à une cotation vérifiée.
