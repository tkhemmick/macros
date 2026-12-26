#!/usr/bin/env python3

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo


CANDIDATE_FILE = "tpc_standby_intervals.json"
RAW_DIR = "../../../raw/standby"
OUTPUT_FILE = "tpc_standby_reference_times.json"

STEP_SECONDS = 300
VMON_TOLERANCE_V = 1.0
MIN_SETTLED_MINUTES = 20.0

STANDBY_V0SET = {
    "G1": 157.3,
    "G2": 191.6,
    "G3": 257.2,
    "G4": 289.4,
}

TZ = ZoneInfo("America/New_York")


def physical_identity(labels):
    """
    Stable physical GEM identity.

    ch_name is expected to look like:
        N.01.R1.G1
    """
    ch_name = labels.get("ch_name")
    layer = labels.get("HV_Layer")

    if ch_name is None:
        raise RuntimeError("Prometheus series missing ch_name")

    if layer not in STANDBY_V0SET:
        raise RuntimeError(
            f"Unexpected HV_Layer {layer} for {ch_name}"
        )

    return ch_name


def unpack_metric(metric_name, data):
    """
    Convert raw Prometheus matrix into:

        channel -> {timestamp: value}

    Multiple Prometheus series for the same physical channel are
    allowed only if they do not conflict.
    """

    if data.get("resultType") != "matrix":
        raise RuntimeError(
            f"{metric_name}: resultType is not matrix"
        )

    result = data.get("result")

    if not isinstance(result, list):
        raise RuntimeError(
            f"{metric_name}: result is not a list"
        )

    channels = {}

    for series in result:

        labels = series.get("metric", {})
        ch_name = physical_identity(labels)

        values = series.get("values")

        if not isinstance(values, list):
            raise RuntimeError(
                f"{metric_name}: malformed values for {ch_name}"
            )

        dest = channels.setdefault(ch_name, {})

        for timestamp, value in values:

            timestamp = float(timestamp)
            value = float(value)

            if timestamp in dest:
                if dest[timestamp] != value:
                    raise RuntimeError(
                        f"{metric_name}: conflicting duplicate "
                        f"{ch_name} at {timestamp}: "
                        f"{dest[timestamp]} vs {value}"
                    )
            else:
                dest[timestamp] = value

    return channels


def expected_channel_names():
    """
    Construct the expected 72 modules x 4 GEMs = 288 channels.

    Sides:   N, S
    sectors: 01..12
    modules: R1..R3
    GEMs:    G1..G4
    """

    names = set()

    for side in ("N", "S"):
        for sector in range(1, 13):
            for rmodule in ("R1", "R2", "R3"):
                for layer in STANDBY_V0SET:
                    names.add(
                        f"{side}.{sector:02d}.{rmodule}.{layer}"
                    )

    return names


EXPECTED_CHANNELS = expected_channel_names()


def reference_module_settled(vmon, timestamp):
    """
    N.01.R1 is the reference module whose V0Set history defined
    the candidate standby intervals.

    A timestamp is settled when all four GEM VMon values are
    within +/- 1 V of their standby V0Set values.
    """

    for layer, v0set in STANDBY_V0SET.items():

        ch_name = f"N.01.R1.{layer}"

        if ch_name not in vmon:
            return False

        if timestamp not in vmon[ch_name]:
            return False

        vmon_value = vmon[ch_name][timestamp]

        if abs(vmon_value - v0set) > VMON_TOLERANCE_V:
            return False

    return True


def build_settled_segments(candidate, vmon):
    """
    Find contiguous 5-minute timestamp sequences within one
    candidate interval for which N.01.R1 G1-G4 are settled.

    Missing timestamps break a segment.  Nothing is interpolated.
    """

    begin = float(candidate["start_time"])
    end = float(candidate["end_time"])

    # Use the G1 timestamps as the candidate observation grid.
    # Missing G2-G4 values will fail reference_module_settled().
    g1 = vmon["N.01.R1.G1"]

    timestamps = sorted(
        t for t in g1
        if begin <= t <= end
    )

    segments = []

    segment_start = None
    previous = None

    for timestamp in timestamps:

        settled = reference_module_settled(
            vmon, timestamp
        )

        contiguous = (
            previous is not None
            and abs(
                timestamp - previous - STEP_SECONDS
            ) < 1.0
        )

        if settled:

            if segment_start is None:
                segment_start = timestamp

            elif not contiguous:
                segments.append(
                    (segment_start, previous)
                )
                segment_start = timestamp

        else:

            if segment_start is not None:
                segments.append(
                    (segment_start, previous)
                )
                segment_start = None

        previous = timestamp

    if segment_start is not None:
        segments.append(
            (segment_start, previous)
        )

    return segments


def choose_reference_time(begin, end):
    """
    Choose the actual 5-minute sample nearest the midpoint.
    Since begin/end lie on the same 300-second grid, this is
    deterministic.
    """

    midpoint = 0.5 * (begin + end)

    nsteps = round(
        (midpoint - begin) / STEP_SECONDS
    )

    reference = begin + nsteps * STEP_SECONDS

    if reference < begin:
        reference = begin

    if reference > end:
        reference = end

    return reference


def iso_time(timestamp):
    return datetime.fromtimestamp(
        timestamp, TZ
    ).isoformat()


def main():

    with open(CANDIDATE_FILE) as f:
        candidate_data = json.load(f)

    candidates = candidate_data.get("intervals")

    if not isinstance(candidates, list):
        raise RuntimeError(
            f"{CANDIDATE_FILE} has no intervals list"
        )

    print("TPC STANDBY CERTIFICATION")
    print("-------------------------")
    print("candidate intervals :", len(candidates))
    print("VMon tolerance      :", VMON_TOLERANCE_V, "V")
    print(
        "minimum settled span:",
        MIN_SETTLED_MINUTES,
        "minutes"
    )
    print()

    certified = []

    structural_failures = 0
    candidates_without_settled = 0
    candidates_with_multiple = 0

    for number, candidate in enumerate(candidates):

        index = candidate["index"]

        filename = os.path.join(
            RAW_DIR,
            f"standby_{index:04d}.json"
        )

        if not os.path.exists(filename):
            raise RuntimeError(
                f"Missing raw file: {filename}"
            )

        with open(filename) as f:
            raw = json.load(f)

        if raw.get("interval", {}).get("index") != index:
            raise RuntimeError(
                f"Interval index mismatch in {filename}"
            )

        measurements = raw.get("measurements", {})

        if "VMon" not in measurements:
            raise RuntimeError(
                f"No VMon data in {filename}"
            )

        if "IMon" not in measurements:
            raise RuntimeError(
                f"No IMon data in {filename}"
            )

        vmon = unpack_metric(
            "VMon",
            measurements["VMon"]
        )

        imon = unpack_metric(
            "IMon",
            measurements["IMon"]
        )

        # ----------------------------------------------------
        # Structural certification.
        # ----------------------------------------------------

        vmon_names = set(vmon)
        imon_names = set(imon)

        if vmon_names != EXPECTED_CHANNELS:
            missing = EXPECTED_CHANNELS - vmon_names
            extra = vmon_names - EXPECTED_CHANNELS

            raise RuntimeError(
                f"{filename}: VMon channel identity failure\n"
                f"missing={sorted(missing)}\n"
                f"extra={sorted(extra)}"
            )

        if imon_names != EXPECTED_CHANNELS:
            missing = EXPECTED_CHANNELS - imon_names
            extra = imon_names - EXPECTED_CHANNELS

            raise RuntimeError(
                f"{filename}: IMon channel identity failure\n"
                f"missing={sorted(missing)}\n"
                f"extra={sorted(extra)}"
            )

        # Every channel should have observations only within the
        # requested candidate interval.
        candidate_begin = float(
            candidate["start_time"]
        )
        candidate_end = float(
            candidate["end_time"]
        )

        for metric_name, channels in (
            ("VMon", vmon),
            ("IMon", imon),
        ):
            for ch_name, values in channels.items():
                for timestamp in values:
                    if (
                        timestamp < candidate_begin
                        or timestamp > candidate_end
                    ):
                        raise RuntimeError(
                            f"{filename}: {metric_name} "
                            f"{ch_name} timestamp {timestamp} "
                            f"outside candidate interval"
                        )

        # ----------------------------------------------------
        # Find settled portions of this candidate interval.
        # ----------------------------------------------------

        segments = build_settled_segments(
            candidate, vmon
        )

        accepted_segments = []

        for begin, end in segments:

            duration_minutes = (
                end - begin
            ) / 60.0

            if duration_minutes >= MIN_SETTLED_MINUTES:
                accepted_segments.append(
                    (begin, end)
                )

        if not accepted_segments:
            candidates_without_settled += 1
            continue

        if len(accepted_segments) > 1:
            candidates_with_multiple += 1

        # IMPORTANT:
        #
        # Do not silently discard a second legitimate settled
        # segment.  Each accepted settled segment becomes its own
        # permanent interval.
        for begin, end in accepted_segments:

            reference = choose_reference_time(
                begin, end
            )

            certified.append({
                "index": len(certified),
                "candidate_index": index,
                "begin_time": int(begin),
                "end_time": int(end),
                "reference_time": int(reference),
            })

        if (number + 1) % 100 == 0:
            print(
                f"processed {number + 1:4d}/"
                f"{len(candidates):4d}"
            )

    # --------------------------------------------------------
    # Permanent reusable product.
    # --------------------------------------------------------

    output = {
        "standby_definition": {
            "G1_V0Set_V": 157.3,
            "G2_V0Set_V": 191.6,
            "G3_V0Set_V": 257.2,
            "G4_V0Set_V": 289.4,
            "VMon_tolerance_V": VMON_TOLERANCE_V,
            "minimum_settled_duration_minutes":
                MIN_SETTLED_MINUTES,
            "sample_spacing_seconds": STEP_SECONDS,
            "transfer_gap_channels_used": False,
        },

        "intervals": certified,
    }

    tmp_file = OUTPUT_FILE + ".tmp"

    with open(tmp_file, "w") as f:
        json.dump(output, f, indent=2)

    os.replace(tmp_file, OUTPUT_FILE)

    # --------------------------------------------------------
    # Summary.
    # --------------------------------------------------------

    print()
    print("CERTIFICATION COMPLETE")
    print("----------------------")
    print("candidate intervals       :", len(candidates))
    print(
        "without >=20 min settled  :",
        candidates_without_settled
    )
    print(
        "with multiple settled parts:",
        candidates_with_multiple
    )
    print("certified intervals       :", len(certified))
    print()
    print("Wrote:", OUTPUT_FILE)

    print()
    print("FIRST 10 CERTIFIED INTERVALS")
    print("----------------------------")

    for interval in certified[:10]:

        print(
            f'{interval["index"]:4d}  '
            f'candidate={interval["candidate_index"]:4d}  '
            f'{iso_time(interval["begin_time"])}  ->  '
            f'{iso_time(interval["end_time"])}  '
            f'ref={iso_time(interval["reference_time"])}'
        )


if __name__ == "__main__":
    main()
