import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from event_attrition_v5 import gates,funnel,GATES


def row(n=40,p=10000,c=0,valid=True,dd=100000):
    return {"closed":n,"attempts":n+c,"censored":c,
            "observed_shadow_net_cents":p,"path_valid":valid,
            "observed_shadow_cumulative_dd_cents":dd}


class AttritionTests(unittest.TestCase):
    def test_gate_independence_and_censor_only(self):
        base=[row() for _ in range(3)]
        stress=[row(),row(c=1,valid=False),row(valid=False)]
        flags=gates(base,stress)
        self.assertFalse(flags["zero_stress_censors"])
        self.assertTrue(flags["positive_stress_each_contract"])
        r={"rule":{"family":"prior_cash_break"},"baseline":base,"stress":stress}
        f=funnel([r],3)
        self.assertEqual(f["signal_pass"],0)
        self.assertEqual(f["marginal_pass"]["positive_stress_each_contract"],1)
        self.assertEqual(f["by_family"]["prior_cash_break"]["signal_blocked_only_by_censor"],1)

    def test_pass_and_sample_failure(self):
        a={"rule":{"family":"vwap_cross"},"baseline":[row()]*3,"stress":[row()]*3}
        b={"rule":{"family":"vwap_cross"},"baseline":[row()]*3,"stress":[row(n=5)]*3}
        f=funnel([a,b],3)
        self.assertEqual(f["signal_pass"],1)
        self.assertEqual(f["risk_pass"],1)
        self.assertEqual(f["first_failure"][GATES[0]],1)

    def test_prefix_does_not_use_later_contract(self):
        a={"rule":{"family":"vwap_cross"},"baseline":[row()]*4,"stress":[row()]*3+[row(p=-100)]}
        self.assertEqual(funnel([a],3)["risk_pass"],1)
        self.assertEqual(funnel([a],4)["signal_pass"],0)
