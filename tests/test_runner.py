from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from zoo import run_scenario


class RunLifecycleTests(unittest.TestCase):
    def test_observer_surrounds_child_and_precedes_cleanup(self):
        ids = set()

        @contextmanager
        def observe(run):
            self.assertIsNone(run.returncode)
            self.assertNotIn(run.run_id, ids)
            ids.add(run.run_id)
            marker = run.workspace / "marker"
            marker.write_text("ready")
            yield
            self.assertEqual(marker.read_text(), f"demo/{run.run_id}")
            self.assertEqual(run.returncode, code)
            workspaces.append(run.workspace)

        workspaces = []
        with TemporaryDirectory() as directory:
            entry = Path(directory) / "run.py"
            for code in (0, 7):
                entry.write_text(
                    "from pathlib import Path\nfrom os import environ\n"
                    "marker = Path('marker')\nassert marker.read_text() == 'ready'\n"
                    "marker.write_text(environ['ZOO_SCENARIO'] + '/' + environ['ZOO_RUN_ID'])\n"
                    f"raise SystemExit({code})\n")
                self.assertEqual(run_scenario("demo", entry, observe=observe), code)
                self.assertFalse(workspaces[-1].exists())

    def test_launch_failure_unwinds_observer(self):
        closed = []

        @contextmanager
        def observe(run):
            try:
                yield
            finally:
                self.assertTrue(run.workspace.exists())
                self.assertIsNone(run.returncode)
                closed.append(run.workspace)

        with patch("zoo.subprocess.run", side_effect=OSError("launch failed")):
            with self.assertRaisesRegex(OSError, "launch failed"):
                run_scenario("demo", "unused", observe=observe)
        self.assertFalse(closed[0].exists())
