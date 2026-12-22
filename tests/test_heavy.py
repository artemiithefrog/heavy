"""Runs the real script against a temporary slot folder: python3 -m unittest discover tests"""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HEAVY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "heavy")

# Appends "start <name> <time>" and "end <name> <time>" to a log around a short sleep.
JOB = """
import sys, time
name, log, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
def say(what):
    with open(log, "a") as f:
        f.write(f"{what} {name} {time.time()}\\n")
say("start"); time.sleep(seconds); say("end")
"""


class HeavyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "log")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("HEAVY_")}
        self.env["HEAVY_DIR"] = os.path.join(self.tmp.name, "heavy")

    def start(self, *args, slots=2):
        process = subprocess.Popen(
            [sys.executable, HEAVY, *args], env=dict(self.env, HEAVY_SLOTS=str(slots)),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.finish, process)
        return process

    @staticmethod
    def finish(process):
        if process.poll() is None:
            process.kill()
        process.communicate()

    def run_heavy(self, *args, slots=2):
        process = self.start(*args, slots=slots)
        out, err = process.communicate(timeout=30)
        return process.returncode, out, err

    def job(self, name, seconds, slots=2):
        return self.start(sys.executable, "-c", JOB, name, self.log, str(seconds), slots=slots)

    def events(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [line.split() for line in f]

    def wait_for(self, condition, timeout=15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if condition():
                return
            time.sleep(0.05)
        self.fail("timed out")

    def test_exit_code_is_the_commands_own(self):
        self.assertEqual(self.run_heavy("sh", "-c", "exit 7")[0], 7)

    def test_killed_command_reports_the_signal(self):
        self.assertEqual(self.run_heavy("sh", "-c", "kill -TERM $$")[0], 128 + signal.SIGTERM)

    def test_missing_command(self):
        code, _, err = self.run_heavy("no-such-command-here")
        self.assertEqual(code, 127)
        self.assertNotIn("Traceback", err)

    def test_bad_limit(self):
        self.assertEqual(self.run_heavy("-n")[0], 2)
        self.assertEqual(self.run_heavy("-n", "many", "true")[0], 2)

    def test_never_more_jobs_than_slots(self):
        jobs = [self.job(f"job{i}", 0.7) for i in range(5)]
        for job in jobs:
            job.communicate(timeout=40)
            self.assertEqual(job.returncode, 0)
        running = most = 0
        for what, _, _ in sorted(self.events(), key=lambda e: float(e[2])):
            running += 1 if what == "start" else -1
            most = max(most, running)
        self.assertEqual(len(self.events()), 10)
        self.assertEqual(most, 2)

    def test_first_come_first_served(self):
        first = self.job("first", 2, slots=1)
        self.wait_for(lambda: self.events())
        queue = os.path.join(self.env["HEAVY_DIR"], "queue")
        others = []
        for i, name in enumerate(("second", "third"), start=1):
            others.append(self.job(name, 0.1, slots=1))
            self.wait_for(lambda: len(os.listdir(queue)) == i)
        for job in (first, *others):
            job.communicate(timeout=30)
        self.assertEqual([e[1] for e in self.events() if e[0] == "start"], ["first", "second", "third"])

    def test_nested_heavy_does_not_wait_for_itself(self):
        code, out, _ = self.run_heavy(sys.executable, HEAVY, "echo", "inside", slots=1)
        self.assertEqual((code, out.strip()), (0, "inside"))

    def test_slot_is_free_after_the_command_is_killed(self):
        job = self.job("long", 60, slots=1)
        self.wait_for(lambda: self.events())
        job.send_signal(signal.SIGTERM)
        job.communicate(timeout=10)
        self.assertEqual(self.run_heavy("true", slots=1)[0], 0)

    def test_status(self):
        self.job("busy", 5, slots=1)
        self.wait_for(lambda: self.events())
        self.job("next", 0.1, slots=1)
        self.wait_for(lambda: len(os.listdir(os.path.join(self.env["HEAVY_DIR"], "queue"))) == 1)
        out = self.run_heavy("status", slots=1)[1]
        self.assertIn("running (1 of 1 slots)", out)
        self.assertIn("waiting: 1", out)


if __name__ == "__main__":
    unittest.main()
