"""Tests hors réseau du registre séparé Jumeau Micro Caps."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

ROOT=Path(__file__).resolve().parents[1]
evaluate=runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS/40J_JUMEAU_MICROCAPS.py'))['evaluate']


def fixture():
    # Valeurs fictives. Les opérations du test ne peuvent jamais alimenter le registre publié.
    universe=[f'MC{i:02}' for i in range(40)]
    dates=[f'2027-01-{i:02}' for i in (4,5,6)]
    positions=[dict(ticker=k,societe=k,quantite=10,valeur_eur=100,date_cours=dates[0],actuel=True) for k in universe[:38]]
    seed=dict(version=1,strategie='MC-JUMEAU-1',univers=universe,seance=dates[0],demarrage_valide=None,
              frais_vente_pct=2.5,frais_achat_pct=2.5,positions=positions,liquidites_eur=0,
              frais_cumules_eur=0,attente=None,revues=[],journal=[],historique=[])
    snapshot=dict(seance=dates[1],reference_eur=3800,reference_verifiee=True,operations_titres_non_rapprochees=[],
                  cotations={k:dict(source='ZONEBOURSE_PREMIUM',preuve='ne_jamais_publier',
                              seance=dates[1],cloture_validee=True,cours_eur=10,spread_pct=1,
                              mediane_eur_20j=100000,controle_operation_titre=True) for k in universe})
    decision=dict(paire=universe[:2],momentum_confirme=True,qualite_cash_justifiee=True,valorisation_justifiee=True,
                  operation_titre_rapprochee=True,liquidite_confirmee=True,preuve_privee='ne_jamais_publier',
                  resume_public='Exemple fictif exclusivement.')
    following=deepcopy(snapshot)
    following['seance']=dates[2]
    for row in following['cotations'].values():
        row['seance']=dates[2]
    return seed,snapshot,decision,following


class Jumeau(unittest.TestCase):
    def test_partial(self):
        seed,snap,dec,_=fixture()
        snap['cotations']['MC02']['preuve']=''
        out=evaluate(seed,snap,dec)
        self.assertEqual(out['valides'],39)
        self.assertTrue(out['provisoire'])
        self.assertIsNone(out['base100'])
        self.assertIsNone(out['attente'])
        self.assertFalse(out['positions'][2]['actuel'])
        self.assertEqual(out['positions'][2]['date_cours'],seed['seance'])
        self.assertEqual(len(out['revues']),1)

    def test_baseline_and_distinct_dates(self):
        seed,snap,dec,_=fixture()
        out=evaluate(seed,snap,dec)
        self.assertEqual(out['base100'],100)
        self.assertEqual(out['reference_base100'],100)
        self.assertIsNone(out['repli_pct'])
        self.assertEqual(out['attente']['seance'],snap['seance'])
        self.assertEqual(out['journal'],[])
        with self.assertRaises(ValueError):
            evaluate(out,snap,dec)

    def test_fees_and_spread_and_privacy(self):
        seed,snap,dec,following=fixture()
        ready=evaluate(seed,snap,dec)
        out=evaluate(ready,following)
        self.assertEqual(len(out['journal']),1)
        self.assertEqual(len(out['positions']),37)
        self.assertGreater(out['frais_cumules_eur'],0)
        self.assertGreater(out['spread_cumule_eur'],0)
        self.assertLess(out['repli_pct'],0)
        gap=ready['solde_eur']-out['solde_eur']-out['frais_cumules_eur']-out['spread_cumule_eur']
        self.assertAlmostEqual(gap,0,places=2)
        self.assertNotIn('ne_jamais_publier',json.dumps(out))
        self.assertEqual(seed['journal'],[])

    def test_block_corporate_action(self):
        seed,snap,dec,following=fixture()
        following['operations_titres_non_rapprochees']=['MC00']
        out=evaluate(evaluate(seed,snap,dec),following)
        self.assertEqual(out['journal'],[])
        self.assertTrue(out['provisoire'])
        self.assertIsNone(out['base100'])

    def test_block_wide_spread_and_small_liquidity(self):
        for key,value in [('spread_pct',2.1),('mediane_eur_20j',500)]:
            seed,snap,dec,following=fixture()
            following['cotations']['MC01'][key]=value
            out=evaluate(evaluate(seed,snap,dec),following)
            self.assertEqual(out['journal'],[])

    def test_partial_session_can_fill_after_full_baseline(self):
        seed,snap,dec,following=fixture()
        following['cotations']['MC02']['preuve']=''
        out=evaluate(evaluate(seed,snap,dec),following)
        self.assertEqual(len(out['journal']),1)
        self.assertIsNone(out['base100'])
        self.assertTrue(out['provisoire'])

    def test_under_minimum_cannot_fill(self):
        seed,snap,dec,following=fixture()
        for i in range(6):
            following['cotations'][f'MC{10+i:02}']['preuve']=''
        out=evaluate(evaluate(seed,snap,dec),following)
        self.assertEqual(out['valides'],34)
        self.assertEqual(out['journal'],[])


if __name__ == '__main__':
    unittest.main()
