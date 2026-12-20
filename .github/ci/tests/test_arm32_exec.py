"""arm32_exec.sh: native when the runner executes 32-bit ARM, else qemu.

The kernel refusal is reproduced with a file that has a 32-bit ARM ELF
header (which an x86_64 or AArch32-less arm64 kernel will not execute), and
`sudo` is replaced by a stub that records its commands, so no package is
installed and no binfmt entry is registered on the machine running the tests.
"""

import errno
import os
import pathlib
import platform
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = ROOT / ".github" / "ci" / "arm32_exec.sh"
ARM32_ELF = bytes.fromhex("7f454c46010101000000000000000000020028000100000000000000")


def executable(path, content):
    path.write_bytes(content)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def host_refuses_arm32():
    """True if this kernel refuses a 32-bit ARM executable (ENOEXEC).

    Not the case once qemu-arm is registered with binfmt_misc, as in the
    armeabi-v7a CI job after arm32_exec.sh ran, or on a machine with
    qemu-user-binfmt installed: those cases cannot be reproduced there.
    """
    if not (sys.platform.startswith("linux") and platform.machine() == "x86_64"):
        return False
    with tempfile.TemporaryDirectory() as directory:
        probe = executable(pathlib.Path(directory) / "probe", ARM32_ELF)
        try:
            subprocess.run([str(probe)], capture_output=True, timeout=10)
        except OSError as error:
            return error.errno == errno.ENOEXEC
    return False


@unittest.skipUnless(host_refuses_arm32(),
                     "needs a host that refuses 32-bit ARM executables "
                     "(x86_64 Linux without qemu-arm registered)")
class Arm32Exec(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.binfmt = self.dir / "binfmt"
        self.binfmt.mkdir()
        (self.binfmt / "register").write_text("")
        self.log = self.dir / "sudo.log"
        stubs = self.dir / "bin"
        stubs.mkdir()
        # The stub logs the command; `sudo tee FILE` still writes FILE so the
        # registration text can be checked.
        # When AFTER_REGISTER names a file, registering stands in for the
        # kernel: the stub copies that file over the probe, so the re-probe
        # starts (and then behaves as that file does).
        executable(stubs / "sudo", (
            "#!/bin/sh\n"
            f'echo "$*" >> {self.log}\n'
            'if [ "$1" = tee ] && [ -n "${AFTER_REGISTER:-}" ]; then\n'
            '  cp "$AFTER_REGISTER" "$PROBE"; fi\n'
            'if [ "$1" = tee ]; then shift; exec tee "$@"; fi\n').encode())
        self.env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}",
                        BINFMT_DIR=str(self.binfmt), GITHUB_OUTPUT=str(self.dir / "out"))

    def run_script(self, probe):
        return subprocess.run(["bash", str(SCRIPT), str(probe)], env=self.env,
                              capture_output=True, text=True)

    def sudo_calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_a_probe_that_starts_runs_natively(self):
        probe = executable(self.dir / "probe", b"#!/bin/sh\nexit 3\n")
        result = self.run_script(probe)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mode=native", result.stdout)
        self.assertEqual((self.dir / "out").read_text(), "mode=native\n")
        self.assertEqual(self.sudo_calls(), [])

    def test_a_refused_probe_installs_and_registers_qemu(self):
        probe = executable(self.dir / "probe", ARM32_ELF)
        result = self.run_script(probe)
        # The stub registered nothing with the real kernel, so the re-probe is
        # still refused and the script must fail rather than report qemu.
        self.assertEqual(result.returncode, 1)
        self.assertIn("still cannot run", result.stderr)
        self.assertIn("armeabi-v7a under qemu", result.stdout)
        calls = self.sudo_calls()
        self.assertIn("apt-get install -y -qq qemu-user-static", calls)
        self.assertIn(f"tee {self.binfmt}/register", calls)
        registration = (self.binfmt / "register").read_text()
        self.assertTrue(registration.startswith(":qemu-arm:M::\\x7fELF\\x01\\x01\\x01"))
        self.assertIn("\\x02\\x00\\x28\\x00:", registration)
        self.assertTrue(registration.endswith(":/usr/bin/qemu-arm-static:F\n"))

    def test_an_existing_qemu_arm_entry_is_not_registered_again(self):
        (self.binfmt / "qemu-arm").write_text("enabled\ninterpreter /usr/bin/qemu-arm-static\n")
        probe = executable(self.dir / "probe", ARM32_ELF)
        self.run_script(probe)
        self.assertNotIn(f"tee {self.binfmt}/register", self.sudo_calls())

    def test_missing_binfmt_filesystem_is_mounted(self):
        (self.binfmt / "register").unlink()
        probe = executable(self.dir / "probe", ARM32_ELF)
        self.run_script(probe)
        self.assertIn(f"mount -t binfmt_misc binfmt_misc {self.binfmt}", self.sudo_calls())


    def qemu_case(self, after_register):
        probe = executable(self.dir / "probe", ARM32_ELF)
        replacement = executable(self.dir / "after", after_register)
        self.env.update(AFTER_REGISTER=str(replacement), PROBE=str(probe))
        return self.run_script(probe)

    def test_a_probe_that_runs_under_qemu_reports_qemu(self):
        result = self.qemu_case(b"#!/bin/sh\nexit 0\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mode=qemu", result.stdout)
        self.assertEqual((self.dir / "out").read_text(), "mode=qemu\n")

    def test_a_probe_that_aborts_under_qemu_fails_clearly(self):
        # What an arm64 host without AArch32 does: the binary starts under
        # qemu-arm, bionic's personality(PER_LINUX32) is rejected, it aborts.
        result = self.qemu_case(
            b"#!/bin/sh\necho 'error setting PER_LINUX32 personality: Invalid argument' >&2\n"
            b"kill -ABRT $$\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("start under qemu-arm but crash", result.stderr)
        self.assertIn("PER_LINUX32", result.stderr)
        self.assertNotIn("mode=qemu", result.stdout)


class Workflow(unittest.TestCase):
    def test_armeabi_tests_run_the_probe_before_ctest(self):
        text = (ROOT / ".github" / "workflows" / "android-compatibility.yml").read_text()
        test_job = text[text.index("name: Android tests"):]
        probe = test_job.index(".github/ci/arm32_exec.sh build/android/bin/*/")
        ctest = test_job.index("ctest --test-dir build/android")
        self.assertLess(probe, ctest)
        self.assertIn("if: matrix.abi == 'armeabi-v7a'", test_job[:probe])

    def test_armeabi_tests_run_on_an_x86_64_runner(self):
        text = (ROOT / ".github" / "workflows" / "android-compatibility.yml").read_text()
        test_job = text[text.index("name: Android tests"):]
        self.assertIn("- {abi: armeabi-v7a, config: Release, runner: ubuntu-24.04}", test_job)
        self.assertNotIn("abi: armeabi-v7a, config: Release, runner: ubuntu-24.04-arm", test_job)


if __name__ == "__main__":
    unittest.main()
