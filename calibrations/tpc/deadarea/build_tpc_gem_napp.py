#!/usr/bin/env python3

import csv
import json
import math
import os


REFERENCE_FILE = "tpc_standby_reference_times.json"
RAW_DIR = "raw/standby"
OUTPUT_FILE = "tpc_gem_napp.csv"

STRIPE_RESISTANCE_MOHM = 20.0


def unpack_metric(data):
    """
    Convert a raw Prometheus matrix to:

        channel -> { timestamp : value }

    Multiple Prometheus series for the same physical channel are
    harmless provided overlapping observations agree.
    """

    if data.get("resultType") != "matrix":
        raise RuntimeError("Prometheus result is not a matrix")

    channels = {}

    for series in data["result"]:

        labels = series.get("metric", {})

        ch_name = labels.get("ch_name")
        layer = labels.get("HV_Layer")

        if ch_name is None:
            raise RuntimeError("Series missing ch_name")

        if layer not in ("G1", "G2", "G3", "G4"):
            raise RuntimeError(
                f"Unexpected HV_Layer {layer} for {ch_name}"
            )

        dest = channels.setdefault(ch_name, {})

        for timestamp, value in series["values"]:

            timestamp = int(float(timestamp))
            value = float(value)

            if timestamp in dest:
                if dest[timestamp] != value:
                    raise RuntimeError(
                        f"Conflicting duplicate for "
                        f"{ch_name} at {timestamp}"
                    )
            else:
                dest[timestamp] = value

    return channels


def decode_channel(ch_name):
    """
    Example:
        N.01.R1.G4

    Returns:
        side, sector, rmodule, layer
    """

    pieces = ch_name.split(".")

    if len(pieces) != 4:
        raise RuntimeError(
            f"Cannot decode channel name {ch_name}"
        )

    side = pieces[0]
    sector = int(pieces[1])
    rmodule = pieces[2]
    layer = pieces[3]

    return side, sector, rmodule, layer


def main():

    with open(REFERENCE_FILE) as f:
        reference_data = json.load(f)

    intervals = reference_data["intervals"]

    rows = []

    missing_vmon = 0
    missing_imon = 0
    zero_vmon = 0

    expected_channels = None

    for number, interval in enumerate(intervals):

        candidate_index = interval["candidate_index"]
        reference_time = int(interval["reference_time"])

        filename = os.path.join(
            RAW_DIR,
            f"standby_{candidate_index:04d}.json"
        )

        with open(filename) as f:
            raw = json.load(f)

        measurements = raw["measurements"]

        vmon = unpack_metric(measurements["VMon"])
        imon = unpack_metric(measurements["IMon"])

        vmon_channels = set(vmon)
        imon_channels = set(imon)

        if vmon_channels != imon_channels:
            raise RuntimeError(
                f"VMon/IMon channel mismatch in {filename}"
            )

        if expected_channels is None:
            expected_channels = vmon_channels

            if len(expected_channels) != 288:
                raise RuntimeError(
                    f"Expected 288 GEMs, found "
                    f"{len(expected_channels)}"
                )

        elif vmon_channels != expected_channels:
            raise RuntimeError(
                f"Channel identity changed in {filename}"
            )

        for ch_name in sorted(expected_channels):

            side, sector, rmodule, layer = \
                decode_channel(ch_name)

            v = vmon[ch_name].get(reference_time)
            i = imon[ch_name].get(reference_time)

            if v is None:
                missing_vmon += 1

            if i is None:
                missing_imon += 1

            if v is None or i is None:
                g_app_us_per_v = math.nan
                n_app = math.nan

            elif v == 0.0:
                zero_vmon += 1
                g_app_us_per_v = math.nan
                n_app = math.nan

            else:
                # IMon is in microamps.
                #
                # G_app is I/V.  With I in microamps and V in
                # volts, the numerical unit is microSiemens.
                g_app_us_per_v = i / v

                # One fully shorted stripe corresponds to
                # 20 Mohm, hence:
                #
                # N_app = 20 Mohm * I(uA) / V(V)
                #
                n_app = (
                    STRIPE_RESISTANCE_MOHM
                    * i / v
                )

            # S.12.R1 has the known ground-path topology.
            # Preserve its arithmetic values but flag it so no
            # later analysis accidentally treats N_app as a
            # local dead-stripe count.
            ground_path = (
                side == "S"
                and sector == 12
                and rmodule == "R1"
            )

            rows.append({
                "interval_index": interval["index"],
                "candidate_index": candidate_index,
                "begin_time": interval["begin_time"],
                "end_time": interval["end_time"],
                "reference_time": reference_time,
                "ch_name": ch_name,
                "side": side,
                "sector": sector,
                "rmodule": rmodule,
                "layer": layer,
                "VMon_V": v,
                "IMon_uA": i,
                "G_app_uS": g_app_us_per_v,
                "N_app": n_app,
                "ground_path_exception":
                    int(ground_path),
            })

        if (number + 1) % 100 == 0:
            print(
                f"processed {number + 1:4d}/"
                f"{len(intervals):4d}"
            )

    fieldnames = [
        "interval_index",
        "candidate_index",
        "begin_time",
        "end_time",
        "reference_time",
        "ch_name",
        "side",
        "sector",
        "rmodule",
        "layer",
        "VMon_V",
        "IMon_uA",
        "G_app_uS",
        "N_app",
        "ground_path_exception",
    ]

    tmp_file = OUTPUT_FILE + ".tmp"

    with open(tmp_file, "w", newline="") as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)

    os.replace(tmp_file, OUTPUT_FILE)

    print()
    print("TPC GEM N_APP BUILD COMPLETE")
    print("----------------------------")
    print("standby intervals :", len(intervals))
    print("GEMs per interval :", len(expected_channels))
    print("rows written      :", len(rows))
    print("missing VMon      :", missing_vmon)
    print("missing IMon      :", missing_imon)
    print("zero VMon         :", zero_vmon)
    print()
    print("Wrote:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
