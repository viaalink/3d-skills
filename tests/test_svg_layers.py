"""Run svg_layers.py on the example logos and check areas, bounding boxes and batches.

  python3 -m unittest discover tests
"""
import json, math, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "svg-logo-to-3d")

def run(name, *args):
    out = tempfile.mkdtemp()
    p = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "svg_layers.py"),
                        os.path.join(SKILL, "examples", name), "--out", out, *args],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)

class Examples(unittest.TestCase):
    def test_badge(self):
        d = run("badge-v.svg")
        self.assertAlmostEqual(d["layers"][0]["area_mm2"], 100 * 100 - (4 - math.pi) * 15 ** 2, places=2)
        self.assertAlmostEqual(d["fg_area_mm2"], 1644 + math.pi * 64, places=2)
        self.assertEqual(d["step1_batch"]["expect"]["bbox"]["max"], [100.0, 100.0, 4.0])
        self.assertAlmostEqual(d["step2_batch"]["expect"]["volume_mm3"], 42917.55, delta=0.1)

    def test_ring_hole_and_core(self):
        d = run("ring.svg")
        ring = d["layers"][1]["area_mm2"]
        self.assertAlmostEqual(ring, math.pi * (22 ** 2 - 14 ** 2), delta=ring * 0.001)
        self.assertIn("step3_check_parameters", d)

    def test_leaf_single_colour(self):
        d = run("blad.svg")
        self.assertEqual(len(d["layers"]), 1)
        self.assertNotIn("step2_batch", d)
        self.assertEqual(d["step1_batch"]["expect"]["bbox"]["min"][:2], [10.0, 10.0])
        self.assertAlmostEqual(d["step3_check_parameters"]["expect_height_mm"], 6.0)

    def test_width_scales(self):
        d = run("badge-v.svg", "--width", "50")
        self.assertEqual(d["step1_batch"]["expect"]["bbox"]["max"][:2], [50.0, 50.0])

if __name__ == "__main__":
    unittest.main()
