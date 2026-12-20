"""Write the eased configs derived from medium_h.json (medium_h.json itself is never edited).

    python prototype/experiments/make_eased_configs.py

medium_h_eased.json      main candidate: all easings together (docs/design/own_margins_test.md)
eased_tests/B_margins    clearance + route margin only
eased_tests/U_unseen     unseen-space rules + unknown-top margin only
eased_tests/E_step1|E_nosweep   main candidate + second_search step_m 1.0 / sweep off
Every key is read by integration.py today; truth_gate.contact_only_m is the new default-off flag.
"""
import copy
import json
from pathlib import Path

C = Path(__file__).resolve().parents[1] / "config"
base = json.loads((C / "medium_h.json").read_text(encoding="utf-8"))
ALLOW = 0.05     # contact threshold / nominal clearance: the sensor-error allowance itself comes from planner_skin_margin


def margins(c):
    c["crane"]["min_clearance_m"] = ALLOW
    c["ground"]["head_clearance"]["min_clearance_m"] = ALLOW
    c["coverage_planner"]["ground_head_margin_m"] = 0.0     # planner_skin_margin keeps cell half-diagonal + audit error
    c["routing"]["margin_m"] = ALLOW
    c["truth_gate"] = {"contact_only_m": ALLOW,
                       "note": "default-off flag: a near miss under crane/ground min_clearance_m is a warning (counted), "
                               "only a clearance under contact_only_m fails the mission; the simulator stop uses it too"}


def unseen(c):
    c["coverage_planner"]["unseen_space_rule"] = False        # no 'head in never-seen-free space' eye rule
    c["routing"]["unseen_space_legs"] = False                 # no unseen-space refusal on legs (this also ends the probe)
    c["routing"]["unknown_top_margins_m"] = [0.3, 1.0]        # sensor-error scale first, one retry


def sep(c):
    c["unit_separation"]["min_center_m"] = 0.5
    c["unit_separation"]["gap_m"] = 0.05


def step1(c):
    c["second_search"]["step_m"] = 1.0


def nosweep(c):
    c["second_search"]["enabled"] = False


def write(name, fns):
    c = copy.deepcopy(base)
    for f in fns:
        f(c)
    c["coverage_planner"] = {k: v for k, v in c["coverage_planner"].items() if v is not None}
    c["_eased"] = {"from": "medium_h.json", "easings": [f.__name__ for f in fns]}
    p = C / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(c, indent=1), encoding="utf-8")
    print("wrote", p)


write("medium_h_eased.json", [margins, unseen, sep])
write("eased_tests/B_margins.json", [margins])
write("eased_tests/U_unseen.json", [unseen])
write("eased_tests/E_step1.json", [margins, unseen, sep, step1])
write("eased_tests/E_nosweep.json", [margins, unseen, sep, nosweep])

def tls(c):
    """Apply the medium_h -> medium_h_tls.json difference (tls_in_cloud, ground stations) on top of c."""
    t = json.loads((C / "medium_h_tls.json").read_text(encoding="utf-8"))

    def merge(dst, a, b):
        for k in b:
            if a.get(k) != b[k]:
                if isinstance(b[k], dict) and isinstance(dst.get(k), dict) and isinstance(a.get(k), dict):
                    merge(dst[k], a[k], b[k])
                else:
                    dst[k] = copy.deepcopy(b[k])
    merge(c, base, t)


write("medium_h_eased_tls.json", [margins, unseen, sep, step1, tls])
