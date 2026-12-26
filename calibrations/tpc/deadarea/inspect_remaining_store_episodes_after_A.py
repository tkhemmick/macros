#!/usr/bin/env python3

import csv
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone


INPUT = "elink_store_instability_after_A.csv"

SUMMARY_OUTPUT = "elink_store_episode_details_after_A.csv"
REPORT_OUTPUT = "elink_store_episode_details_after_A.txt"

PROCESSED_DIR = "processed"

SAMPLE_SECONDS = 15


def read_value(s):
    try:
        x = float(s)
    except (ValueError, TypeError):
        return None

    if math.isnan(x):
        return None

    return int(round(x))


def fmt_time(t):
    return datetime.fromtimestamp(
        int(t), tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def state_name(x):
    if x is None:
        return "NaN"
    return str(x)


def is_intermediate(x):
    return x is not None and 0 < x < 32


# ----------------------------------------------------------------------
# Read the surviving post-A episodes.
#
# Each row identifies one (store, hostname, fee_id) episode and already
# contains the runs assigned to that CAD store.
# ----------------------------------------------------------------------

targets = []

with open(INPUT, newline="") as f:

    reader = csv.DictReader(f)

    for row in reader:

        runs = [
            int(x)
            for x in row["runs"].split(",")
            if x.strip()
        ]

        targets.append({
            "store": int(row["store"]),
            "cad_start": int(row["cad_start"]),
            "cad_stop": int(row["cad_stop"]),
            "hostname": row["hostname"].strip(),
            "fee_id": int(row["fee_id"]),
            "runs": sorted(runs),
            "previous_transitions":
                int(row["mid_to_mid_transitions"]),
        })


print("Post-A episodes:", len(targets))


# ----------------------------------------------------------------------
# Read only the compact-history rows needed for these episodes.
#
# history[(store, hostname, fee_id)] is a list of states.  Each state
# retains its run number so that transitions are NEVER manufactured
# across run boundaries.
# ----------------------------------------------------------------------

histories = defaultdict(list)


for itarget, target in enumerate(targets, 1):

    key = (
        target["store"],
        target["hostname"],
        target["fee_id"],
    )

    for run in target["runs"]:

        filename = os.path.join(
            PROCESSED_DIR,
            f"run_{run}",
            "electronics_history.csv"
        )

        if not os.path.exists(filename):
            raise RuntimeError(
                f"Missing compact history: {filename}"
            )

        with open(filename, newline="") as f:

            reader = csv.DictReader(f)

            for row in reader:

                if row["hostname"].strip() != target["hostname"]:
                    continue

                if int(row["fee_id"]) != target["fee_id"]:
                    continue

                histories[key].append({
                    "run": run,
                    "begin_time": int(row["begin_time"]),
                    "end_time": int(row["end_time"]),
                    "rx": read_value(row["rx_ready"]),
                    "elink": read_value(row["elink_enabled"]),
                    "n_samples": int(row["n_samples"]),
                })

    histories[key].sort(
        key=lambda x: (
            x["run"],
            x["begin_time"]
        )
    )

    print(
        f"Loaded {itarget:2d}/{len(targets)} : "
        f"store {target['store']:3d}  "
        f"{target['hostname']} fee{target['fee_id']:02d}"
    )


# ----------------------------------------------------------------------
# Analyze one episode.
# ----------------------------------------------------------------------

def analyze_episode(target, states):

    state_samples = Counter()

    intermediate_samples = 0
    intermediate_values = set()

    intermediate_compact_states = 0
    one_sample_intermediate_states = 0

    longest_samples_by_value = Counter()

    transition_breakdown = Counter()
    transitions = []

    # --------------------------------------------------------------
    # Exposure and residence statistics.
    # --------------------------------------------------------------

    for state in states:

        elink = state["elink"]
        name = state_name(elink)

        state_samples[name] += state["n_samples"]

        if is_intermediate(elink):

            intermediate_samples += state["n_samples"]
            intermediate_values.add(elink)

            intermediate_compact_states += 1

            if state["n_samples"] == 1:
                one_sample_intermediate_states += 1

            longest_samples_by_value[elink] = max(
                longest_samples_by_value[elink],
                state["n_samples"]
            )


    # --------------------------------------------------------------
    # Actual mid -> different-mid transitions.
    #
    # Group by run explicitly.  We refuse to invent transitions
    # across a run boundary.
    # --------------------------------------------------------------

    by_run = defaultdict(list)

    for state in states:
        by_run[state["run"]].append(state)


    for run in sorted(by_run):

        run_states = sorted(
            by_run[run],
            key=lambda x: x["begin_time"]
        )

        previous = None

        for state in run_states:

            current = state["elink"]

            if current is None:
                previous = None
                continue

            if previous is not None:

                old = previous["elink"]

                if (
                    is_intermediate(old)
                    and is_intermediate(current)
                    and old != current
                ):

                    transition_breakdown[
                        (old, current)
                    ] += 1

                    transitions.append({
                        "run": run,
                        "time": state["begin_time"],
                        "old": old,
                        "new": current,
                        "old_samples":
                            previous["n_samples"],
                        "new_samples":
                            state["n_samples"],
                    })

            previous = state


    # --------------------------------------------------------------
    # Intermediate excursions.
    #
    # An excursion is a consecutive sequence of intermediate states
    # within one run.  32, 0, NaN, or a run boundary terminates it.
    #
    # This lets us distinguish:
    #
    #   32 -> 28 -> 27 -> 28 -> 0
    #
    # from isolated intermediate observations.
    # --------------------------------------------------------------

    excursions = []

    for run in sorted(by_run):

        run_states = sorted(
            by_run[run],
            key=lambda x: x["begin_time"]
        )

        current_excursion = []

        def close_excursion():
            nonlocal current_excursion

            if current_excursion:

                excursions.append({
                    "run": run,
                    "states": current_excursion[:]
                })

                current_excursion = []


        for state in run_states:

            if is_intermediate(state["elink"]):
                current_excursion.append(state)
            else:
                close_excursion()

        close_excursion()


    # --------------------------------------------------------------
    # Characterize excursions.
    # --------------------------------------------------------------

    excursion_lengths_samples = []
    excursion_transition_counts = []

    longest_excursion_samples = 0
    longest_excursion_transitions = 0

    multi_state_excursions = 0


    for excursion in excursions:

        estate = excursion["states"]

        nsamples = sum(
            x["n_samples"]
            for x in estate
        )

        ntrans = 0

        for a, b in zip(estate[:-1], estate[1:]):

            if (
                a["elink"] != b["elink"]
                and is_intermediate(a["elink"])
                and is_intermediate(b["elink"])
            ):
                ntrans += 1


        values = {
            x["elink"]
            for x in estate
        }

        if len(values) > 1:
            multi_state_excursions += 1


        excursion_lengths_samples.append(nsamples)
        excursion_transition_counts.append(ntrans)

        longest_excursion_samples = max(
            longest_excursion_samples,
            nsamples
        )

        longest_excursion_transitions = max(
            longest_excursion_transitions,
            ntrans
        )


    # --------------------------------------------------------------
    # Temporal concentration of actual mid->mid transitions.
    #
    # We report:
    #
    #   transition_span_seconds
    #
    # from first observed mid->mid transition to last.
    #
    # For >=2 transitions this tells us whether the instability is
    # concentrated in a burst or spread over a long period.
    # --------------------------------------------------------------

    if len(transitions) >= 2:

        transition_times = sorted(
            x["time"]
            for x in transitions
        )

        transition_span_seconds = (
            transition_times[-1]
            - transition_times[0]
        )

    else:
        transition_span_seconds = 0


    # --------------------------------------------------------------
    # Fractions.
    # --------------------------------------------------------------

    total_samples = sum(
        state_samples.values()
    )
    
    # Number of observations with a nonzero e-link count
    # at or below half of the nominal 32-link FEE.
    samples_le16 = sum(
        count
        for name, count in state_samples.items()
        if name != "NaN"
        and 1 <= int(name) <= 16
    )
    
    if intermediate_compact_states > 0:

        one_sample_fraction = (
            one_sample_intermediate_states
            / intermediate_compact_states
        )

    else:
        one_sample_fraction = 0.0


    if total_samples > 0:

        intermediate_sample_fraction = (
            intermediate_samples
            / total_samples
        )

    else:
        intermediate_sample_fraction = 0.0


    # --------------------------------------------------------------
    # Convenient strings for CSV.
    # --------------------------------------------------------------

    state_breakdown = ";".join(
        f"{name}:{count}"
        for name, count in sorted(
            state_samples.items(),
            key=lambda x: (
                x[0] == "NaN",
                int(x[0])
                if x[0] != "NaN"
                else 999
            )
        )
    )


    transition_breakdown_string = ";".join(
        f"{old}->{new}:{count}"
        for (old, new), count in sorted(
            transition_breakdown.items(),
            key=lambda x: (
                -x[1],
                x[0]
            )
        )
    )


    longest_residence_string = ";".join(
        f"{value}:{samples * SAMPLE_SECONDS}"
        for value, samples in sorted(
            longest_samples_by_value.items()
        )
    )


    return {
        "store": target["store"],
        "cad_start": target["cad_start"],
        "cad_stop": target["cad_stop"],
        "cad_duration_seconds":
            target["cad_stop"] - target["cad_start"],

        "hostname": target["hostname"],
        "fee_id": target["fee_id"],

        "runs": ",".join(
            str(x)
            for x in target["runs"]
        ),

        "n_runs": len(target["runs"]),

        "total_samples": total_samples,

        "samples_32": state_samples.get("32", 0),
        "samples_0": state_samples.get("0", 0),
        "samples_nan": state_samples.get("NaN", 0),

        "intermediate_samples": intermediate_samples,
        "samples_le16": samples_le16,
        "intermediate_seconds":
            intermediate_samples * SAMPLE_SECONDS,
        "intermediate_hours":
            intermediate_samples * SAMPLE_SECONDS / 3600.0,

        "intermediate_sample_fraction":
            intermediate_sample_fraction,

        "intermediate_states": ",".join(
            str(x)
            for x in sorted(intermediate_values)
        ),

        "n_intermediate_states":
            len(intermediate_values),

        "mid_to_mid_transitions":
            len(transitions),

        "transition_span_seconds":
            transition_span_seconds,

        "intermediate_compact_states":
            intermediate_compact_states,

        "one_sample_intermediate_states":
            one_sample_intermediate_states,

        "one_sample_fraction":
            one_sample_fraction,

        "n_intermediate_excursions":
            len(excursions),

        "n_multistate_excursions":
            multi_state_excursions,

        "longest_excursion_seconds":
            longest_excursion_samples
            * SAMPLE_SECONDS,

        "longest_excursion_transitions":
            longest_excursion_transitions,

        "longest_residence_seconds_by_state":
            longest_residence_string,

        "state_breakdown":
            state_breakdown,

        "transition_breakdown":
            transition_breakdown_string,

        "_states": states,
        "_transitions": transitions,
        "_excursions": excursions,
    }


# ----------------------------------------------------------------------
# Analyze all 25 episodes.
# ----------------------------------------------------------------------

results = []

for target in targets:

    key = (
        target["store"],
        target["hostname"],
        target["fee_id"],
    )

    states = histories[key]

    result = analyze_episode(
        target,
        states
    )

    # Sanity check against the previous analysis.
    if (
        result["mid_to_mid_transitions"]
        != target["previous_transitions"]
    ):
        raise RuntimeError(
            "Transition-count mismatch for "
            f"store {target['store']} "
            f"{target['hostname']} "
            f"fee{target['fee_id']:02d}: "
            f"old={target['previous_transitions']} "
            f"new={result['mid_to_mid_transitions']}"
        )

    results.append(result)


# ----------------------------------------------------------------------
# Preserve the same primary severity ordering as before, while adding
# richer secondary information.
# ----------------------------------------------------------------------

results.sort(
    key=lambda x: (
        -x["mid_to_mid_transitions"],
        -x["intermediate_seconds"],
        -x["n_intermediate_states"],
        x["store"],
        x["hostname"],
        x["fee_id"],
    )
)


# ----------------------------------------------------------------------
# Write machine-readable summary.
# ----------------------------------------------------------------------

summary_fields = [
    "store",
    "cad_start",
    "cad_stop",
    "cad_duration_seconds",

    "hostname",
    "fee_id",

    "runs",
    "n_runs",

    "total_samples",

    "samples_32",
    "samples_0",
    "samples_nan",

    "intermediate_samples",
    "samples_le16",
    "intermediate_seconds",
    "intermediate_hours",
    "intermediate_sample_fraction",

    "intermediate_states",
    "n_intermediate_states",

    "mid_to_mid_transitions",
    "transition_span_seconds",

    "intermediate_compact_states",
    "one_sample_intermediate_states",
    "one_sample_fraction",

    "n_intermediate_excursions",
    "n_multistate_excursions",

    "longest_excursion_seconds",
    "longest_excursion_transitions",

    "longest_residence_seconds_by_state",

    "state_breakdown",
    "transition_breakdown",
]


with open(SUMMARY_OUTPUT, "w", newline="") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=summary_fields
    )

    writer.writeheader()

    for result in results:

        writer.writerow({
            key: result[key]
            for key in summary_fields
        })


# ----------------------------------------------------------------------
# Write human-readable chronological dossier.
# ----------------------------------------------------------------------

with open(REPORT_OUTPUT, "w") as out:

    out.write(
        "TPC E-LINK STORE EPISODE DETAILS AFTER CLASS A\n"
    )
    out.write(
        "==============================================\n\n"
    )

    out.write(
        "No B/C/D classification is applied here.\n"
    )
    out.write(
        "These are observations of the 25 episodes remaining "
        "after Class A was removed.\n\n"
    )


    for rank, result in enumerate(results, 1):

        out.write(
            "============================================================\n"
        )

        out.write(
            f"EPISODE {rank}\n"
        )

        out.write(
            "============================================================\n"
        )

        out.write(
            f"store       : {result['store']}\n"
        )

        out.write(
            f"CAD interval: "
            f"{fmt_time(result['cad_start'])} -> "
            f"{fmt_time(result['cad_stop'])}\n"
        )

        out.write(
            f"FEE         : "
            f"{result['hostname']} "
            f"fee{result['fee_id']:02d}\n"
        )

        out.write(
            f"runs        : {result['runs']}\n"
        )

        out.write(
            f"intermediate states : "
            f"{result['intermediate_states']}\n"
        )

        out.write(
            f"mid->mid transitions: "
            f"{result['mid_to_mid_transitions']}\n"
        )

        out.write(
            f"intermediate exposure: "
            f"{result['intermediate_hours']:.4f} h\n"
        )

        out.write(
            f"intermediate fraction: "
            f"{result['intermediate_sample_fraction']:.6f}\n"
        )

        out.write(
            f"one-sample fraction  : "
            f"{result['one_sample_fraction']:.6f}\n"
        )

        out.write(
            f"excursions            : "
            f"{result['n_intermediate_excursions']}\n"
        )

        out.write(
            f"multi-state excursions: "
            f"{result['n_multistate_excursions']}\n"
        )

        out.write(
            f"longest excursion     : "
            f"{result['longest_excursion_seconds']} s\n"
        )

        out.write(
            f"transition span       : "
            f"{result['transition_span_seconds']} s\n"
        )

        out.write(
            f"state breakdown       : "
            f"{result['state_breakdown']}\n"
        )

        out.write(
            f"transition breakdown  : "
            f"{result['transition_breakdown']}\n"
        )

        out.write(
            f"longest residence     : "
            f"{result['longest_residence_seconds_by_state']}\n"
        )


        # ----------------------------------------------------------
        # Actual observed mid->mid transitions.
        # ----------------------------------------------------------

        out.write("\nOBSERVED MID->MID TRANSITIONS\n")
        out.write("-----------------------------\n")

        if not result["_transitions"]:

            out.write("none\n")

        else:

            for tr in result["_transitions"]:

                out.write(
                    f"run {tr['run']}  "
                    f"{fmt_time(tr['time'])}  "
                    f"{tr['old']:2d} -> {tr['new']:2d}  "
                    f"old_samples={tr['old_samples']}  "
                    f"new_samples={tr['new_samples']}\n"
                )


        # ----------------------------------------------------------
        # Intermediate excursions.
        # ----------------------------------------------------------

        out.write("\nINTERMEDIATE EXCURSIONS\n")
        out.write("-----------------------\n")

        if not result["_excursions"]:

            out.write("none\n")

        else:

            for iexc, excursion in enumerate(
                result["_excursions"], 1
            ):

                estate = excursion["states"]

                total_samples = sum(
                    x["n_samples"]
                    for x in estate
                )

                sequence = " -> ".join(
                    state_name(x["elink"])
                    for x in estate
                )

                out.write(
                    f"{iexc:4d}  "
                    f"run={excursion['run']}  "
                    f"begin={fmt_time(estate[0]['begin_time'])}  "
                    f"samples={total_samples:5d}  "
                    f"seconds={total_samples * SAMPLE_SECONDS:6d}  "
                    f"sequence={sequence}\n"
                )


        # ----------------------------------------------------------
        # Complete compact chronology.
        # ----------------------------------------------------------

        out.write("\nCOMPLETE COMPACT STATE HISTORY\n")
        out.write("------------------------------\n")

        last_run = None

        for state in result["_states"]:

            if state["run"] != last_run:

                out.write(
                    f"\nRUN {state['run']}\n"
                )

                last_run = state["run"]

            out.write(
                f"  {fmt_time(state['begin_time'])}  "
                f"rx={state_name(state['rx']):>3s}  "
                f"elink={state_name(state['elink']):>3s}  "
                f"samples={state['n_samples']:5d}  "
                f"sample_exposure="
                f"{state['n_samples'] * SAMPLE_SECONDS:6d}s\n"
            )


        out.write("\n\n")


# ----------------------------------------------------------------------
# Concise terminal summary.
# ----------------------------------------------------------------------

print()
print("TPC E-LINK EPISODE INSPECTION AFTER CLASS A")
print("============================================")
print()

print("Episodes inspected :", len(results))
print()

print(
    "rank  store  FEE             trans  "
    "hours    states  excursions  multi  one-sample"
)

print(
    "----  -----  --------------  -----  "
    "-------  ------  ----------  -----  ----------"
)

for rank, result in enumerate(results, 1):

    print(
        f"{rank:4d}  "
        f"{result['store']:5d}  "
        f"{result['hostname']} "
        f"fee{result['fee_id']:02d}  "
        f"{result['mid_to_mid_transitions']:5d}  "
        f"{result['intermediate_hours']:7.3f}  "
        f"{result['n_intermediate_states']:6d}  "
        f"{result['n_intermediate_excursions']:10d}  "
        f"{result['n_multistate_excursions']:5d}  "
        f"{result['one_sample_fraction']:10.3f}"
    )

    print()
print("POST-A EPISODES RANKED BY SAMPLES WITH 1 <= ELINK <= 16")
print("========================================================")
print()

print(
    "rank  store  FEE             samples<=16  "
    "mid->mid  hours_mid"
)

print(
    "----  -----  --------------  -----------  "
    "--------  ---------"
)

ranked_le16 = sorted(
    results,
    key=lambda x: (
        -x["samples_le16"],
        -x["mid_to_mid_transitions"],
        x["store"],
        x["hostname"],
        x["fee_id"],
    )
)

for rank, result in enumerate(ranked_le16, 1):

    print(
        f"{rank:4d}  "
        f"{result['store']:5d}  "
        f"{result['hostname']} "
        f"fee{result['fee_id']:02d}  "
        f"{result['samples_le16']:11d}  "
        f"{result['mid_to_mid_transitions']:8d}  "
        f"{result['intermediate_hours']:9.3f}"
    )

print()
print("Wrote :", SUMMARY_OUTPUT)
print("Wrote :", REPORT_OUTPUT)

print()
print("NO FURTHER CLASSIFICATION WAS APPLIED.")
print("The remaining episodes are now ready for inspection.")
