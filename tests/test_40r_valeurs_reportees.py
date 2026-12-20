"""Tests de valorisation sans effet de bord pour A/B/C et cours reportés."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

ROOT=Path(__file__).resolve().parents[1]
price_fn=runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS/40R_SYNTHESE_MOMENTUM.py'))['prices_for_session']


class Reports(unittest.TestCase):
    def setUp(self):
        self.previous={
           'bilan_momentum':dict(seance='2026-12-18',report=dict(ticker='PLEJD.ST',date='2026-09-30')),
           'positions':[dict(Ticker='PLEJD.ST',Date_historique='',Statut_momentum='HISTORIQUE_PERIME'),
                        dict(Ticker='MC2',Date_historique='2026-12-18',Statut_momentum='CALCULABLE_ZONEBOURSE_VERIFIE')],
           'comparatif':dict(lignes=[dict(positions=[dict(ticker='PLEJD.ST',quantite=1.1876043581350864,eur=98.41),
                                                     dict(ticker='MC2',quantite=8,eur=30)])])}
        self.day='2026-12-21'
        self.stale=dict(Date_historique='2026-12-18',Statut='HISTORIQUE_PERIME',Cours_devise='1000',Devise='SEK')
        self.rows={'PLEJD.ST':deepcopy(self.stale),'MC2':deepcopy(self.stale)}

    def test_two_stale_names_keep_original_eur_and_dates_without_fx(self):
        def nope(*args):
            self.fail('Ne devrait appeler ni FX ni preuve pour une ligne reportée')
        prices,reports,dates=price_fn(self.previous,self.rows,self.day,nope,nope)
        self.assertAlmostEqual(prices['PLEJD.ST'],82.86803155189223)
        self.assertEqual(round(prices['PLEJD.ST']*1.1876043581350864,2),98.41)
        self.assertEqual(prices['MC2']*8,30)
        self.assertEqual(dates,{'PLEJD.ST':'2026-09-30','MC2':'2026-12-18'})
        self.assertEqual(len(reports),2)

    def test_restored_or_incomplete_momentum_can_mark_if_price_proved(self):
        self.rows['MC2'].update(Date_historique=self.day,Statut='INCOMPLET_SANS_SIGNAL',Cours_devise='40',Devise='EUR')
        prices,reports,dates=price_fn(self.previous,self.rows,self.day,lambda t,r:t=='MC2',lambda d,c:1)
        self.assertEqual(prices['MC2'],40)
        self.assertEqual(dates['MC2'],self.day)
        self.assertEqual([r['ticker'] for r in reports],['PLEJD.ST'])

    def test_unknown_mark_requires_previous_report_not_zero(self):
        self.previous['comparatif']['lignes'][0]['positions'].pop()
        with self.assertRaisesRegex(ValueError,'Aucune valeur EUR antérieure documentée pour MC2'):
            price_fn(self.previous,self.rows,self.day,lambda *_:True,lambda *_:1)

    def test_digest_mismatch_fails_publish_not_reclassified_stale(self):
        self.rows['MC2'].update(Date_historique=self.day,Statut='CALCULABLE_ZONEBOURSE_VERIFIE')
        with self.assertRaisesRegex(ValueError,'Preuve du cours frais divergente : MC2'):
            price_fn(self.previous,self.rows,self.day,lambda *_:False,lambda *_:1)


if __name__ == '__main__':
    unittest.main()
