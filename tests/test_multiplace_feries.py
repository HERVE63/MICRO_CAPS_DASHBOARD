"""Non-régression de la semaine de Noël : aucune fausse clôture ni transaction."""
import runpy
import unittest
from datetime import date
from pathlib import Path
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
def script(name):return runpy.run_path(str(ROOT/'SCRIPTS_ACTIFS'/name))
class Holidays(unittest.TestCase):
    def test_calendar_actual_sessions(self):
        m=script('40M_MOMENTUM_EXPERIENCE.py')
        from datetime import datetime,timezone
        now=datetime(2026,12,29,12,tzinfo=timezone.utc)
        self.assertEqual(str(m['reference_close']('HSP.L',now)),'2026-12-24')
        self.assertEqual(str(m['reference_close']('FTG.TO',now)),'2026-12-24')
        self.assertEqual(str(m['reference_close']('ALLIX.PA',now)),'2026-12-28')
        self.assertEqual(str(m['reference_close']('IDN',now)),'2026-12-28')
    def test_local_mark_uses_own_date_and_fx(self):
        f=script('40R_SYNTHESE_MOMENTUM.py')['prices_for_session']
        prev={'bilan_momentum':{'seance':'2026-12-23'},'positions':[],
              'comparatif':{'lignes':[{'positions':[dict(ticker='GB',quantite=1,eur=99,date_cours='2026-12-23')]}]}}
        rows={'GB':dict(Date_historique='2026-12-24',Date_cloture_attendue='2026-12-24',
                        Statut='CALCULABLE_ZONEBOURSE_VERIFIE',Cours_devise='80',Devise='GBP')}
        seen=[]
        prices,reports,dates=f(prev,rows,'2026-12-28',lambda *_:True,lambda d,c:seen.append((d,c)) or .8)
        self.assertEqual((prices,reports,dates),({'GB':100},[],{'GB':'2026-12-24'}))
        self.assertEqual(seen,[('2026-12-24','GBP')])
        rows['GB']['Date_cloture_attendue']='2026-12-28'
        prices,reports,dates=f(prev,rows,'2026-12-28',lambda *_:self.fail('No stale evidence'),lambda *_:self.fail('No stale FX'))
        self.assertEqual(prices,{'GB':99})
        self.assertEqual(dates,{'GB':'2026-12-23'})
    def test_rotation_same_currency_requires_same_close(self):
        m=script('40E_EXECUTER_MOMENTUM_VIRTUEL.py')
        pos={str(i) for i in range(10)}
        rows=[dict(Ticker=str(i),Devise='EUR',Date_historique='2026-12-24' if i==9 else '2026-12-28',
              Arbitrage_autorise='OUI',Rang_momentum=i+1,**{k:1 if i==0 else -1 for k in m['KEYS']})
              for i in range(10)]
        self.assertEqual(m['select_pair'](rows,pos)[0]['Ticker'],'8')
    def test_libre_same_local_day_does_not_confirm_or_fill(self):
        advance=script('40S_COMPARER_MOMENTUM.py')['advance']
        pair=['0','1'];valid=set(pair);prices={'0':100,'1':50}
        s=dict(seance='2026-12-23',quantites={str(i):1 for i in range(10)},journal=[],attente=None,serie=1,paire=pair)
        def step(global_day,local_day,prev,dec):
            advance(s,date.fromisoformat(global_day),date.fromisoformat(dec),prices,pair,prev,valid,.025,
                    dict.fromkeys(pair,local_day),local_day)
        step('2026-12-24','2026-12-24','2026-12-23','2026-12-25')
        self.assertEqual(s['serie'],2)
        step('2026-12-28','2026-12-24','2026-12-23','2026-12-29')
        self.assertEqual(s['serie'],2)
        step('2026-12-29','2026-12-29','2026-12-24','2026-12-30')
        self.assertEqual(s['serie'],3)
        self.assertIsNotNone(s['attente'])
        step('2026-12-31','2026-12-30','2026-12-29','2027-01-01')
        self.assertEqual(s['journal'],[])
        self.assertIsNotNone(s['attente'])
        step('2027-01-04','2027-01-04','2026-12-30','2027-01-05')
        self.assertEqual(s['journal'][0]['date'],'2027-01-04')
    def test_jumeau_local_mark_but_no_fill_until_new_session(self):
        fx=runpy.run_path(str(ROOT/'tests/test_40j_jumeau_microcaps.py'))
        seed,snap,dec,following=fx['fixture']()
        evaluate=fx['evaluate']
        ready=evaluate(seed,snap,dec)
        for t in dec['paire']:
            following['cotations'][t].update(seance=snap['seance'],seance_attendue=snap['seance'])
        result=evaluate(ready,following)
        self.assertEqual(result['valides'],40)
        self.assertEqual(result['journal'],[])
        self.assertEqual(result['attente'],ready['attente'])
        self.assertEqual(result['positions'][0]['date_cours'],snap['seance'])
if __name__=='__main__':unittest.main()
