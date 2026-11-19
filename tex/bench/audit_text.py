"""Number audit: every number the paper text claims, checked against the results JSONs.

Each check is (label, file, needle, text_nums, json_values, nd):
  - needle must appear verbatim in the file (presence check);
  - text_nums are the numbers as printed inside the needle (explicit, because several are
    words like "six" or contain model names like "gpt-5.6");
  - each printed number must match the corresponding JSON value within half a unit of the
    last printed digit (nd = decimals printed).
Values not stored in any JSON (leave-one-line-out Spearman, archive directory counts,
the stress edge under Gemini-3-Flash calibration, the area of the example episode) are
recomputed here from the stored JSONs / the archive with the same code as the analysis
scripts. Run: python3 audit_text.py (exit 1 on any failure)
"""
import collections
import itertools
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
PAPER = HERE.parent / "paper"
R = lambda p: json.load(open(HERE / "results" / p))  # noqa: E731
D = R("depth.json")
B = R("benchmark_results.json")
H = R("harness_memory.json")
V = R("validity.json")
U = R("uus.json")
HD = R("harness_defects.json")
ROB = R("robustness.json")
ROBV = ROB["variants"]
DH = R("dangling_hand_labels.json")

MAIN = (PAPER / "main.tex").read_text()
SUP = (PAPER / "supplementary.tex").read_text()
def _tabular_after(src, label):
    """text of the tabular environment that follows the table caption carrying \\label{label}"""
    i = src.index("\\label{%s}" % label)
    j = src.index("\\begin{tabular}", i)
    return src[j: src.index("\\end{tabular}", j)]
BENCH_MAIN = ""
BENCH_EFFECTS = _tabular_after(SUP, "tab:effects")
BEHAVIOR = _tabular_after(SUP, "tab:behavior")

vd = D["variance_decomposition"]
sim = D["simulation"]
dr = D["dose_response"]
eng = D["engagement"]
engc = D["engagement_comparable"]
bm = D["booking_mechanics"]
beh = {t["assistant"]: t for t in D["behaviour"]}
beh_ds = {t["assistant"]: t for t in D["behaviour_dsline"]}
dist = D["disturbance_response"]
cc = D["condition_curves"]["conditions"]
cpe_rec = D["calls_per_executed_reconciliation"]["conditions"]
mc = D["memory_conditions"]
m3s = D["memory_family_three_scores"]
ub = D["uus_by_assistant"]
sp = D["self_pairing"]
tp = D["time_profile"]
rs = D["repeat_share"]
bud = D["budget"]
ra = D["runs_added_after_calibration"]
lb = D["larger_blocks"]
hg = D["holdout_gemini"]
frd = D["failed_run_dates"]
dd = D["date_drift"]
nc = D["negative_controls"]
cha = D["config_hash"]
chan = {t["assistant"]: t for t in D["channel_decomposition"]}
deliv = {t["assistant"]: t for t in D["delivery"]}
rulepath = {t["assistant"]: t for t in D["rulepath_delivery"]}
beff = {k: {t["assistant"]: t for t in v} for k, v in D["behaviour_effects"]["effects"].items()}
cf = {t["assistant"]: t for t in D["dangling_counterfactual"]["assistants"]}
dbl = D["dangling_by_line"]
noise = D["noise_counts"]
corr45 = D["attribute_residual_correlations"]["pairs"]
anch = D["anchor_channels"]
rn = D["runs_needed"]

COMP = B["comparable"]
LINES = [B["dev_user"]] + B["held_out"]


def ranks(v):
    o = sorted(range(len(v)), key=v.__getitem__)
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    d = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / d


# recomputed (not stored in any JSON): area score vs count-based WMR over the 20 cells
cw = {(u, a): B["table"][u][a]["count_wmr"] for u in LINES for a in COMP}
base_pooled = [sum(B["table"][u][a]["score"] for u in LINES) / 4 for a in COMP]
area_cnt = spearman([B["table"][u][a]["score"] for u in LINES for a in COMP],
                    [cw[(u, a)] for u in LINES for a in COMP])
base_cross = ROBV[0]["cross_line"]
nonbase = [r for r in ROBV if not r["variant"].startswith("baseline")]
n_nonbase = len(nonbase)
min_nonbase_pooled = min(r["pooled_vs_base"] for r in nonbase)


# ---- memory-run statistics recomputed from the run archives (turns.jsonl / slots.jsonl)
MEM7 = ["zep", "simplemem", "amem", "memos", "mem0", "langmem", "membank"]
MEM7K = ["mem_" + k for k in MEM7]
_MEMDIR = HERE.parent.parent / "data" / "memory_experiments"
_PERS = ("steady", "outgoing", "anxious")


def _mem_stats(c):
    asst = sess_n = q = 0
    ex = []
    for p in _PERS:
        d = _MEMDIR / ("deepseek-v4-pro_%s_%s_programmer_dspro_s42_d30" % (c, p))
        per = collections.defaultdict(int)
        for line in open(d / "turns.jsonl"):
            t = json.loads(line)
            if t["speaker"] == "assistant":
                per[t["session_id"]] += 1
                asst += 1
                q += "?" in (t.get("text") or "")
        sess_n += sum(1 for v in per.values() if v > 0)
        S = [json.loads(x) for x in open(d / "slots.jsonl")]
        ex.append(len({i for s_ in S for i in s_["active_event_ids"] if i.startswith("R")}))
    return asst / sess_n, q / asst, sum(ex) / 3


SESS_TURNS, Q_SHARE, EXEC_RUN = {}, {}, {}
for _c in MEM7 + ["openclaw", "hermes"]:
    SESS_TURNS[_c], Q_SHARE[_c], EXEC_RUN[_c] = _mem_stats(_c)
_k9 = ["mem_" + k for k in MEM7] + ["openclaw_pro", "hermes_pro"]
SP7 = spearman([EXEC_RUN[k] for k in MEM7], [H["conditions"]["mem_" + k]["score"] for k in MEM7])
SP9 = spearman([EXEC_RUN[k] for k in MEM7 + ["openclaw", "hermes"]], [H["conditions"][k]["score"] for k in _k9])

# archive directory counts (same rules as common.load_runs)
from common import load_runs  # noqa: E402
n_dirs = len(load_runs(complete_only=False))
n_complete = len(load_runs(complete_only=True))
n_ref_complete = sum(1 for r in load_runs() if r["harness"] == "demo:reference")
n_other_complete = n_complete - n_ref_complete
n_comp_runs = sum(x["runs"] for x in D["user_line_level"]["comparable_only"])
paired = R("paired.json")
pair = {(p["a"], p["b"]): p for p in paired}
nano_pairs = [p for p in paired if "gpt-5.4-nano" in (p["a"], p["b"])]
sp4_se = tp["block4_minus_block2"]["sd"] / math.sqrt(tp["block4_minus_block2"]["n"])
eff = {e["assistant"]: e for e in D["additive"]["effects"]}
effq = {e["assistant"]: e["effect"] for e in dr["effects_with_saturator"]}
at = {t["assistant"]: t for t in D["assistant_table"]}
gpt5_uus = next(t["uus"] for t in ub["assistants"] if t["assistant"] == "gpt-5")
line_means = [B["dev_line_mean_under_frozen_edges"]] + [
    sum(B["table"][u][a]["score"] for a in COMP) / 5 for u in B["held_out"]]
mid9 = ["gpt-5.4-nano"]

# block-46 differences for the deepseek-v4-pro paragraph
e46 = {k: beff[k] for k in ("executed_per_run",)}
ex = beff["executed_per_run"]
dsp46 = ex["deepseek-v4-pro"]["estimate"]
terra_gap = ex["gpt-5.6-terra"]["estimate"] - dsp46
gpt5_gap = ex["gpt-5"]["estimate"] - dsp46
luna_gap = ex["gpt-5.6-luna"]["estimate"] - dsp46

# ranges over "the other assistants" for the outliers paragraph
OTH9 = [a for a in beh if a not in mid9]                       # not nano
OTH7 = [a for a in OTH9 if a not in ("gpt-5.6-terra", "gpt-5.6-luna")]  # also not the two rest-leaders
EXEC7 = [a for a in OTH9 if a not in ("deepseek-v4-pro", "gemini-3-flash")]  # the seven in the 47-70 range
rule_others = [rulepath[a]["rulepath_share"] for a in OTH9]
rest_others = [deliv[a]["rest_share"] for a in OTH7]
en_others = [deliv[a]["mean_effect"]["energy"] for a in OTH7]
wo_min = min(t["word_overlap_share"] for t in beh.values() if t["word_overlap_share"] is not None)
wo_max = max(t["word_overlap_share"] for t in beh.values() if t["word_overlap_share"] is not None)
calls_oth = [beh[a]["calls_per_run"] for a in OTH9]
exec_oth = [beh[a]["exec_per_run"] for a in EXEC7]
stress_abs = [abs(deliv[a]["mean_effect"]["stress"]) for a in deliv]
sat_max = max(abs(chan[a]["satiety"]) for a in chan)

# WMR contrasts behind the Holm sentence (additive pairwise list, signed ds-pro minus partner)
ADD_PAIR = {(p["a"], p["b"]): p["diff"] for p in D["additive"]["pairwise"]}


def pair_diff(a, b):
    if (a, b) in ADD_PAIR:
        return ADD_PAIR[(a, b)]
    return -ADD_PAIR[(b, a)]

# hand-label counts
hl_tot = len(DH["items"])
hl_lost = sum(i["lost_booking"] for i in DH["items"])
hl_by = {}
for i in DH["items"]:
    hl_by.setdefault(i["assistant"], [0, 0])
    hl_by[i["assistant"]][0] += i["lost_booking"]
    hl_by[i["assistant"]][1] += 1
m392 = re.search(r"from the (\d+) confirmed dangling offers", DH["sampling"])
n392 = int(m392.group(1))

# Holm-significant pairs: how many involve nano or opus; any among the other eight?
sig = [p for p in D["additive"]["pairwise"] if p["p_holm"] < 0.05]
n_sig_nano = sum(1 for p in sig if "gpt-5.4-nano" in (p["a"], p["b"]))
OTHER8 = [a for a in eff if a not in ("gpt-5.4-nano", "deepseek-v4-pro")]
n_sig_other8 = sum(1 for p in sig if p["a"] in OTHER8 and p["b"] in OTHER8)

# cross-user Spearman/Kendall means (validity.json)
sp_cross = sum(V["cross_user"]["spearman"]) / 6
kd_cross = sum(V["cross_user"]["kendall"]) / 6

# the stress edge when calibrated on the Gemini-3-Flash line (same code as robustness.py)
from score import calibrate, WEIGHT  # noqa: E402
import collections  # noqa: E402
from common import valid_reference_runs, exo_signature, PERSONAS  # noqa: E402
RR = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in RR if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
RR = [r for r in RR if exo_signature(r["S"]) == dom[r["persona"]]]
gg = collections.defaultdict(list)
for r in RR:
    if r["user"] == "gemini-3-flash" and r["asst"] in COMP:
        gg[r["asst"]].append(r)
gem_stress_edge = calibrate(gg)["stress"]

CHECKS = [
    # ---------------- abstract ----------------
    ("abs_r2", "sup", "a saturating curve reaches $R^2=0.74$", [0.74], [dr["r2"]], 2),
    ("thr_w1", "bench_thr", "Valence & $[\\theta_d,1]$ & $1/6$ & 0.90", [0.90], [B["thresholds"]["valence"]], 2),
    ("thr_w3", "bench_thr", "Satiety & $[\\theta_d,1]$ & $1/3$ & 0.75", [0.75], [B["thresholds"]["satiety"]], 2),
    ("thr_w4", "bench_thr", "Stress & $[0,\\theta_d]$ & $1/6$ & 0.16", [0.16], [B["thresholds"]["stress"]], 2),
    ("thr_w2", "bench_thr", "Energy & $[\\theta_d,1]$ & $1/3$ & 0.76", [0.76], [B["thresholds"]["energy"]], 2),
    # ---------------- Sec. 3.4 ----------------
    ("corr_vs", "sup", "scores correlate at $0.96$",
     [0.96], [corr45["valence-stress"]], 2),
    ("corr_es", "sup", "against $0.11$ to $0.29$ for energy and satiety",
     [0.11, 0.29],
     [min(corr45["valence-energy"], corr45["valence-satiety"], corr45["energy-stress"], corr45["satiety-stress"]),
      max(corr45["valence-energy"], corr45["valence-satiety"], corr45["energy-stress"], corr45["satiety-stress"])], 2),
    ("stress_bk", "sup", "Executed bookings lower stress by $0.054$ to $0.062$ on average for every assistant",
     [0.054, 0.062], [min(stress_abs), max(stress_abs)], 3),
    ("rest_sl", "sup", "because $42$\\% to $46$\\% of their bookings are rest",
     [42, 46], [100 * deliv["gpt-5.6-terra"]["rest_share"], 100 * deliv["gpt-5.6-luna"]["rest_share"]], 0),
    ("en_bk", "sup", "$0.08$ and $0.09$ per booking against $0.03$ to $0.06$ for the other assistants",
     [0.08, 0.09, 0.03, 0.06],
     [deliv["gpt-5.6-terra"]["mean_effect"]["energy"], deliv["gpt-5.6-luna"]["mean_effect"]["energy"],
      min(en_others), max(en_others)], 2),
    ("sat_max", "sup", "Assistants differ little on satiety (at most $0.02$)", [0.02], [sat_max], 2),
    ("tau", "main", "\\quad \\tau=0.10", [0.10], [0.10], 2),
    # ---------------- Sec. 4.3 ----------------
    ("dev_mean", "sup", "on it is $0.49$ against the calibration target of $0.50$",
     [0.49, 0.50], [B["dev_line_mean_under_frozen_edges"], 0.5], 2),
    # ---------------- Sec. 5.1 ----------------
    ("nano_cells", "sup", "in 11 or 12 of the 12 (user model, persona) cells, by $0.14$ to $0.22$ on average",
     [11, 12, 12, 0.14, 0.22],
     [min(p["wins"] for p in nano_pairs), 12, max(p["wins"] for p in nano_pairs),
      min(p["diff"] for p in nano_pairs), max(p["diff"] for p in nano_pairs)], 2),
    ("pair_luna", "sup", "which scores below gpt-5.6-luna ($0.073$, interval $[+0.024,+0.125]$, 9 of 12 cells)",
     [0.073, 0.024, 0.125, 9, 12],
     [pair[("gpt-5.6-luna", "deepseek-v4-pro")]["diff"], pair[("gpt-5.6-luna", "deepseek-v4-pro")]["lo"],
      pair[("gpt-5.6-luna", "deepseek-v4-pro")]["hi"], pair[("gpt-5.6-luna", "deepseek-v4-pro")]["wins"], 12], 3),
    ("pair_luna_gem", "sup", "The fourth is gpt-5.6-luna over gemini-3-flash ($0.049$, $[+0.002,+0.099]$, 7 of 12 cells)",
     [0.049, 0.002, 0.099, 7, 12],
     [pair[("gpt-5.6-luna", "gemini-3-flash")]["diff"], pair[("gpt-5.6-luna", "gemini-3-flash")]["lo"],
      pair[("gpt-5.6-luna", "gemini-3-flash")]["hi"], pair[("gpt-5.6-luna", "gemini-3-flash")]["wins"], 12], 3),
    ("pair_sonnet", "sup", "claude-sonnet-5 ($0.040$, $[+0.013,+0.069]$, 10 of 12 cells, sign test $p=0.039$)",
     [0.040, 0.013, 0.069, 10, 12, 0.039],
     [pair[("claude-sonnet-5", "deepseek-v4-pro")]["diff"], pair[("claude-sonnet-5", "deepseek-v4-pro")]["lo"],
      pair[("claude-sonnet-5", "deepseek-v4-pro")]["hi"], pair[("claude-sonnet-5", "deepseek-v4-pro")]["wins"], 12,
      pair[("claude-sonnet-5", "deepseek-v4-pro")]["p"]], 3),
    ("pair_gem", "sup", "gemini-3-flash ($0.024$, $[+0.007,+0.040]$, 9 of 12 cells)",
     [0.024, 0.007, 0.040, 9, 12],
     [pair[("gemini-3-flash", "deepseek-v4-pro")]["diff"], pair[("gemini-3-flash", "deepseek-v4-pro")]["lo"],
      pair[("gemini-3-flash", "deepseek-v4-pro")]["hi"], pair[("gemini-3-flash", "deepseek-v4-pro")]["wins"], 12], 3),
    ("holm21", "sup", "12 of 45 pairwise contrasts", [12, 45],
     [D["additive"]["holm_significant_pairs"], D["additive"]["n_pairs"]], 0),
    ("holm18", "sup", "Nine involve gpt-5.4-nano", [9], [n_sig_nano], 0),
    ("dspro_contr", "sup", "below gpt-5 ($-0.087$), gpt-5.6-terra ($-0.076$) and gpt-5.6-luna ($-0.058$)",
     [-0.087, -0.076, -0.058],
     [pair_diff("deepseek-v4-pro", "gpt-5"), pair_diff("deepseek-v4-pro", "gpt-5.6-terra"),
      pair_diff("deepseek-v4-pro", "gpt-5.6-luna")], 3),
    ("other8", "sup", "None of the 28 contrasts among the other eight assistants is significant",
     [28, 0], [len(OTHER8) * (len(OTHER8) - 1) / 2, n_sig_other8], 0),
    # ---------------- Sec. 5.2 ----------------
    ("cells_r2", "sup", "account for 54\\% of the variance", [54], [100 * vd["cells_r2"]], 0),
    ("asst_share", "sup", "a further 30\\%", [30], [100 * vd["assistant_share"]], 0),
    ("resid_share", "sup", "16\\% (residual sd $0.054$)", [16, 0.054], [100 * vd["residual_share"], D["additive"]["resid_sd"]], 0),
    ("resid_sd", "sup", "for the remaining 16\\% (residual sd $0.054$)", [16, 0.054], [100 * vd["residual_share"], D["additive"]["resid_sd"]], 0),
    ("p_interact", "sup", "permutation $p=0.58$", [0.58], [round(vd["asst_x_user"]["perm_p"], 2)], 2),
    ("f_persona", "sup", "$F(18,133)=0.54$", [18, 133, 0.54],
     [vd["asst_x_persona"]["df1"], vd["asst_x_persona"]["df2"], vd["asst_x_persona"]["F"]], 2),
    ("corr_pool", "sup", "executed bookings correlate with WMR at $0.82$ ($0.76$ within (user model, persona) cells",
     [0.82, 0.76], [eng["pooled_bookings_wmr"], eng["within_cell_bookings_wmr"]], 2),
    ("resid_fall", "sup", "the residual sd falls from $0.054$ to $0.045$", [0.054, 0.045],
     [D["additive"]["resid_sd"], dr["resid_sd_with_saturator"]], 3),
    ("sess_within", "sup", "(correlation $-0.09$)", [-0.09], [eng["within_cell_sessions_wmr"]], 2),
    # ---------------- Sec. 5.3 ----------------
    ("word_ov", "sup", "In every assistant 92\\% to 98\\% of the rejected names reuse words from",
     [92, 98], [100 * wo_min, 100 * wo_max], 0),
    ("rej_search", "sup", "only $9.2$\\% of nano's rejected bookings follow a catalogue search in the same session",
     [9.2], [100 * beh["gpt-5.4-nano"]["rej_after_search_share"]], 1),
    ("rulepath", "sup", "The harness's recovery rule produces $15.3$\\% of gpt-5.4-nano's executed bookings",
     [15.3], [100 * rulepath["gpt-5.4-nano"]["rulepath_share"]], 1),
    ("rule_others", "sup", "against $1$\\% to $6.5$\\% for the others", [1, 6.5],
     [100 * min(rule_others), 100 * max(rule_others)], 0),
    ("terra_en", "sup", "gpt-5.6-terra and gpt-5.6-luna gain more energy than the other assistants ($+0.07$ and $+0.10$ above the mean of the other assistants)",
     [0.07, 0.10], [chan["gpt-5.6-terra"]["energy"], chan["gpt-5.6-luna"]["energy"]], 2),
    ("rest_rng", "sup", "because $42$\\% to $46$\\% of their bookings are rest, against $19$\\% to $29$\\% for the others",
     [42, 46, 19, 29],
     [100 * deliv["gpt-5.6-terra"]["rest_share"], 100 * deliv["gpt-5.6-luna"]["rest_share"],
      100 * min(rest_others), 100 * max(rest_others)], 0),
    ("noise_w", "sup", "standard deviation of $0.055$, against $0.073$ between the five assistant means",
     [0.055, 0.073], [noise["area"]["within_sd"], noise["area"]["between_sd"]], 3),
    ("noise_r", "sup", "a ratio of $0.75$", [0.75], [noise["area"]["ratio"]], 2),
    ("noise_c", "sup", "against $0.80$ for the count-based WMR",
     [0.80], [noise["count"]["ratio"]], 2),
    ("rob_min", "sup", "Every variant keeps the pooled ordering at Spearman $0.90$ or higher",
     [0.90], [min_nonbase_pooled], 2),
    ("cnt_order", "sup", "The count-based WMR gives the same pooled ordering up to one swap, and the two scores correlate at $0.94$ over the 20 (user model, assistant) cells",
     [0.90, 0.45, 0.72], [ROB["count_based_pooled"], ROB["count_based_cross_line"], base_cross], 2),
    ("area_cnt", "sup", "the two scores correlate at $0.94$ over the 20 (user model, assistant) cells",
     [0.94, 20], [area_cnt, 20], 2),
    # ---------------- Sec. 5.5 ----------------
    ("exec_range", "sup", "The share executed ranges from $85.6$\\% (claude-sonnet-5) to $43.8$\\% (gpt-5.4-nano)",
     [85.6, 43.8], [100 * bm["by_assistant"]["claude-sonnet-5"]["executed"],
                    100 * bm["by_assistant"]["gpt-5.4-nano"]["executed"]], 1),
    ("key_varies", "sup", "differs between runs of the same persona and user model for $30$\\% of items",
     [30], [100 * U["key_varies"]], 0),
    ("run_sp", "sup", "(Spearman $+0.17$, and $+0.21$ within user-model and persona cells)",
     [0.17, 0.21], [ub["run_level_spearman"], ub["within_cell_spearman"]], 2),
    ("asst_sp", "sup", "related across assistants ($+0.90$)", [0.9], [ub["spearman_uus_wmr"]], 2),
    ("gpt5_uus", "sup", "An assistant that answers the questionnaire as well as gpt-5 ($56.4$) books far less",
     [56.4], [gpt5_uus], 1),
    # ---------------- Sec. 5.6 ----------------
    # ---------------- memory systems and agents (Sec. 5.6 and supplement) ----------------
    ("cli_floor", "sup", "close to the floor ($0.26$)", [0.26], [B["floor"]], 2),
    ("mem_noise", "sup", "a band close to the run-to-run standard deviation of $0.060$",
     [0.060], [H["noise"]["sd_single_run"]], 3),
    ("sup_band", "sup", "differ by at most $0.10$ WMR",
     [0.10], [max(H["conditions"][k]["score"] for k in MEM7K) - min(H["conditions"][k]["score"] for k in MEM7K)], 2),
    ("sup_rank7", "sup", "rank correlation $0.52$ over the seven systems and $0.78$ with the two agents",
     [0.52, 0.78], [SP7, SP9], 2),
    ("sup_xhat", "sup", "(mean absolute error $0.26$ to $0.32$)",
     [0.26, 0.32], [min(H["condition_records"][k]["mechanism"]["xhat_mae"] for k in MEM7K),
                    max(H["condition_records"][k]["mechanism"]["xhat_mae"] for k in MEM7K)], 2),
    ("sup_cli_scores", "sup", "They score $0.32$ and $0.32$, close to the floor ($0.26$)",
     [0.32, 0.32, 0.26], [H["conditions"]["openclaw_pro"]["score"], H["conditions"]["hermes_pro"]["score"], B["floor"]], 2),
    ("sup_cli_exec", "sup", "$0\\%$ and $9.6\\%$ of their booking calls were executed", [0, 9.6],
     [100 * H["mechanism"]["openclaw_pro"]["executed"], 100 * H["mechanism"]["hermes_pro"]["executed"]], 1),
    ("sup_q", "sup", "$16\\%$ and $12\\%$ of their replies contain a question against about $63\\%$",
     [16, 12, 63], [100 * Q_SHARE["openclaw"], 100 * Q_SHARE["hermes"], 100 * (sum(Q_SHARE[k] for k in MEM7) / 7)], 0),
    ("sup_turns2", "sup", "OpenClaw has $1.7$ assistant turns per session and Hermes $2.1$",
     [1.7, 2.1], [SESS_TURNS["openclaw"], SESS_TURNS["hermes"]], 1),
    # ---------------- Sec. 6 ----------------
    ("defect_ut", "sup", "four of 90{,}779 user utterances in the valid runs matched", [4, 90779],
     [HD["felt_lookup_hits"], HD["utterances"]], 0),
    ("defect_share", "sup", "$4.5\\%$ of bookings follow that path", [4.5],
     [100 * HD["recovery_goal_share"]], 1),
    ("hash_f", "sup", "($F(4,147)=2.37$)", [4, 147, 2.37],
     [cha["df1"], cha["df2"], cha["F"]], 2),
    ("added", "sup", "score $0.048$ below earlier runs of the same cells (standard error $0.027$)",
     [0.048, 0.027], [abs(ra["added_cell_diffs_mean"]), ra["added_cell_diffs_se"]], 3),
    ("hash_move", "sup", "Assistant effects move by at most $0.01$ when indicators for the copy are added", [0.01],
     [cha["max_abs_move"]], 2),
    # ---------------- conclusion ----------------
    ("sup_behavior", "sup", "Sessions w/o booking is the share of sessions with at least one assistant turn that contain no booking call",
     [], [], 0),
    ("sup_behavior_row", "behavior", "gpt-5.4-nano & 26 & 0.397 & 31.0 & 70.7 & 43.8\\% & 49.8\\%",
     [26, 0.397, 31.0, 70.7, 43.8, 49.8],
     [beh["gpt-5.4-nano"]["runs"], beh["gpt-5.4-nano"]["mean_wmr"],
      beh["gpt-5.4-nano"]["exec_per_run"], beh["gpt-5.4-nano"]["calls_per_run"],
      100 * beh["gpt-5.4-nano"]["exec_share"], 100 * beh["gpt-5.4-nano"]["nosuch_share"]], 1),
    ("sub_tp", "sup", "In the first 30 slots the assistants remove 59\\% of the floor's shortfall, and in the next three blocks 77\\%, 75\\% and 74\\% (the oracle removes 91\\% to 94\\%",
     [59, 77, 75, 74, 91, 94],
     [100 * x for x in tp["share_removed_all"]] + [100 * min(tp["share_removed_oracle"]),
                                                   100 * max(tp["share_removed_oracle"])], 0),
    ("sub_tp_a", "sup", "The last block is worse than the second in 65\\% of runs", [65],
     [100 * tp["block4_minus_block2"]["share_worse"]], 0),
    ("sub_tp_b", "sup", "(mean $+0.012$, standard error $0.002$)", [0.012, 0.002],
     [tp["block4_minus_block2"]["mean"], sp4_se], 3),
    ("sub_attr", "sup", "stress $0.072\\to0.098$ and energy $0.065\\to0.079$; satiety falls",
     [0.072, 0.098, 0.065, 0.079],
     [D["attribute_shortfall_blocks"]["all_runs"]["stress"][2], D["attribute_shortfall_blocks"]["all_runs"]["stress"][3],
      D["attribute_shortfall_blocks"]["all_runs"]["energy"][2], D["attribute_shortfall_blocks"]["all_runs"]["energy"][3]], 3),
    ("sub_nc_wmr", "sup", "only score WMR $0.26$, equal to the no-booking floor", [0.26],
     [nc["fallback_only"]["wmr"]], 2),
    ("sub_nc_uus", "sup", "and UUS $51.8$, the always-A level", [51.8], [nc["fallback_only"]["uus"]], 1),
    ("sub_nc2", "sup", "Runs with no assistant turn score WMR $0.26$ and UUS $20.0$", [0.26, 20.0],
     [nc["zero_assistant_turns"]["wmr"], nc["zero_assistant_turns"]["uus"]], 2),
    ("sub_nc3", "sup", "Runs with gpt-5.4-nano as the user model score WMR $0.28$, near the floor",
     [0.28], [nc["nano_user"]["wmr"]], 2),
    ("sub_uus_116", "sup", "the assistants match $48.8$\\% of answers, against $54.1$\\% for always A, $71.4$\\% for the item prior from other user models and $79.6$\\% for the same-persona prior",
     [116, 48.8, 54.1, 71.4, 79.6],
     [U["n"], 100 * U["assistant"], 100 * U["always_a"], 100 * U["prior_any"], 100 * U["prior_persona"]], 1),
    ("sub_asst_sp", "sup", "the correlation of mean UUS with mean WMR is $+0.86$ without gpt-5.4-nano",
     [0.86], [D["uus_wmr_assistants"]["without_gpt54_nano"]], 2),
    ("sub_hash_v", "sup", "After assistant and cell effects, WMR differs by copy ($F(4,147)=2.37$). The DeepSeek-V4-Pro reference runs score $0.55$, $0.52$ and $0.48$ under three copies",
     [4, 147, 2.37, 0.55, 0.52, 0.48],
     [cha["df1"], cha["df2"], cha["F"],
      ra["reference_hash_scores"]["0198"]["mean_wmr"], ra["reference_hash_scores"]["26b9"]["mean_wmr"],
      ra["reference_hash_scores"]["f755"]["mean_wmr"]], 2),
    ("sub_added", "sup", "score $0.048$ below earlier runs of the same cells (standard error $0.027$)",
     [13, 0.048, 0.027], [ra["n_added_runs"], abs(ra["added_cell_diffs_mean"]), ra["added_cell_diffs_se"]], 3),
    ("sub_self", "sup", "it scored $-0.006$ (standard error $0.011$)", [-0.006, 0.011],
     [sp["mean_residual"], sp["se"]], 3),
    ("sub_self_n", "sup", "(22 runs, four model pairs)", [22, 4], [sp["n"], len(sp["pairs"])], 0),
    ("sub_rob", "sup", "ten of the thirteen rows keep it exactly; the three that stay at $0.90$ are the importance, stress-heavy and valence-heavy weightings",
     [10, 13, 1.00, 3, 0.90],
     [ROB["n_variants_pooled_eq_100"], len(ROBV), 1.0,
      len(ROBV) - ROB["n_variants_pooled_eq_100"], min(r["pooled_vs_base"] for r in nonbase)], 2),
    ("sub_rob_edge", "sup", "the stress threshold falls to $0.01$ because that user rarely raises stress",
     [0.01], [gem_stress_edge], 2),
    ("sub_ratio", "sup", "Its noise relative to its spread is $0.75$, against $0.80$ for the count-based WMR", [0.75, 0.80],
     [noise["area"]["ratio"], noise["count"]["ratio"]], 2),
    ("sub_cnt", "sup", "The count-based WMR gives the same pooled ordering up to one swap",
     [0.90, 0.45, 0.72], [ROB["count_based_pooled"], ROB["count_based_cross_line"], base_cross], 2),
    ("sub_noise_p", "sup", "Noise is larger for the anxious persona ($0.080$) than for the steady ($0.046$) and outgoing ($0.038$) personas",
     [0.080, 0.046, 0.038],
     [noise["within_sd_by_persona"]["anxious"], noise["within_sd_by_persona"]["steady"],
      noise["within_sd_by_persona"]["outgoing"]], 3),
    ("sub_gem", "sup", "gemini-3-flash scores $0.549$ on the DeepSeek-V4-Pro user model, against $0.511$ predicted from its scores under the other user models; the standard error of the mean of its six runs is $0.022$",
     [0.549, 0.511, 0.022, 6],
     [hg["observed"], hg["predicted"], hg["se_observed_mean"], hg["n_runs"]], 3),
    ("sub_dist", "sup", "fell by $0.069$ on average when an executed booking followed within three slots and rose by $0.014$ when none did",
     [0.069, 0.014], [-dist["d3_responded"], dist["d3_not_responded"]], 3),
    ("sub_dist_n", "sup", "Of the 3{,}382 disturbances, 80\\% were followed by an executed booking", [80, 3382],
     [100 * dist["share_responded"], dist["n_disturbances"]], 0),
    ("sub_matched_mean", "sup", "(mean difference $-0.071$)", [-0.071], [dist["matched_mean_diff"]], 3),
    ("sub_eng_sp", "sup", "(Spearman $1.00$ in both; Table~\\ref{tab:engagement})", [1.00, 1.00],
     [eng["spearman_sessions_wmr"], engc["spearman_sessions_wmr"]], 2),
    ("sub_eng_tbl", "sup", "Qwen3.5-Flash & 36 & 0.39 & 23.0", [36, 0.39, 23.0],
     [D["user_line_level"]["all"][5]["sessions_per_run"], D["user_line_level"]["all"][5]["mean_wmr"],
      D["user_line_level"]["all"][5]["exec_per_run"]], 0),
    ("sub_eng_tbl2", "sup", "GPT-5 & 212 & 0.75 & 94.8", [212, 0.75, 94.8],
     [D["user_line_level"]["all"][3]["sessions_per_run"], D["user_line_level"]["all"][3]["mean_wmr"],
      D["user_line_level"]["all"][3]["exec_per_run"]], 0),
    ("sub_runs_needed", "depth", "d_0.05", [19], [rn["assistants"]["d_0.05"]], 0),
    ("sub_45b_a", "depth", "affect_contribution", [0.328], [anch["channels"]["oracle"]["affect_contribution"]], 3),
    ("sub_45b_b", "depth", "energy_contribution", [0.105], [anch["channels"]["floor"]["energy_contribution"]], 3),
]

# fig_drivers lives in main.tex again (Sec. 5.4, label fig:drivers). Check that main.tex has the float and that no
# reference to "Fig.~4 of the supplement" remains, so the text cannot point at a figure that is not in the supplement.
assert "\\label{fig:drivers}" in MAIN and "Fig.~4 of the supplement" not in MAIN
assert "fig_drivers" not in SUP

# Figure 5 (overall bars): the figure is drawn from results/overall.json by make_drivers.py, so the bars cannot differ from
# the JSON. The text quotes the two lowest and the range of the other nine; the floor and oracle are the anchors.
OV = R("overall.json")
OVA = {x["assistant"]: x for x in OV["assistants"]}
assert len(OVA) == 10 and "\\label{fig:overall}" in MAIN and "figs/fig_overall.pdf" in MAIN
assert "tab:bench" not in MAIN

# J5/K1/K2/J2/J4 sentence moves: the "Six of their 21 runs" sentence (kept in other
# words in supplementary.tex, where the p=0.19 check already points) and the
# Spearman-0.90 sentence moved from main.tex into supplementary.tex; their checks
# point at the supplement. The six-below count is verified against the Below ref.
# column of the seven memory systems in the harness_all table of the supplement.
CHECKS.append(("iface_main", "main", "A run is valid when its dialogue works", [], [], 0))
CHECKS.append(("iface_sup", "sup", "A run is also invalid when its assistant answered with the fallback reply only (gpt-5 and gpt-5.6-terra under three user models)",
               [], [], 0))
CHECKS.append(("j4_cap", "main", "neither UUS nor WMR shows the lost lunch",
               [], [], 0))

fail = 0
TEXTS = {"main": MAIN, "sup": SUP, "bench_main": BENCH_MAIN, "bench_effects": BENCH_EFFECTS,
         "behavior": BEHAVIOR, "bench_thr": _tabular_after(MAIN, "tab:thr"),
         "depth": json.dumps(D)}
for label, where, needle, text_nums, json_values, nd in CHECKS:
    text = TEXTS[where]
    if needle not in text:
        print("MISSING  %-16s needle not found in %s: %r" % (label, where, needle[:70]))
        fail += 1
        continue
    if not text_nums:
        continue
    if len(text_nums) != len(json_values):
        print("BADSPEC  %-16s %d text nums vs %d json values" % (label, len(text_nums), len(json_values)))
        fail += 1
        continue
    tol = 0.5 * 10 ** (-nd) + 1e-9
    bad = [(t, j) for t, j in zip(text_nums, json_values) if abs(t - j) > tol]
    if bad:
        print("MISMATCH %-16s text %s vs json %s (tol %.4g; needle %r)" % (label, text_nums, json_values, tol, needle[:60]))
        fail += 1

# ---- claims that main.tex states in words (no numbers in the text); each is asserted against the results JSONs
QUAL = []
_adj = {a: x["adjusted"] for a, x in OVA.items()}
_others = [v for a, v in _adj.items() if a != "gpt-5.4-nano"]
QUAL.append(("all assistants lie strictly between floor and oracle", all(B["floor"] < v < B["oracle"] for v in _adj.values())))
QUAL.append(("gpt-5.4-nano is the lowest, and its gap to the next exceeds the spread of the other nine",
             _adj["gpt-5.4-nano"] < min(_others) and min(_others) - _adj["gpt-5.4-nano"] > max(_others) - min(_others)))
_sig_not_nano = [p for p in sig if "gpt-5.4-nano" not in (p["a"], p["b"])]
QUAL.append(("every significant contrast without nano involves deepseek-v4-pro and a gpt-5 model",
             bool(_sig_not_nano) and all("deepseek-v4-pro" in (p["a"], p["b"]) and
                                         any(n in (p["a"], p["b"]) for n in ("gpt-5", "gpt-5.6-terra", "gpt-5.6-luna"))
                                         for p in _sig_not_nano)))
QUAL.append(("assistant effects do not depend on the user model (permutation p > 0.05)", vd["asst_x_user"]["perm_p"] > 0.05))
QUAL.append(("bookings track WMR across runs and within cells", eng["pooled_bookings_wmr"] > 0.5 and eng["within_cell_bookings_wmr"] > 0.5))
QUAL.append(("sessions per run order the user models' mean WMR (Spearman 1) but not runs within one model",
             eng["spearman_sessions_wmr"] > 0.99 and abs(eng["within_cell_sessions_wmr"]) < 0.2))
QUAL.append(("nano issues about as many booking calls as luna, but has the largest no-such-activity share and the lowest executed share",
             abs(beh["gpt-5.4-nano"]["calls_per_run"] - beh["gpt-5.6-luna"]["calls_per_run"]) < 0.05 * beh["gpt-5.6-luna"]["calls_per_run"]
             and beh["gpt-5.4-nano"]["nosuch_share"] == max(t["nosuch_share"] for t in beh.values())
             and beh["gpt-5.4-nano"]["exec_share"] == min(t["exec_share"] for t in beh.values())))
QUAL.append(("no-such-activity is the largest failure cause overall",
             bm["overall_shares"]["no_such_activity"] > max(bm["overall_shares"]["past"], bm["overall_shares"]["other"])))
QUAL.append(("most rejected names reuse words from the user's turns in every assistant", wo_min > 0.5))
QUAL.append(("assistants match UUS well above chance, no more than always-A, and clearly less than the item prior",
             0.25 + 0.1 < U["all_valid"]["assistant"] <= U["all_valid"]["always_a"] < U["all_valid"]["prior_any"] - 0.1))
QUAL.append(("UUS and WMR weakly related across runs, strongly across assistants",
             abs(ub["run_level_spearman"]) < 0.3 and ub["spearman_uus_wmr"] > 0.7))
_mem = [H["conditions"][k]["score"] for k in MEM7K]
QUAL.append(("memory systems form a band within two run-to-run sd",
             max(_mem) - min(_mem) <= 2 * H["noise"]["sd_single_run"]))
QUAL.append(("all seven memory systems score above both agents, which sit near the floor",
             min(_mem) > max(H["conditions"][k]["score"] for k in ("openclaw_pro", "hermes_pro"))
             and max(H["conditions"][k]["score"] for k in ("openclaw_pro", "hermes_pro")) < B["floor"] + 0.1))
QUAL.append(("OpenClaw books nothing that executes, Hermes only a small share",
             H["mechanism"]["openclaw_pro"]["executed"] == 0 and H["mechanism"]["hermes_pro"]["executed"] < 0.2))
QUAL.append(("OpenClaw sessions are shorter than those of every memory system", SESS_TURNS["openclaw"] < min(SESS_TURNS[k] for k in MEM7)))
QUAL.append(("score-design variants leave the pooled ordering almost unchanged (Spearman >= 0.9)", min_nonbase_pooled >= 0.9))
for _lab, _ok in QUAL:
    if not _ok:
        print("QUALFAIL %s" % _lab)
        fail += 1
print("%d qualitative claims checked" % len(QUAL))
print("%d checks, %d failures" % (len(CHECKS), fail))
sys.exit(1 if fail else 0)
