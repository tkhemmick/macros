#!/usr/bin/env python3

import csv
import glob
import re
from collections import defaultdict
from datetime import datetime, timezone


CRAZY = {
    ("ebdc04", 17),
    ("ebdc17", 11),
    ("ebdc17", 23),
    ("ebdc05", 3),
    ("ebdc13", 16),
}

FILES = "processed/run_*/electronics_history.csv"
OUTPUT = "five_crazy_fee_episodes.txt"


def read_value(s):
    if s == "" or s.lower() == "nan":
        return None
    return int(float(s))


def run_number(filename):
    m = re.search(r"run_(\d+)", filename)
    if not m:
        raise RuntimeError(filename)
    return int(m.group(1))


def timestr(t):
    return datetime.fromtimestamp(
        t, tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def state_name(x):
    return "NaN" if x is None else str(x)


def is_mid(x):
    return x is not None and 0 < x < 32


episodes = []

for filename in sorted(glob.glob(FILES)):

    run = run_number(filename)
    histories = defaultdict(list)

    with open(filename, newline="") as f:
        reader = csv.DictReader(f)

        for row in reader:

            key = (row["hostname"], int(row["fee_id"]))

            if key not in CRAZY:
                continue

            histories[key].append({
                "begin": int(row["begin_time"]),
                "end": int(row["end_time"]),
                "rx": read_value(row["rx_ready"]),
                "elink": read_value(row["elink_enabled"]),
                "n_samples": int(row["n_samples"]),
            })

    for key, history in histories.items():

        history.sort(key=lambda x: x["begin"])

        #
        # Does this run contain a genuine intermediate -> intermediate
        # transition?
        #
        transition_indices = []

        for i in range(1, len(history)):

            a = history[i - 1]["elink"]
            b = history[i]["elink"]

            if (
                is_mid(a) and
                is_mid(b) and
                a != b
            ):
                transition_indices.append(i)

        if not transition_indices:
            continue

        first_i = transition_indices[0]
        last_i = transition_indices[-1]

        first_time = history[first_i - 1]["begin"]
        last_time = history[last_i]["end"]

        #
        # Characterize state durations throughout the entire affected run.
        #
        mid_samples = sum(
            x["n_samples"]
            for x in history
            if is_mid(x["elink"])
        )

        one_sample_mid_states = sum(
            1
            for x in history
            if is_mid(x["elink"]) and x["n_samples"] == 1
        )

        total_mid_states = sum(
            1
            for x in history
            if is_mid(x["elink"])
        )

        episodes.append({
            "key": key,
            "run": run,
            "history": history,
            "n_transitions": len(transition_indices),
            "first_time": first_time,
            "last_time": last_time,
            "span": last_time - first_time + 15,
            "mid_samples": mid_samples,
            "one_sample_mid_states": one_sample_mid_states,
            "total_mid_states": total_mid_states,
        })


episodes.sort(
    key=lambda x: (
        x["key"][0],
        x["key"][1],
        x["run"]
    )
)


with open(OUTPUT, "w") as out:

    for ep in episodes:

        hostname, fee_id = ep["key"]

        out.write("\n")
        out.write("=" * 78 + "\n")
        out.write(
            f"{hostname} fee{fee_id:02d}   RUN {ep['run']}\n"
        )
        out.write("=" * 78 + "\n")

        out.write(
            f"Intermediate->intermediate transitions : "
            f"{ep['n_transitions']}\n"
        )

        out.write(
            f"First/last crazy activity              : "
            f"{timestr(ep['first_time'])}  ->  "
            f"{timestr(ep['last_time'])}\n"
        )

        out.write(
            f"Crazy activity span                    : "
            f"{ep['span']/60.0:.2f} minutes\n"
        )

        out.write(
            f"Intermediate samples                   : "
            f"{ep['mid_samples']} "
            f"({ep['mid_samples']*15/60.0:.2f} minutes)\n"
        )

        out.write(
            f"Intermediate compact states            : "
            f"{ep['total_mid_states']}\n"
        )

        out.write(
            f"One-sample intermediate states         : "
            f"{ep['one_sample_mid_states']}\n"
        )

        if ep["total_mid_states"]:
            frac = (
                ep["one_sample_mid_states"]
                / ep["total_mid_states"]
            )
        else:
            frac = 0.0

        out.write(
            f"Fraction one-sample states              : "
            f"{frac:.4f}\n"
        )

        out.write("\n")
        out.write(
            "BEGIN (UTC)           END (UTC)             "
            "ELINK   RX   NSAMP   EXPOSURE\n"
        )
        out.write("-" * 78 + "\n")

        for x in ep["history"]:

            #
            # Exposure represented by this compact state is n_samples*15 s.
            #
            exposure = x["n_samples"] * 15

            out.write(
                f"{timestr(x['begin'])}   "
                f"{timestr(x['end'])}   "
                f"{state_name(x['elink']):>5s}   "
                f"{state_name(x['rx']):>3s}   "
                f"{x['n_samples']:5d}   "
                f"{exposure/60.0:8.2f} min\n"
            )


print()
print("FIVE CRAZY FEE INSPECTION")
print("-------------------------")
print(f"Affected FEE/run episodes : {len(episodes)}")
print()

for ep in episodes:

    hostname, fee_id = ep["key"]

    print(
        f"{hostname} fee{fee_id:02d} "
        f"run {ep['run']:6d} : "
        f"{ep['n_transitions']:4d} transitions, "
        f"{ep['span']/60.0:8.2f} min span, "
        f"{ep['mid_samples']*15/60.0:8.2f} min intermediate, "
        f"{ep['one_sample_mid_states']:4d}/"
        f"{ep['total_mid_states']:4d} one-sample states"
    )

print()
print(f"Wrote: {OUTPUT}")
