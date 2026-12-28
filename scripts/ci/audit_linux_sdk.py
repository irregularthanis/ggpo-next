#!/usr/bin/env python3
"""Audit an installed Linux GGPO SDK without changing its contents."""

import argparse
import json
import platform
import re
import subprocess
from pathlib import Path

# readelf -h "Machine:" for the host architectures packages are built on.
ELF_MACHINES = {
    "x86_64": "Advanced Micro Devices X86-64",
    "aarch64": "AArch64",
}
# Symbols the linker defines in every shared object.
LINKER_SYMBOLS = {"_init", "_fini", "_edata", "_end", "__bss_start"}


# Capture one inspection command, failing if the tool reports an error.
def output(*command):
    return subprocess.run(command, check=True, text=True,
                          stdout=subprocess.PIPE).stdout


# Highest GLIBC_x.y version an ELF file requires (0.0 when none).
def max_glibc(path):
    version_text = output("readelf", "--version-info", str(path))
    versions = {tuple(map(int, match)) for match in
                re.findall(r"GLIBC_(\d+)\.(\d+)", version_text)}
    return max(versions, default=(0, 0))


# ELF executables under a consumer build tree (skipping CMake's probes).
def consumer_programs(root):
    for path in sorted(root.rglob("*")):
        if "CMakeFiles" in path.parts or not path.is_file():
            continue
        if path.suffix in (".so", ".a", ".o") or not path.stat().st_mode & 0o111:
            continue
        with path.open("rb") as handle:
            if handle.read(4) == b"\x7fELF":
                yield path


# Verify an installed SDK's library, ABI ceiling, SONAME, and exports.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--max-glibc", default="2.39")
    parser.add_argument("--report", type=Path)
    # libGGPO.a has no version references of its own until it is linked:
    # auditing programs that linked it (the installed-consumer builds) holds
    # the static library to the same ceiling.
    parser.add_argument("--consumers", type=Path, action="append", default=[],
                        help="consumer build tree whose programs must also "
                             "stay within --max-glibc")
    args = parser.parse_args()

    # The RPM installs into lib64 (since 1.1.0); the other formats into lib.
    library_dir = args.prefix.resolve() / "lib"
    if (args.prefix.resolve() / "lib64/cmake/GGPO").is_dir():
        library_dir = args.prefix.resolve() / "lib64"
    shared = sorted(library_dir.glob("libGGPO.so.*.*.*"))
    static = library_dir / "libGGPO.a"
    if not shared and not static.is_file():
        parser.error(f"no GGPO library found under {library_dir}")

    report = {"prefix": str(args.prefix), "max_glibc_allowed": args.max_glibc}
    allowed = tuple(map(int, args.max_glibc.split(".")))
    if shared:
        library = shared[-1]
        maximum = max_glibc(library)
        if maximum > allowed:
            raise SystemExit(
                f"{library.name} requires GLIBC_{maximum[0]}.{maximum[1]}, "
                f"newer than {args.max_glibc}"
            )
        # The SONAME carries the major version of the installed library file.
        major = library.name.split(".")[2]
        soname = f"libGGPO.so.{major}"
        dynamic = output("readelf", "-d", str(library))
        if f"Library soname: [{soname}]" not in dynamic:
            raise SystemExit(f"unexpected or missing SONAME in {library.name}")
        symbols = output("nm", "-D", "--defined-only", str(library))
        exports = sorted(set(re.findall(r"\b(ggpo_[A-Za-z0-9_]+)$", symbols,
                                        re.MULTILINE)))
        if not exports:
            raise SystemExit(f"no public ggpo_* symbols exported by {library.name}")
        # Since 1.1.0 the library is built with hidden visibility: nothing
        # but the ggpo_* API is exported (1.0.0 exported about 290 symbols).
        internal = sorted(name for name in
                          re.findall(r"^\S*\s+[A-Za-z]\s+(\S+)$", symbols, re.MULTILINE)
                          if not name.startswith("ggpo_") and name not in LINKER_SYMBOLS)
        if internal:
            raise SystemExit(f"{library.name} exports internal symbols: "
                             + ", ".join(internal[:10]))
        # The package is labelled with the build host's architecture.
        expected_machine = ELF_MACHINES.get(platform.machine())
        header = output("readelf", "-h", str(library))
        machine = re.search(r"Machine:\s+(.*)", header).group(1).strip()
        if expected_machine and machine != expected_machine:
            raise SystemExit(f"{library.name} is built for {machine}, "
                             f"not this host's {platform.machine()}")
        report.update({
            "library": library.name,
            "max_glibc_required": f"{maximum[0]}.{maximum[1]}",
            "soname": soname,
            "ggpo_exports": exports,
            "machine": machine,
        })
    else:
        report.update({"library": static.name, "archive": True})

    consumers = {}
    for root in args.consumers:
        programs = list(consumer_programs(root.resolve()))
        if not programs:
            raise SystemExit(f"no consumer programs found under {root}")
        for program in programs:
            needed = max_glibc(program)
            if needed > allowed:
                raise SystemExit(
                    f"{program} requires GLIBC_{needed[0]}.{needed[1]}, "
                    f"newer than {args.max_glibc}"
                )
            consumers[str(program.relative_to(root.resolve()))] = \
                f"{needed[0]}.{needed[1]}"
    if consumers:
        report["consumer_max_glibc"] = consumers

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    print(rendered, end="")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
