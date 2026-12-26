#!/usr/bin/env python3

import csv
from collections import defaultdict


NAPP_INPUT = "tpc_gem_napp.csv"
PURPLE_INPUT = "tpc_gem_purple_intervals.csv"

NAPP_OUTPUT = "tpc_module_napp.csv"
ORANGE_OUTPUT = "tpc_module_orange_intervals.csv"

SPECIAL_MODULE = "S.12.R1"

EXPECTED_LAYERS = {"G1", "G2", "G3", "G4"}


# ------------------------------------------------------------
# Convert GEM channel name such as
#
#     N.08.R3.G4
#
# into
#
#     N.08.R3
#
# and layer G4.
# ------------------------------------------------------------

def split_gem_name(ch_name):
    fields = ch_name.split(".")

    if len(fields) != 4:
        raise RuntimeError(
            f"Unexpected GEM channel name: {ch_name}"
        )

    module = ".".join(fields[:3])
    layer = fields[3]

    if layer not in EXPECTED_LAYERS:
        raise RuntimeError(
            f"Unexpected GEM layer in {ch_name}"
        )

    return module, layer


# ============================================================
# PART 1
#
# Sum the measured N_app values at each certified standby
# reference time.
#
# These will become the BLACK POINTS in the module plots.
# ============================================================

def build_module_napp():

    # Key:
    #
    #   (interval_index, reference_time, module)
    #
    # Value:
    #
    #   {G1: N_app, G2: N_app, ...}
    #
    # We retain interval_index because it gives us an additional
    # identity check beyond reference_time alone.

    measurements = defaultdict(dict)

    metadata = {}

    with open(NAPP_INPUT, newline="") as infile:

        reader = csv.DictReader(infile)

        for row in reader:

            ch_name = row["ch_name"]
            module, layer = split_gem_name(ch_name)

            if module == SPECIAL_MODULE:
                continue

            interval_index = int(row["interval_index"])
            candidate_index = int(row["candidate_index"])
            begin_time = int(row["begin_time"])
            end_time = int(row["end_time"])
            reference_time = int(row["reference_time"])

            key = (
                interval_index,
                reference_time,
                module
            )

            if layer in measurements[key]:
                raise RuntimeError(
                    f"Duplicate {layer} measurement for {key}"
                )

            measurements[key][layer] = float(row["N_app"])

            # These quantities should be identical for all four
            # GEMs belonging to this standby observation.

            this_metadata = (
                candidate_index,
                begin_time,
                end_time
            )

            if key in metadata:
                if metadata[key] != this_metadata:
                    raise RuntimeError(
                        f"Inconsistent metadata for {key}"
                    )
            else:
                metadata[key] = this_metadata


    rows = []

    modules_seen = set()

    for key in sorted(measurements):

        interval_index, reference_time, module = key

        layers = measurements[key]

        if set(layers.keys()) != EXPECTED_LAYERS:
            raise RuntimeError(
                f"Incomplete GEM set for {key}: "
                f"{sorted(layers.keys())}"
            )

        candidate_index, begin_time, end_time = metadata[key]

        napp_sum = sum(
            layers[layer]
            for layer in sorted(EXPECTED_LAYERS)
        )

        rows.append({
            "interval_index": interval_index,
            "candidate_index": candidate_index,
            "begin_time": begin_time,
            "end_time": end_time,
            "reference_time": reference_time,
            "module": module,
            "N_app_G1": layers["G1"],
            "N_app_G2": layers["G2"],
            "N_app_G3": layers["G3"],
            "N_app_G4": layers["G4"],
            "N_app_sum": napp_sum,
        })

        modules_seen.add(module)


    with open(NAPP_OUTPUT, "w", newline="") as outfile:

        fieldnames = [
            "interval_index",
            "candidate_index",
            "begin_time",
            "end_time",
            "reference_time",
            "module",
            "N_app_G1",
            "N_app_G2",
            "N_app_G3",
            "N_app_G4",
            "N_app_sum",
        ]

        writer = csv.DictWriter(
            outfile,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)


    print()
    print("BLACK-POINT MODULE HISTORY")
    print("--------------------------")
    print(f"Modules              : {len(modules_seen)}")
    print(f"Module measurements  : {len(rows)}")
    print(f"Wrote                : {NAPP_OUTPUT}")

    return modules_seen


# ============================================================
# PART 2
#
# Read the already-approved PURPLE histories.
#
# Then sum G1-G4 into module-level integer histories.
#
# These will become the ORANGE LINES.
# ============================================================

def build_module_orange():

    # Structure:
    #
    # histories[(beam_period,module)][layer]
    #       = list of (begin,end,N_purple)

    histories = defaultdict(
        lambda: defaultdict(list)
    )

    with open(PURPLE_INPUT, newline="") as infile:

        reader = csv.DictReader(infile)

        for row in reader:

            beam_period = row["beam_period"]
            ch_name = row["ch_name"]

            module, layer = split_gem_name(ch_name)

            if module == SPECIAL_MODULE:
                continue

            begin_time = int(row["begin_time"])
            end_time = int(row["end_time"])
            n_purple = int(row["N_purple"])

            histories[
                (beam_period, module)
            ][layer].append(
                (begin_time, end_time, n_purple)
            )


    output_rows = []

    modules_seen = set()


    for key in sorted(histories):

        beam_period, module = key
        layer_histories = histories[key]

        if set(layer_histories.keys()) != EXPECTED_LAYERS:
            raise RuntimeError(
                f"Incomplete purple GEM set for "
                f"{beam_period} {module}: "
                f"{sorted(layer_histories.keys())}"
            )

        # Sort each individual GEM history.

        for layer in EXPECTED_LAYERS:
            layer_histories[layer].sort()


        # ----------------------------------------------------
        # Collect every transition boundary occurring in ANY
        # of the four GEM histories.
        # ----------------------------------------------------

        boundaries = set()

        for layer in EXPECTED_LAYERS:
            for begin, end, value in layer_histories[layer]:
                boundaries.add(begin)
                boundaries.add(end)

        boundaries = sorted(boundaries)


        # ----------------------------------------------------
        # Return the purple value for a GEM at time t.
        #
        # We use half-open intervals:
        #
        #       begin <= t < end
        # ----------------------------------------------------

        def value_at(layer, t):

            matches = []

            for begin, end, value in layer_histories[layer]:

                if begin <= t < end:
                    matches.append(value)

            if len(matches) != 1:
                raise RuntimeError(
                    f"Expected exactly one purple state for "
                    f"{beam_period} {module} {layer} "
                    f"at t={t}; found {len(matches)}"
                )

            return matches[0]


        # ----------------------------------------------------
        # Construct elementary module intervals.
        # ----------------------------------------------------

        elementary = []

        for i in range(len(boundaries) - 1):

            begin = boundaries[i]
            end = boundaries[i + 1]

            if end <= begin:
                continue

            # Any point strictly inside the interval works.
            # Use the midpoint.

            t = 0.5 * (begin + end)

            values = {
                layer: value_at(layer, t)
                for layer in EXPECTED_LAYERS
            }

            n_orange = sum(values.values())

            elementary.append({
                "begin_time": begin,
                "end_time": end,
                "N_orange": n_orange,
                "N_G1": values["G1"],
                "N_G2": values["G2"],
                "N_G3": values["G3"],
                "N_G4": values["G4"],
            })


        # ----------------------------------------------------
        # Merge neighboring intervals when the MODULE SUM is
        # unchanged.
        #
        # Notice that the underlying individual GEM values are
        # deliberately NOT part of the merge criterion.
        #
        # Thus a GEM-to-GEM redistribution that leaves the
        # module sum unchanged disappears from the orange
        # history.  That is exactly what we want to inspect.
        # ----------------------------------------------------

        merged = []

        for interval in elementary:

            if (
                merged
                and
                merged[-1]["end_time"]
                    == interval["begin_time"]
                and
                merged[-1]["N_orange"]
                    == interval["N_orange"]
            ):
                merged[-1]["end_time"] = \
                    interval["end_time"]

            else:
                merged.append({
                    "begin_time":
                        interval["begin_time"],

                    "end_time":
                        interval["end_time"],

                    "N_orange":
                        interval["N_orange"],
                })


        for orange_index, interval in enumerate(merged):

            output_rows.append({
                "beam_period": beam_period,
                "module": module,
                "orange_index": orange_index,
                "begin_time": interval["begin_time"],
                "end_time": interval["end_time"],
                "N_orange": interval["N_orange"],
            })

        modules_seen.add(module)


    with open(ORANGE_OUTPUT, "w", newline="") as outfile:

        fieldnames = [
            "beam_period",
            "module",
            "orange_index",
            "begin_time",
            "end_time",
            "N_orange",
        ]

        writer = csv.DictWriter(
            outfile,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(output_rows)


    print()
    print("ORANGE MODULE HISTORY")
    print("---------------------")
    print(f"Modules              : {len(modules_seen)}")
    print(f"Orange intervals     : {len(output_rows)}")
    print(f"Wrote                : {ORANGE_OUTPUT}")

    return modules_seen


# ============================================================

def main():

    black_modules = build_module_napp()
    orange_modules = build_module_orange()

    if black_modules != orange_modules:

        only_black = sorted(
            black_modules - orange_modules
        )

        only_orange = sorted(
            orange_modules - black_modules
        )

        raise RuntimeError(
            "Black/orange module lists differ.\n"
            f"Only black:  {only_black}\n"
            f"Only orange: {only_orange}"
        )


    if len(black_modules) != 71:

        raise RuntimeError(
            f"Expected 71 ordinary modules, "
            f"found {len(black_modules)}"
        )


    print()
    print("TPC MODULE HISTORY BUILD COMPLETE")
    print("---------------------------------")
    print("Ordinary modules      : 71")
    print(f"Excluded special case : {SPECIAL_MODULE}")
    print()


if __name__ == "__main__":
    main()
