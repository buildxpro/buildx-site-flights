"""A rerun must not read one build's crops against another's requests.
python3 -m unittest discover bench"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class RunReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        os.makedirs(os.path.join(self.root, "bench"))
        shutil.copy(os.path.join(HERE, "run_reader.sh"), os.path.join(self.root, "bench"))
        # A stand-in reader that only records that it was called.
        self.write("reader/read.py", "open('called', 'a').write('x')\n")
        self.write("work/projects/visits.txt", "a june\nb june\n")
        for wall in "ab":
            self.write(f"work/projects/{wall}/visits/june/request/request.json", "new " + wall)
            self.write(f"work/features/{wall}-june.json", "new " + wall)

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def run_it(self):
        done = subprocess.run(["sh", "bench/run_reader.sh", "work/projects"], cwd=self.root,
                              capture_output=True, env={**os.environ, "RUNS": "1"})
        return done.returncode, os.path.exists(os.path.join(self.root, "called"))

    def test_a_first_run_saves_what_it_reads(self):
        self.assertEqual(self.run_it(), (0, True))
        for kind in ("requests", "features"):
            with open(os.path.join(self.root, f"bench/results/{kind}/b-june.json")) as f:
                self.assertEqual(f.read(), "new b")
        self.assertEqual(self.run_it()[0], 0)

    def test_saved_files_from_another_build_stop_it_before_any_call(self):
        for kind in ("requests", "features"):
            self.write(f"bench/results/{kind}/b-june.json", "old")
            self.assertEqual(self.run_it(), (1, False), kind)
            os.remove(os.path.join(self.root, f"bench/results/{kind}/b-june.json"))


if __name__ == "__main__":
    unittest.main()
