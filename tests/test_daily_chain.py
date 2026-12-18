import importlib.util
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from zoneinfo import ZoneInfo

path = Path(__file__).resolve().parents[1]/'SCRIPTS_ACTIFS/40D_CHAINE_QUOTIDIENNE.py'
spec = importlib.util.spec_from_file_location('daily', path)
daily = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily)


class TestDaily(unittest.TestCase):
    def test_weekly_once_including_no_trade(self):
        self.assertTrue(daily.weekly_due(date(2026,12,22), []))
        for status in ['EXECUTEE', 'SANS_ROTATION']:
            self.assertFalse(daily.weekly_due(date(2026,12,22), [dict(date='2026-12-22',statut=status)]))
        self.assertTrue(daily.weekly_due(date(2026,12,29), [dict(date='2026-12-22')]))
        self.assertFalse(daily.weekly_due(date(2026,12,18), []))

    def test_insufficient_data_never_exports_or_changes_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            daily.write(root/'CONFIG/CHAINE_MOMENTUM_QUOTIDIENNE.json',dict(branche='repair/microcaps-chain-20261030',autorisation_virtuelle=True))
            daily.write(root/'DONNEES/MOMENTUM_LIBRE.json',{})
            for name in ['COHORTE_MICRO_CAPS_T0.csv','ETAT_INITIAL_PORTEFEUILLE_GERE.csv','JOURNAL_ARBITRAGES_GERE.csv']:
                (root/'DONNEES'/name).write_text('immuable')
            fake = SimpleNamespace(main=lambda *a: dict(arbitrage_autorise=False,lectures_exploitables=34))
            with patch.object(daily,'load',return_value=fake), self.assertRaisesRegex(ValueError,'35/40'):
                daily.main(root, datetime(2026,12,22,9,tzinfo=ZoneInfo('Europe/Paris')))
            self.assertEqual((root/'DONNEES/JOURNAL_ARBITRAGES_GERE.csv').read_text(),'immuable')
            self.assertFalse((root/'SORTIE_QUOTIDIENNE').exists())

    def test_missing_c_does_not_restart_experiment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            daily.write(root/'CONFIG/CHAINE_MOMENTUM_QUOTIDIENNE.json',dict(branche='repair/microcaps-chain-20261030',autorisation_virtuelle=True))
            with self.assertRaisesRegex(ValueError,'aucune réinitialisation'):
                daily.main(root)


if __name__ == '__main__':
    unittest.main()
