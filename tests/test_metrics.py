import unittest

from consensuslens.metrics import (analyse_snapshot, diff_reports, effective_n,
                                   gini, hhi, nakamoto, top_share)
from consensuslens.report import to_html, to_markdown


def neuron(uid, *, validator=False, stake=0.0, vtrust=0.0, incentive=0.0,
           dividends=0.0, updated=10, coldkey=None, axon=None, immune=False,
           registered=1000, active=True, name=None):
    return {"uid": uid, "validator_permit": validator,
            "stake_weight": str(stake), "vtrust": vtrust,
            "incentive": incentive, "dividends": dividends,
            "updated_blocks_ago": updated, "coldkey": coldkey or f"ck{uid}",
            "axon": axon, "is_immunity_period": immune,
            "registered_at_block": registered, "active": active, "name": name}


def snapshot(neurons, tempo=100):
    return {"netuid": 999, "name": "TestNet", "as_of_block": 123,
            "as_of_time": "2026-12-20T00:00:00Z",
            "summary": {"tempo_blocks": tempo}, "neurons": neurons,
            "emissions": None}


class TestPrimitives(unittest.TestCase):
    def test_hhi_and_effective_n(self):
        self.assertAlmostEqual(hhi([1, 1, 1, 1]), 0.25)
        self.assertAlmostEqual(effective_n([1, 1, 1, 1]), 4.0)
        self.assertAlmostEqual(effective_n([10, 0, 0]), 1.0)
        self.assertEqual(effective_n([]), 0.0)

    def test_nakamoto(self):
        self.assertEqual(nakamoto([60, 20, 20]), 1)
        self.assertEqual(nakamoto([40, 35, 25]), 2)
        self.assertEqual(nakamoto([25, 25, 25, 25]), 3)  # strictly exceeds 50%

    def test_gini(self):
        self.assertAlmostEqual(gini([1, 1, 1, 1]), 0.0)
        self.assertGreater(gini([0, 0, 0, 10]), 0.7)
        self.assertEqual(gini([]), 0.0)
        self.assertEqual(gini([0, 0]), 0.0)

    def test_top_share(self):
        self.assertAlmostEqual(top_share([50, 30, 20], 1), 0.5)
        self.assertAlmostEqual(top_share([50, 30, 20], 5), 1.0)


class TestAnalyse(unittest.TestCase):
    def test_cloning_and_oligarchy_flags(self):
        neurons = [
            neuron(0, validator=True, stake=60, vtrust=0.999985, dividends=0.6),
            neuron(1, validator=True, stake=30, vtrust=0.999985, dividends=0.3),
            neuron(2, validator=True, stake=10, vtrust=0.91, dividends=0.1),
            neuron(3, validator=True, stake=5, vtrust=0.88, dividends=0.05),
        ] + [neuron(10 + i, incentive=0.1) for i in range(10)]
        # stakes 60/30/10/5 -> top validator alone exceeds 50%
        r = analyse_snapshot(snapshot(neurons))
        self.assertEqual(r["validator_concentration"]["nakamoto_50"], 1)
        self.assertAlmostEqual(
            r["cloning_signal"]["largest_identical_cluster_stake_share"],
            90 / 105)
        codes = {f["code"] for f in r["flags"]}
        self.assertIn("vtrust_saturation", codes)
        self.assertIn("validator_oligarchy", codes)
        self.assertLess(r["health"]["score"], 65)

    def test_healthy_subnet_scores_high(self):
        neurons = [
            neuron(i, validator=True, stake=10, vtrust=0.90 + i * 0.004,
                   dividends=0.05, updated=20)
            for i in range(20)
        ] + [neuron(100 + i, incentive=0.01) for i in range(100)]
        r = analyse_snapshot(snapshot(neurons))
        self.assertGreater(r["health"]["score"], 80)
        self.assertEqual(r["health"]["grade"], "A")

    def test_stale_and_earning(self):
        neurons = [
            neuron(0, validator=True, stake=50, vtrust=0.9, dividends=0.5,
                   updated=10_000),
            neuron(1, validator=True, stake=50, vtrust=0.8, dividends=0.5,
                   updated=5),
        ]
        r = analyse_snapshot(snapshot(neurons, tempo=100))
        self.assertAlmostEqual(
            r["validator_freshness"]["stale_stake_share_5_tempo"], 0.5)
        self.assertEqual(len(r["validator_freshness"]["earning_but_stale"]), 1)

    def test_coldkey_and_axon_clusters(self):
        neurons = [neuron(0, validator=True, stake=10, vtrust=0.9)]
        for i in range(6):
            neurons.append(neuron(10 + i, incentive=0.1, coldkey="fleet",
                                  axon=f"203.0.113.{10 + i}:9000"))
        neurons += [neuron(50 + i, incentive=0.01) for i in range(10)]
        r = analyse_snapshot(snapshot(neurons))
        self.assertEqual(r["clusters"]["miner_coldkey"][0]["size"], 6)
        self.assertEqual(r["clusters"]["miner_axon_slash24"][0]["size"], 6)
        self.assertIn("coldkey_cluster", {f["code"] for f in r["flags"]})

    def test_empty_subnet_does_not_crash(self):
        r = analyse_snapshot(snapshot([]))
        self.assertEqual(r["neurons"], 0)
        self.assertIn("health", r)

    def test_reports_render(self):
        neurons = [neuron(0, validator=True, stake=10, vtrust=0.9, name="Val <One>"),
                   neuron(1, incentive=0.5)]
        r = analyse_snapshot(snapshot(neurons))
        md = to_markdown(r)
        self.assertIn("ConsensusLens", md)
        self.assertIn("Health score", md)
        page = to_html(r)
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("Val &lt;One&gt;", page)  # names are escaped

    def test_diff(self):
        a = analyse_snapshot(snapshot(
            [neuron(0, validator=True, stake=100, vtrust=0.9)]))
        b = analyse_snapshot(snapshot(
            [neuron(i, validator=True, stake=10, vtrust=0.9 + i * 0.001)
             for i in range(10)]))
        d = diff_reports(a, b)
        self.assertGreater(d["effective_validators"]["delta"], 0)


if __name__ == "__main__":
    unittest.main()
