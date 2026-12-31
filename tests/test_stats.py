import math
import os
import random
import tempfile
import unittest
from pathlib import Path

from framebench import compare, load, native_stats, reference


class TestStats(unittest.TestCase):
    def test_known(self):
        self.assertEqual(reference([1]), [1]*5)
        for a,b in zip(reference([3,1,4,2]), [2.5,2.5,3.85,3.97,4]):
            self.assertAlmostEqual(a,b)

    def test_fixture(self):
        r = compare(load('examples/base.csv'),load('examples/early.csv'),30)
        self.assertEqual((r['samples'],r['excluded'],r['mismatches']), (600,90,0))
        self.assertAlmostEqual(r['baseline']['p95_ms'],7.214425)
        self.assertAlmostEqual(r['candidate']['max_ms'],59.468)
        self.assertEqual([g['samples'] for g in r['rounds']], [200]*3)
        self.assertAlmostEqual(r['rounds'][1]['baseline']['pipeline_fps'],168.98223017)
        self.assertEqual(r['baseline']['slowest']['index'],187)

    def test_mismatch(self):
        a = {(0,1):('a','x',1)}
        b = {(0,1):('a','y',2)}
        self.assertEqual(compare(a,b)['first_mismatches'],[(0,1)])

    def test_bad_runs(self):
        a = {(0,1):('a','x',1)}
        for b,n in [({},0),({(0,1):('b','x',1)},0),(a,1),(a,-1)]:
            with self.assertRaises(ValueError):
                compare(a,b,n)

    def test_reordered(self):
        a = {(1,3):('c','c',2),(0,5):('a','a',10),(0,6):('b','b',4),(1,2):('a','a',20)}
        b = dict(reversed(list(a.items())))
        b[1,2] = ('a','ignored',99)
        r = compare(a,b,1)
        self.assertEqual((r['baseline']['mean_ms'],r['mismatches']), (3,0))

    def test_invalid_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 't.csv'
            for body in ['', '0,0,a,0,x','0,0,a,nan,x','0,0,a,inf,x','0,0,a,-1,x',
                         '0,0,a,1,x\n0,0,a,2,y','0,0,a,1,', '0,0,a,1,x,z']:
                p.write_text('round,index,name,total,sha\n'+body)
                with self.assertRaises(ValueError):
                    load(p)

    @unittest.skipUnless(os.getenv('FB_NATIVE'), 'build C library and set FB_NATIVE=1')
    def test_native(self):
        run = native_stats()
        rng = random.Random(17)
        for n in [1,2,3,7,8,100,600,5000]:
            for a in [[3.0]*n,[rng.uniform(.01,400) for _ in range(n)]]:
                expected = reference(a)
                for x,y in zip(run(a),expected):
                    self.assertTrue(math.isclose(x,y,rel_tol=1e-10))
        for a in [[],[0],[-1],[math.inf],[math.nan]]:
            with self.assertRaises(ValueError):
                run(a)
