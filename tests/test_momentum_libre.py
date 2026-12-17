import runpy
import unittest
from pathlib import Path
from datetime import date,timedelta

m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'SCRIPTS_ACTIFS/40S_COMPARER_MOMENTUM.py'))
day=date(2026,12,14)

class TestLibre(unittest.TestCase):
    def test_calendar(self):
        def sale(n):
            return dict(date=str(day-timedelta(days=n)),vente='X')
        ok=m['allowed']
        self.assertFalse(ok([sale(6)],'Y',day))
        self.assertTrue(ok([sale(7)],'Y',day))
        self.assertFalse(ok([sale(29)],'X',day))
        self.assertTrue(ok([sale(30)],'X',day))
        self.assertFalse(ok([sale(7),sale(14),sale(21)],'Y',day))

    def test_confirmation_and_execution(self):
        s=dict(seance=None,quantites={str(i):1 for i in range(10)},journal=[],attente=None,serie=0,paire=None)
        def step(n):
            d=day+timedelta(days=n)
            m['advance'](s,d,d+timedelta(days=1),{'0':100,'1':50},['0','1'],str(d-timedelta(days=1)),{'0','1'},.025)
        for n in (0,0,2,3): step(n)
        self.assertEqual(s['serie'],2)
        step(4)
        self.assertTrue(s['attente'])
        step(5)
        self.assertFalse(s['journal'])
        step(7)
        step(7)
        self.assertEqual(len(s['journal']),1)
        self.assertEqual(len(s['quantites']),9)
        self.assertAlmostEqual(s['quantites']['1'],1+97.5/1.025/50)
        self.assertAlmostEqual(s['journal'][0]['frais_eur'],100-97.5/1.025)
