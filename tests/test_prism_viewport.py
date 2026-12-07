from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


CLI = Path(__file__).resolve().parents[1] / "skill/scripts/prism.py"
DEFAULT_SIZES = [(1440, 900), (1920, 1080), (1512, 982)]


class ViewportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.directory = Path(tmp.name)
        for name, css in {
            "left": "body{width:1440px;margin:0}",
            "center": "main{max-width:1280px;margin:0 auto}",
            "overflow": "main{width:2400px}",
        }.items():
            (cls.directory / (name + ".html")).write_text(
                "<!doctype html><style>header{position:fixed;inset:0 0 auto;height:1px}"
                "@media(min-width:1800px){main{color:#eee}}" + css + "</style>"
                "<header></header><main>Report</main>", encoding="utf-8")

    def run_cli(self, action, path, *args, python=sys.executable):
        medium = ["--medium", "static"] if action == "verify" else ["--axes", "medium=static"]
        return subprocess.run([python, "-B", str(CLI), action, str(path), *medium, *args],
                              capture_output=True, text=True, env={**os.environ, "PRISM_HOME": str(self.directory / "state")})

    def report(self, action, path, *args, code=0, python=sys.executable):
        run = self.run_cli(action, path, *args, python=python)
        self.assertEqual(run.returncode, code, run.stderr or run.stdout)
        self.assertTrue(run.stdout, run.stderr)
        return json.loads(run.stdout)

    def test_left_canvas_and_single_viewport(self):
        path = self.directory / "left.html"
        report = self.report("diagnose", path, code=1)
        checks = report["boundary_checks"]
        fit = checks["viewport_fit"]
        self.assertFalse(report["all_passed"])
        self.assertFalse(fit["passed"])
        self.assertEqual([(v["w"], v["h"]) for v in fit["viewports"]], DEFAULT_SIZES)
        self.assertEqual([(v["left_gap"], v["right_gap"], v["passed"]) for v in fit["viewports"]],
                         [(0, 0, True), (0, 480, False), (0, 72, False)])
        finding, = [f for f in report["findings"] if f["id"] == "B-viewport"]
        self.assertFalse(finding["waivable"])
        self.assertIn("1920x1080", finding["measured"])
        self.assertIn("scrollWidth=1920", finding["measured"])
        self.assertIn("margin-inline:auto", finding["causal_fix"])
        single = self.report("diagnose", path, "--viewports", "1440x900")
        self.assertTrue(single["all_passed"])
        self.assertEqual(single["boundary_checks"]["viewport_fit"]["viewports"], fit["viewports"][:1])
        for key in checks.keys() - {"viewport_fit"}:
            self.assertEqual(checks[key], single["boundary_checks"][key])
        self.assertEqual([f for f in report["findings"] if f["id"] != "B-viewport"], single["findings"])

    def test_centered_and_first_viewport_order(self):
        path = self.directory / "center.html"
        report = self.report("verify", path)
        fit = report["boundary_checks"]["viewport_fit"]
        self.assertTrue(report["all_passed"])
        self.assertTrue(fit["passed"])
        self.assertEqual([(v["left_gap"], v["right_gap"]) for v in fit["viewports"]],
                         [(80, 80), (320, 320), (116, 116)])
        wide_first = self.report("verify", path, "--viewports", "1920x1080,1440x900", code=1)
        self.assertFalse(wide_first["boundary_checks"]["contrast_floor"]["passed"])
        self.assertTrue(wide_first["boundary_checks"]["viewport_fit"]["passed"])

    def test_horizontal_overflow(self):
        fit = self.report("verify", self.directory / "overflow.html", code=1)["boundary_checks"]["viewport_fit"]
        self.assertFalse(fit["passed"])
        for v in fit["viewports"]:
            self.assertTrue(v["h_overflow"])
            self.assertFalse(v["passed"])
            self.assertGreaterEqual(v["scrollWidth"], 2400)

    def test_one_browser_for_three_isolated_viewports(self):
        from playwright.sync_api import Browser, BrowserContext, BrowserType, Error

        spec = importlib.util.spec_from_file_location("viewport_engine", CLI)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        launches, opened, closed, context_errors = [], [], [], []
        launch, create, close = BrowserType.launch, Browser.new_context, BrowserContext.close

        def record_launch(browser_type, *args, **kwargs):
            browser = launch(browser_type, *args, **kwargs)
            launches.append(kwargs.get("args", []))
            return browser

        def record_context(browser, **kwargs):
            try:
                context = create(browser, **kwargs)
            except Error as exc:
                context_errors.append(exc)
                raise
            opened.append((context, kwargs["viewport"]))
            return context

        def record_close(context, **kwargs):
            close(context, **kwargs)
            closed.append(context)

        with ExitStack() as stack:
            for target, name, func in ((BrowserType, "launch", record_launch), (Browser, "new_context", record_context),
                                       (BrowserContext, "close", record_close)):
                stack.enter_context(patch.object(target, name, func))
            result = engine.verify(self.directory / "center.html", medium="static")
        self.assertTrue(result["boundary_checks"]["viewport_fit"]["passed"])
        self.assertEqual([(v["width"], v["height"]) for ctx, v in opened if ctx in closed], DEFAULT_SIZES)
        self.assertEqual(len(set(closed)), 3)
        if context_errors:
            self.assertTrue(all("--single-process" in args for args in launches))
            self.assertEqual(len(launches), 1 + len(context_errors))
        else:
            self.assertEqual(len(launches), 1)

    def test_boundary_cannot_be_waived(self):
        run = self.run_cli("diagnose", self.directory / "left.html", "--waive", "B-viewport:approved")
        self.assertEqual(run.returncode, 2)
        self.assertIn("cannot be waived", run.stderr)

    def test_print_keeps_default_scan(self):
        report = self.report("verify", self.directory / "center.html", "--medium", "print")
        self.assertTrue(report["all_passed"])
        self.assertNotIn("viewport_fit", report["boundary_checks"])
        self.assertEqual(report["boundary_checks"]["geometry_integrity"]["innerWidth"], 794)
        wide = self.report("verify", self.directory / "left.html", "--medium", "print", code=1)
        self.assertNotIn("viewport_fit", wide["boundary_checks"])
        self.assertEqual(wide["boundary_checks"]["geometry_integrity"]["innerWidth"], 794)
        self.assertEqual(wide["boundary_checks"]["geometry_integrity"]["scrollWidth"], 1440)

    def test_pptx_ignores_viewports(self):
        deck = CLI.parents[2] / "examples/case1-saas-board-ppt/after-prism.pptx"
        self.assertTrue(deck.is_file())
        python = sys.executable
        for action in ("verify", "diagnose"):
            with self.subTest(action=action):
                old = self.run_cli(action, deck, python=python)
                self.assertIn(old.returncode, (0, 1), old.stderr)
                self.assertNotIn("viewport_fit", json.loads(old.stdout)["boundary_checks"])
                new = self.run_cli(action, deck, "--viewports", "320x200", python=python)
                self.assertEqual((new.returncode, new.stdout), (old.returncode, old.stdout), new.stderr)


if __name__ == "__main__":
    unittest.main()
