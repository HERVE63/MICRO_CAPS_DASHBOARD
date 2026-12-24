import importlib.util
import pathlib
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('publication', ROOT/'SCRIPTS_ACTIFS/40P_PUBLICATION_PRIVEE.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
class Publication(unittest.TestCase):
    def test_allowed(self):
        self.assertTrue(p.allowed('APPLICATION/momentum-data.json'))
        self.assertFalse(p.allowed('DONNEES/EXPERIENCE_MOMENTUM_40.csv'))
        self.assertFalse(p.allowed('DONNEES/ZONEBOURSE_NAVIGATEUR/2026-12-24/X.json'))
        self.assertFalse(p.allowed('../index.html'))
    def test_raw(self):
        self.assertEqual(list(p.raw_keys({'lignes':[{'volume':45}]})),['volume'])
        self.assertEqual(list(p.raw_keys({'lignes':[{'eur':45}]})),[])
    def test_indices(self):
        d={'bilan_momentum':{'seance':'2026-12-23'}}
        self.assertEqual(p.indices(d,None)['depuis_octobre'],[None]*3)
        with self.assertRaises(ValueError):p.indices(d,{'dates':['2026-10-01','2026-12-16','2026-12-22']})
    def test_unique(self):
        self.assertEqual(p.replace_once('x foo y','foo',lambda m:'bar'),'x bar y')
        with self.assertRaises(ValueError):p.replace_once('foo foo','foo',lambda m:'bar')
if __name__=='__main__':unittest.main()
