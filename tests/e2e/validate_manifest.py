#!/usr/bin/env python3
"""Require one passing report for every native platform/role assignment."""

import argparse
import json
from pathlib import Path

from run_matrix import generate_matrix, validate_matrix

# MinGW-built peers (player 1) against MSVC Windows and Linux peers. Generic
# peer fixture only: Vector War is not built with MinGW.
MINGW_SCENARIOS = ("mingw-windows", "mingw-linux")

# Android peers against every platform in both player orders. Vector War has
# no MinGW build, so MinGW pairs are generic-fixture only.
ANDROID_SMOKE_SCENARIOS = ("android-android", "android-linux", "linux-android",
                           "android-windows", "windows-android",
                           "android-mingw", "mingw-android")
ANDROID_VECTORWAR_SCENARIOS = ("android-android", "android-linux", "linux-android",
                               "android-windows", "windows-android")

# macOS peers against Linux, Windows, Android and macOS, in both player
# orders, with both fixtures (their own capped matrix job).
MACOS_SCENARIOS = ("macos-linux", "linux-macos", "macos-windows",
                   "windows-macos", "macos-android", "android-macos",
                   "macos-macos")


def build_manifest(root, excused=()):
    """Validate one passing report per fixture/scenario and return the manifest.

    excused: (fixture, scenario) macOS pairs that GitHub gave no macOS runner
    (see .github/ci/runner_availability.py); they need no report.
    """
    root = Path(root)
    reports = []
    for path in root.rglob("report.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("result") != "pass":
            raise ValueError(f"non-passing report: {path}")
        reports.append(report)
    base = [item["scenario"] for item in validate_matrix(generate_matrix())]
    expected = ({("smoke", scenario) for scenario in base} |
                {("vectorwar", f"vectorwar-{scenario}") for scenario in base} |
                {("smoke", scenario) for scenario in MINGW_SCENARIOS} |
                {("smoke", scenario) for scenario in ANDROID_SMOKE_SCENARIOS} |
                {("vectorwar", f"vectorwar-{scenario}")
                 for scenario in ANDROID_VECTORWAR_SCENARIOS} |
                {("smoke", scenario) for scenario in MACOS_SCENARIOS} |
                {("vectorwar", f"vectorwar-{scenario}")
                 for scenario in MACOS_SCENARIOS})
    macos = ({("smoke", scenario) for scenario in MACOS_SCENARIOS} |
             {("vectorwar", f"vectorwar-{scenario}") for scenario in MACOS_SCENARIOS})
    excused = set(excused)
    if excused - macos:
        raise ValueError(f"only macOS pairs can be excused: {sorted(excused - macos)}")
    identities = [
        (report.get("fixture"), report.get("scenario")) for report in reports
    ]
    if len(identities) != len(set(identities)):
        raise ValueError(f"duplicate fixture/scenario reports: {identities}")
    if set(identities) - expected or expected - excused - set(identities):
        raise ValueError(
            f"incomplete fixture/scenario reports: "
            f"expected={sorted(expected)}, actual={identities}"
        )
    manifest = {"schema": 1, "scenarios": sorted(identities),
                "reports": reports, "result": "pass"}
    missing = sorted(expected - set(identities))
    if missing:
        manifest["excused_no_macos_runner"] = missing
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--excused", type=Path,
                        help="fixture:scenario lines that got no macOS runner")
    args = parser.parse_args()
    excused = []
    if args.excused and args.excused.is_file():
        excused = [tuple(line.split(":", 1))
                   for line in args.excused.read_text(encoding="utf-8").split()]
    manifest = build_manifest(args.root, excused)
    rendered = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    print(rendered, end="")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
