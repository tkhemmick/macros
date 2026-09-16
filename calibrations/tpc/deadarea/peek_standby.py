import re
from datetime import datetime

filename = "test_hv.jnk"
target = 289.4

observations = []

# Lines of interest look like:
#
# 2025-07-10T12:34:56-04:00 289.4

pattern = re.compile(
    r'^(\d{4}-\d{2}-\d{2}T\S+)\s+([-+0-9.eE]+)\s*$'
)

with open(filename) as f:
    for line in f:
        m = pattern.match(line.strip())
        if not m:
            continue

        timestamp = datetime.fromisoformat(m.group(1))
        value = float(m.group(2))

        observations.append((timestamp, value))


print("Transition records found:", len(observations))
print()

# ------------------------------------------------------------
# Every transition TO 289.4 begins a candidate interval.
# The next transition away from 289.4 ends it.
# ------------------------------------------------------------

intervals = []

for i, (start_time, value) in enumerate(observations):

    if value != target:
        continue

    if i + 1 >= len(observations):
        # History ends while still at 289.4.
        intervals.append((start_time, None, None))
        continue

    end_time = observations[i + 1][0]
    duration = end_time - start_time

    intervals.append(
        (start_time, end_time, duration)
    )

# ------------------------------------------------------------
# Require a credible standby plateau.
#
# With 5-minute sampling, a 20-minute interval corresponds to
# at least four consecutive observations at the standby setting.
# ------------------------------------------------------------

MIN_STANDBY_MINUTES = 20.0

accepted_intervals = []

for start_time, end_time, duration in intervals:

    if duration is None:
        continue

    minutes = duration.total_seconds() / 60.0

    if minutes >= MIN_STANDBY_MINUTES:
        accepted_intervals.append(
            (start_time, end_time, duration)
        )
    
    

print("Candidate 289.4-V intervals:", len(intervals))
print()

print(
    f"{'Index':>5}  "
    f"{'Start':25}  "
    f"{'End':25}  "
    f"{'Minutes':>10}"
)

print("-" * 82)

print("Accepted intervals:",
      len(accepted_intervals),
      f"(minimum {MIN_STANDBY_MINUTES:g} minutes)")
print()

for index, (start_time, end_time, duration) in enumerate(accepted_intervals):

    if end_time is None:
        print(
            f"{index:5d}  "
            f"{start_time.isoformat():25}  "
            f"{'END OF DATA':25}  "
            f"{'---':>10}"
        )
        continue

    minutes = duration.total_seconds() / 60.0

    print(
        f"{index:5d}  "
        f"{start_time.isoformat():25}  "
        f"{end_time.isoformat():25}  "
        f"{minutes:10.1f}"
    )


# ------------------------------------------------------------
# Crude duration distribution for the first peek.
# No cuts are being made.
# ------------------------------------------------------------

bins = [
    (0, 10),
    (10, 30),
    (30, 60),
    (60, 120),
    (120, 360),
    (360, 720),
    (720, 1440),
    (1440, float("inf"))
]

print()
print("DURATION DISTRIBUTION")
print("---------------------")

durations = [
    duration.total_seconds() / 60.0
    for _, _, duration in intervals
    if duration is not None
]

for low, high in bins:

    count = sum(
        low <= x < high
        for x in durations
    )

    if high == float("inf"):
        label = f">= {low:g} min"
    else:
        label = f"{low:g} - {high:g} min"

    print(f"{label:18} {count:6d}")
