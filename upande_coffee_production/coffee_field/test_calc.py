from datetime import date

from frappe.tests import UnitTestCase

from upande_coffee_production.coffee_field.calc import (
	berry_estimate,
	block_figures,
	parse_spacing,
	stage_mix,
)


class TestCalc(UnitTestCase):
	def test_block_figures_d7(self):
		# census row D7: 7.54 ha at 2.4 x 1.8 m
		f = block_figures(7.54, 2.4, 1.8, mature=13032, young=1239, infills=1098, dead=1095)
		self.assertEqual(f["expected_per_ha"], 2314.81)
		self.assertAlmostEqual(f["potential"], 17453.7, places=1)
		self.assertEqual(f["total_live"], 15369)
		self.assertEqual(f["capacity"], 16464)
		self.assertEqual(f["missing"], 2085)
		self.assertAlmostEqual(f["spacing_shortfall"], 989.7, places=1)
		self.assertEqual(f["actual_per_ha"], 2038.33)

	def test_parse_spacing(self):
		self.assertEqual(parse_spacing("2.4X1.8"), (2.4, 1.8))
		self.assertEqual(parse_spacing(" 3X1 "), (3.0, 1.0))
		self.assertIsNone(parse_spacing("8x6 ft"))
		self.assertIsNone(parse_spacing(None))
		self.assertIsNone(parse_spacing(2575))

	def test_berry_estimate(self):
		trees = [{"group": g, "primaries": 10, "secondaries": 3, "clusters": 4, "berries_per_cluster": 5}
				 for g in range(1, 11) for _ in range(4)]
		e = berry_estimate(trees, trees_per_ha=2000, total_live=10000, berries_per_kg=550)
		self.assertEqual(e["avg_per_tree"], 600)
		self.assertEqual(e["berries_per_ha"], 1200000)
		self.assertEqual(e["berries_block"], 6000000)
		self.assertEqual(e["kg_block"], 10909.09)

	def test_berry_estimate_group_average(self):
		# group 1 averages 100, group 2 averages 300 -> overall 200; empty groups ignored
		trees = [{"group": 1, "primaries": 1, "secondaries": 1, "clusters": 1, "berries_per_cluster": b} for b in (50, 150)]
		trees += [{"group": 2, "primaries": 1, "secondaries": 1, "clusters": 1, "berries_per_cluster": 300}]
		trees += [{"group": 3}]
		self.assertEqual(berry_estimate(trees, 1, 1, 0)["avg_per_tree"], 200)

	def test_stage_mix_preflower_and_harvested(self):
		fl = [(date(2026, 1, 1), 60)]
		m = stage_mix(fl, date(2026, 3, 1))  # day 59
		self.assertEqual(m["Bean expansion"], 60)
		self.assertEqual(m["Pre-flower"], 40)
		self.assertEqual(sum(m.values()), 100)
		late = stage_mix(fl, date(2026, 10, 28))  # day 300
		self.assertEqual(late["Harvested"], 60)

	def test_stage_mix_caps_at_100(self):
		m = stage_mix([(date(2026, 1, 1), 70), (date(2026, 2, 1), 50)], date(2026, 2, 5))
		self.assertEqual(sum(m.values()), 100)
		self.assertEqual(m["Pre-flower"], 0)
		self.assertEqual(m["Flowering"], 30)

	def test_stage_check_overrides_and_ages(self):
		m = stage_mix([], date(2026, 3, 22), check={"Hardening": 100}, check_date=date(2026, 1, 1))
		self.assertEqual(m["Ripening"], 100)
