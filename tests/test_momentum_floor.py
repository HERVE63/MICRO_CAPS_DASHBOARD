import unittest
import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[1]/'SCRIPTS_ACTIFS/40E_EXECUTER_MOMENTUM_VIRTUEL.py'
spec = importlib.util.spec_from_file_location('adapter', path)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
executor = adapter.load('10_EXECUTION_MENSUELLE.py')

class FloorTest(unittest.TestCase):
    def test_internal_rotation(self):
        rows = [dict(Ticker=str(i), Devise='CAD', Arbitrage_autorise='OUI',
                     Rang_momentum=i+1, **{k:1 if i==0 else -1 for k in adapter.KEYS})
                for i in range(40)]
        for n in (38, 10, 9):
            pair = adapter.select_pair(rows, {str(i) for i in range(n)})
            self.assertEqual(pair is not None, n>9)
        executor.verifier_plancher(9)
        with self.assertRaises(ValueError):
            executor.verifier_plancher(8)

    def test_coverage_counts_static_cohort(self):
        engine = adapter.load('40M_MOMENTUM_EXPERIENCE.py')
        for n in (34,35):
            rows = [dict(Ticker=str(i), Statut='CALCULABLE_ZONEBOURSE_VERIFIE' if i<n else 'NON_COLLECTE') for i in range(40)]
            self.assertEqual(engine.arbitrage_scope(rows)[1], n==35)
