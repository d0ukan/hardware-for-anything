import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import autoroute, projectctl

DSN = ('(pcb board.dsn\n (network\n  (net GND (pins C1-2 U1-2))\n  (net "+3V3" (pins C1-1 U1-1))\n'
       '  (net SDA (pins U1-3 J1-1))\n  (class kicad_default GND "+3V3" SDA)\n )\n)\n')
SES = ('(session board.ses\n (routes\n  (network_out\n   (net GND (wire (path F.Cu 2000 0 0 10 10)) (via "Via[0-1]" 5 5))\n'
       '   (net SDA (wire (path B.Cu 2000 0 0 10 10)) (wire (path B.Cu 2000 10 10 20 20)))\n  )\n )\n)\n')


def state():
    return {"schema_version": 2, "project_name": "Test board", "project_code": "DR00099",
            "requirements_revision": "REQ-1", "pcb_requirements_revision": "PCB-1", "design_revision": "R01",
            "input_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "pcb_input_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "reviews": {k: {"status": "PENDING", "revision": None, "evidence": None}
                        for k in ("schematic", "pcb", "manufacturing")},
            "export_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "blocking_issues": []}


class AutorouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state = self.tmp / "workflow-state.json"
        self.state.write_text(json.dumps(state()), encoding="utf-8")
        self.dsn = self.tmp / "board.dsn"
        self.dsn.write_text(DSN, encoding="utf-8")
        self.jar = self.tmp / "freerouting.jar"
        self.jar.write_bytes(b"PK")

    def cli(self, *args):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = projectctl.main(["autoroute", *args, "--state", str(self.state)])
        return code, out.getvalue(), err.getvalue()

    def fake_run(self, returncode=0, write=True):
        def run(cmd, timeout):
            if "-version" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "", 'openjdk version "21.0.7" 2025-04-15 LTS')
            self.cmd = cmd
            if write:
                Path(cmd[cmd.index("-do") + 1]).write_text(SES, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, returncode, "", "boom" if returncode else "")
        return run

    def test_runs_headless_and_reports(self):
        with mock.patch.object(autoroute, "find_java", return_value="java"), \
                mock.patch.object(autoroute, "_exec", side_effect=self.fake_run()):
            code, out, err = self.cli(str(self.dsn), "--jar", str(self.jar), "--passes", "7")
        self.assertEqual(code, 0, err)
        self.assertIn("--gui.enabled=false", self.cmd)
        self.assertIn("-da", self.cmd)
        self.assertIn("--feature_flags.offline_mode=true", self.cmd)
        self.assertIn("ran offline", out)
        self.assertEqual(self.cmd[self.cmd.index("-mp") + 1], "7")
        self.assertIn("2 of 3 nets have routes in the session (3 wires, 1 vias)", out)
        self.assertIn("+3V3", out)
        self.assertTrue((self.tmp / "board.ses").exists())

    def test_java_need_is_read_from_the_jar(self):
        import zipfile
        with zipfile.ZipFile(self.jar, "w") as archive:
            archive.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\nImplementation-Version: 2.6.0\n")
            archive.writestr("app/freerouting/Freerouting.class", b"\xca\xfe\xba\xbe\x00\x00\x00\x45rest")
        self.assertEqual(autoroute.jar_info(self.jar), ("2.6.0", 25))
        with mock.patch.object(autoroute, "find_java", return_value="java"), \
                mock.patch.object(autoroute, "_exec", side_effect=self.fake_run()):
            code, _, err = self.cli(str(self.dsn), "--jar", str(self.jar))
        self.assertEqual(code, 2)
        self.assertIn("Freerouting 2.6.0 needs Java 25+", err)
        self.assertFalse((self.tmp / "board.ses").exists())

    def test_refuses_overwrite_without_force(self):
        (self.tmp / "board.ses").write_text("old", encoding="utf-8")
        code, _, err = self.cli(str(self.dsn), "--jar", str(self.jar))
        self.assertEqual(code, 2)
        self.assertIn("--force", err)

    def test_missing_jar_is_explained_and_nothing_downloaded(self):
        with mock.patch.dict(autoroute.os.environ, {}, clear=False), \
                mock.patch.object(autoroute, "DEFAULT_JAR", self.tmp / "none.jar"), \
                mock.patch.object(autoroute, "_exec") as run:
            autoroute.os.environ.pop(autoroute.JAR_ENV, None)
            code, _, err = self.cli(str(self.dsn))
        self.assertEqual(code, 2)
        self.assertIn("user's OK", err)
        run.assert_not_called()

    def test_old_or_missing_java(self):
        with mock.patch.object(autoroute, "find_java", return_value=None):
            self.assertIn("Java not found", self.cli(str(self.dsn), "--jar", str(self.jar))[2])
        old = subprocess.CompletedProcess([], 0, "", 'java version "1.8.0_391"')
        with mock.patch.object(autoroute, "find_java", return_value="java"), \
                mock.patch.object(autoroute, "_exec", return_value=old):
            code, _, err = self.cli(str(self.dsn), "--jar", str(self.jar))
        self.assertEqual(code, 2)
        self.assertIn("Java 8 found", err)

    def test_failure_and_timeout(self):
        with mock.patch.object(autoroute, "find_java", return_value="java"), \
                mock.patch.object(autoroute, "_exec", side_effect=self.fake_run(1, write=False)):
            code, _, err = self.cli(str(self.dsn), "--jar", str(self.jar))
        self.assertEqual(code, 2)
        self.assertIn("boom", err)

        def slow(cmd, timeout):
            if "-version" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "", 'openjdk version "25" 2025')
            raise subprocess.TimeoutExpired(cmd, 1)
        with mock.patch.object(autoroute, "find_java", return_value="java"), \
                mock.patch.object(autoroute, "_exec", side_effect=slow):
            code, _, err = self.cli(str(self.dsn), "--jar", str(self.jar), "--timeout", "1")
        self.assertEqual(code, 2)
        self.assertIn("--timeout", err)

    def test_not_a_dsn(self):
        other = self.tmp / "board.kicad_pcb"
        other.write_text("(kicad_pcb)", encoding="utf-8")
        code, _, err = self.cli(str(other), "--jar", str(self.jar))
        self.assertEqual(code, 2)
        self.assertIn(".dsn", err)


if __name__ == "__main__":
    unittest.main()
