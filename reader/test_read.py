"""Offline tests: a fake endpoint on this computer. python3 -m unittest discover reader"""
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import read

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench", "unseen"))
import run  # noqa: E402

KEY = "sk-test-do-not-print"
REQ = "0123456789abcdef"


def said(face="bare", hidden="no", openings="fitted"):
    return json.dumps({"hidden": hidden, "openings": openings, "face": face})


def with_usage(content):
    return (content, {"prompt_tokens": 100, "completion_tokens": 7,
                      "opencode": {"cost": 0.5, "allowance": 0.25}})


class Fake(BaseHTTPRequestHandler):
    script = []  # (status, content) per call; the last one repeats
    by_model = {}  # a script of its own for a model
    seen = []
    lock = threading.Lock()

    weekly = 0
    gets = []

    def do_GET(self):
        Fake.gets.append(self.path)
        if Fake.weekly == 302:
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"usage": {"weekly": {"percent": Fake.weekly}}}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with Fake.lock:
            Fake.seen.append((self.path, self.headers.get("Authorization"), body))
            script = Fake.by_model.get(body["model"])
            if script:
                status, content = script.pop(0) if len(script) > 1 else script[0]
            else:
                status, content = Fake.script[min(len(Fake.seen), len(Fake.script)) - 1]
        if content == "cut off":
            self.wfile.write(b"HTTP/1.0 200 OK\r\nContent-Length: 500\r\n\r\n{")
            return
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/elsewhere")
        self.end_headers()
        if status == 200 and content == "deep":
            self.wfile.write(b"[" * 200_000)
        elif status == 200:
            usage = {}
            if isinstance(content, tuple):
                content, usage = content[0], {"usage": content[1]}
            self.wfile.write(json.dumps({"choices": [{"message": {"content": content}}], **usage}).encode())

    def log_message(self, *args):
        pass


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "visits", "v", "request")
        os.makedirs(os.path.join(self.root, "crops"))
        os.makedirs(os.path.join(self.root, "context"))
        self.request = os.path.join(self.root, "request.json")
        self.answers = os.path.join(self.tmp.name, "visits", "v", "answers.json")
        self.write_request(["crops/a.jpg", "crops/b.jpg"])
        for name in "ab":
            for folder, what in (("crops", b"crop "), ("context", b"context ")):
                with open(os.path.join(self.root, folder, name + ".jpg"), "wb") as f:
                    f.write(what + name.encode())
        Fake.seen, Fake.by_model = [], {}
        os.environ.update(SITEFLIGHTS_API_BASE=f"http://127.0.0.1:{self.server.server_port}/v1",
                          SITEFLIGHTS_API_KEY=KEY, SITEFLIGHTS_MODEL="fake")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def write_request(self, crops, request_id=REQ, contexts=None):
        contexts = contexts or ["context/a.jpg", "context/b.jpg"]
        cells = [{"id": f"r0c{i}-0", "crop": c, "context": contexts[i]} for i, c in enumerate(crops)]
        with open(self.request, "w") as f:
            json.dump({"request": request_id, "prompt": "name it", "cells": cells}, f)

    def run_reader(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = read.main([self.request, "--pause", "0", "--workers", "1", *extra])
        self.assertNotIn(KEY, out.getvalue())
        return code, out.getvalue()

    def answered(self):
        with open(self.answers) as f:
            a = json.load(f)
        self.assertEqual(a["request"], REQ)
        return a["readers"]

    def faces(self, reader=0):
        return [r.get("face", "") for r in self.answered()[reader]["readings"]]

    def sidecar(self, model="fake"):
        with open(self.answers[:-5] + f".usage.{model}.json") as f:
            return json.load(f)

    def test_answers_are_written(self):
        Fake.script = [(200, said("bare")), (200, "```json\n" + said("finished") + "\n```")]
        self.assertEqual(self.run_reader()[0], 0)
        self.assertEqual(self.answered(), [{"reader": "fake", "readings": [
            {"id": "r0c0-0", "hidden": "no", "openings": "fitted", "face": "bare"},
            {"id": "r0c1-0", "hidden": "no", "openings": "fitted", "face": "finished"}]}])
        path, key, body = Fake.seen[0]
        self.assertEqual((path, key), ("/v1/chat/completions", "Bearer " + KEY))
        self.assertEqual((body["model"], body["max_tokens"]), ("fake", 6000))
        self.assertNotIn("temperature", body)
        content = body["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "text", "text": "name it"})
        sent = [base64.b64decode(c["image_url"]["url"].split(",")[1]) for c in content[1:]]
        self.assertEqual(sent, [b"crop a", b"context a"])

    def test_two_readers_and_what_they_cost(self):
        os.environ["SITEFLIGHTS_MODEL"] = "one, two"
        Fake.by_model = {"one": [(200, with_usage(said("bare")))], "two": [(200, said("insulation"))]}
        self.assertEqual(self.run_reader("--workers", "4")[0], 0)
        self.assertEqual([r["reader"] for r in self.answered()], ["one", "two"])
        self.assertEqual((self.faces(0), self.faces(1)), (["bare"] * 2, ["insulation"] * 2))
        one = self.sidecar("one")
        self.assertEqual((one["calls"], one["input_tokens"], one["output_tokens"]), (2, 200, 14))
        self.assertEqual(one["opencode_totals"], {"cost": 1.0, "allowance": 0.5})
        self.assertEqual(len(one["opencode"]), 2)
        two = self.sidecar("two")
        self.assertEqual((two["calls"], two["input_tokens"]), (2, 0))
        self.assertNotIn("opencode", two)
        self.assertGreaterEqual(two["wall_seconds"], 0)

    def test_one_reader_stopping_does_not_lose_the_other_and_it_resumes(self):
        os.environ["SITEFLIGHTS_MODEL"] = "one,two"
        Fake.by_model = {"one": [(200, said())], "two": [(429, "")]}
        code, out = self.run_reader()
        self.assertEqual(code, 2)
        self.assertIn("two: the endpoint says too many requests", out)
        self.assertEqual(len(Fake.seen), 3)
        self.assertEqual((self.faces(0), self.faces(1)), (["bare"] * 2, ["", ""]))
        Fake.seen, Fake.by_model = [], {"two": [(200, said("finished"))]}
        self.assertEqual(self.run_reader()[0], 0)
        self.assertEqual([body["model"] for _, _, body in Fake.seen], ["two", "two"])
        self.assertEqual((self.faces(0), self.faces(1)), (["bare"] * 2, ["finished"] * 2))
        self.assertEqual(self.sidecar("two")["calls"], 3)

    def test_the_call_cap_holds_with_many_workers(self):
        os.environ["SITEFLIGHTS_MODEL"] = "one,two"
        Fake.script = [(200, said())]
        self.assertEqual(self.run_reader("--workers", "8", "--max-calls", "3")[0], 2)
        self.assertEqual(len(Fake.seen), 3)
        self.assertEqual(sum(bool(f) for f in self.faces(0) + self.faces(1)), 3)

    def test_more_than_two_readers_or_one_twice_is_refused(self):
        for models in ("a,b,c", "a,a", " , "):
            os.environ["SITEFLIGHTS_MODEL"] = models
            self.assertEqual(self.run_reader()[0], 2, models)
        self.assertEqual(Fake.seen, [])

    def test_anything_else_is_no_answer(self):
        for text in ["probably bare", said("brick"), said("Bare"), said(hidden=True), '["bare"]',
                     '{"hidden":"no","openings":"fitted"}', '{"state":"open"}', "[" * 1500, "", None, 5,
                     'sure: ' + said(), '{"face":"bare","hidden":"no","openings":"fitted","face":"finished"}']:
            self.assertIsNone(read.facts_of(text), repr(text)[:40])
        self.assertEqual(read.facts_of(said("unsure"))["face"], "unsure")

    def test_429_stops_at_once_and_keeps_what_it_has(self):
        Fake.script = [(200, said()), (429, "")]
        self.assertEqual(self.run_reader()[0], 2)
        self.assertEqual(len(Fake.seen), 2)
        self.assertEqual(self.faces(), ["bare", ""])
        # The next run asks only for what is missing.
        Fake.seen, Fake.script = [], [(200, said("finished"))]
        self.assertEqual(self.run_reader()[0], 0)
        self.assertEqual(len(Fake.seen), 1)
        self.assertEqual(self.faces(), ["bare", "finished"])

    def test_retries_are_bounded(self):
        Fake.script = [(500, "")]
        self.assertEqual(self.run_reader("--retries", "1")[0], 1)
        self.assertEqual(len(Fake.seen), 4)
        self.assertFalse(os.path.exists(self.answers))

    def test_a_cut_off_or_absurd_reply_is_a_failed_attempt_and_loses_nothing(self):
        for broken in ("cut off", "deep"):
            Fake.seen, Fake.script = [], [(200, said()), (200, broken)]
            code, out = self.run_reader("--fresh", "--retries", "1")
            self.assertEqual(code, 1, out)
            self.assertEqual(len(Fake.seen), 3)
            self.assertEqual(self.faces(), ["bare", ""])

    def test_exit_says_whether_anything_is_missing(self):
        # Replies that are no answer: nothing was read.
        Fake.script = [(200, "no idea")]
        self.assertEqual(self.run_reader()[0], 1)
        # One of two read, the other replied unusably: the run did what it could.
        Fake.seen, Fake.script = [], [(200, said()), (200, "no idea")]
        self.assertEqual(self.run_reader()[0], 0)
        # Everything read already: nothing to do is not a failure.
        Fake.seen, Fake.script = [], [(200, said())]
        self.assertEqual(self.run_reader()[0], 0)
        Fake.seen = []
        self.assertEqual((self.run_reader()[0], Fake.seen), (0, []))

    def run_unseen(self, *extra):
        out = io.StringIO()
        argv, here = sys.argv, run.HERE
        run.HERE = self.tmp.name
        sys.argv = ["run.py", os.path.join(self.tmp.name, "projects"), *extra]
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = run.main()
        finally:
            sys.argv, run.HERE = argv, here
        return code, out.getvalue()

    def unseen_project(self):
        folder = os.path.join(self.tmp.name, "projects", "w", "visits", "may", "request")
        os.makedirs(os.path.dirname(folder))
        os.rename(self.root, folder)
        path = os.path.join(folder, "request.json")
        with open(path) as f:
            req = json.load(f)
        for i, c in enumerate(req["cells"]):
            c.update(row=0, col=i)
        with open(path, "w") as f:
            json.dump(req, f)
        with open(os.path.join(self.tmp.name, "order.txt"), "w") as f:
            f.write("w may 1 1\nw may 1 2\n")

    def saved(self, model="m"):
        path = os.path.join(self.tmp.name, "runs", f"{model}-run1.jsonl")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(line) for line in f]

    def test_an_outage_is_not_saved_and_an_unusable_reply_is(self):
        self.unseen_project()
        Fake.script = [(500, "")]
        sleep, read.time.sleep = read.time.sleep, lambda s: None
        try:
            self.assertEqual(self.run_unseen("m", "1", "--workers", "1")[0], 1)
            self.assertEqual(self.saved(), [])
            Fake.seen, Fake.script = [], [(200, "no idea")]
            self.assertEqual(self.run_unseen("m", "1", "--workers", "1")[0], 0)
        finally:
            read.time.sleep = sleep
        self.assertEqual([x["facts"] for x in self.saved()], [None, None])

    def test_gemini_stops_at_the_weekly_limit_and_the_key_follows_no_redirect(self):
        self.unseen_project()
        Fake.script = [(200, said())]
        for Fake.weekly, model in ((96, "gemini-x"), (302, "gemini-x")):
            Fake.gets = []
            self.assertEqual(self.run_unseen(model, "1")[0], 1)
            self.assertEqual((Fake.seen, Fake.gets), ([], ["/v1/usage"]))
        Fake.weekly, Fake.gets = 95, []
        self.assertEqual(self.run_unseen("gemini-x", "1")[0], 0)
        self.assertEqual(len(self.saved("gemini-x")), 2)
        Fake.gets = []
        self.assertEqual(self.run_unseen("other", "1")[0], 0)
        self.assertEqual(Fake.gets, [])

    def test_call_cap(self):
        Fake.script = [(500, "")]
        self.assertEqual(self.run_reader("--max-calls", "3")[0], 2)
        self.assertEqual(len(Fake.seen), 3)

    def test_refused_and_redirected_calls_stop(self):
        for status in (401, 302):
            Fake.seen, Fake.script = [], [(status, "")]
            self.assertEqual(self.run_reader()[0], 2)
            self.assertEqual(len(Fake.seen), 1)

    def test_no_crop_outside_the_request_folder(self):
        secret = os.path.join(self.tmp.name, "secret.jpg")
        with open(secret, "wb") as f:
            f.write(b"private")
        os.symlink(secret, os.path.join(self.root, "crops", "link.jpg"))
        os.symlink(secret, os.path.join(self.root, "context", "link.jpg"))
        Fake.script = [(200, said())]
        for bad in ["../secret.jpg", "crops/../../secret.jpg", secret, "crops/link.jpg", None]:
            self.write_request(["crops/a.jpg", bad])
            self.assertEqual(self.run_reader()[0], 2, bad)
        for bad in ["context/../../secret.jpg", "crops/a.jpg", "context/link.jpg", ""]:
            self.write_request(["crops/a.jpg", "crops/b.jpg"], contexts=["context/a.jpg", bad])
            self.assertEqual(self.run_reader()[0], 2, bad)
        self.assertEqual(Fake.seen, [])

    def test_session_header_only_for_the_host_that_asks(self):
        args = ("k", "m", 1, 0, read.Cap(1), 10, 0, None)
        self.assertTrue(read.Client("https://opencode.ai/zen/go/v1/chat/completions", *args).session)
        self.assertFalse(read.Client("https://example.com/v1/chat/completions", *args).session)

    def outside(self, name, text="keep me"):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        path = os.path.join(other.name, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def content(self, path):
        with open(path) as f:
            return f.read()

    def test_a_planted_part_file_is_never_followed(self):
        victim = self.outside("victim")
        os.symlink(victim, self.answers + ".part")
        os.symlink(victim, self.answers[:-5] + ".usage.fake.json")
        Fake.script = [(200, said())]
        self.assertEqual(self.run_reader()[0], 0)
        self.assertEqual(self.content(victim), "keep me")
        self.assertEqual(self.faces(), ["bare", "bare"])

    def test_answers_that_link_elsewhere_are_refused(self):
        victim = self.outside("victim")
        os.symlink(victim, self.answers)
        self.assertEqual(self.run_reader()[0], 2)
        self.assertEqual(self.run_reader("--fresh")[0], 2)
        self.assertEqual((Fake.seen, self.content(victim)), ([], "keep me"))

    def test_folders_that_leave_the_project_are_refused(self):
        for folder in (os.path.dirname(self.root), self.root):
            away = os.path.dirname(self.outside("x"))
            moved = os.path.join(away, "moved")
            os.rename(folder, moved)
            os.symlink(moved, folder)
            self.assertEqual(self.run_reader()[0], 2, folder)
            os.remove(folder)
            os.rename(moved, folder)
        self.assertEqual(Fake.seen, [])

    def test_a_request_file_that_links_elsewhere_is_refused(self):
        away = self.outside("request.json", self.content(self.request))
        os.remove(self.request)
        os.symlink(away, self.request)
        self.assertEqual(self.run_reader()[0], 2)
        self.assertEqual(Fake.seen, [])

    def test_the_request_id_is_sixteen_hex(self):
        for bad in ["abc", REQ + "\n", REQ.upper(), "../../" + REQ, 7]:
            self.write_request(["crops/a.jpg"], bad)
            self.assertEqual(self.run_reader()[0], 2, repr(bad))
        self.assertEqual(Fake.seen, [])

    def test_another_readers_answers_are_kept(self):
        def readers(request_id, reader):
            return {"version": 1, "request": request_id, "readers": [
                {"reader": reader, "readings": [{"id": "r0c0-0", "face": "bare"}]}]}

        by_hand = {"version": 1, "request": REQ, "reader": "fake",
                   "readings": [{"id": "r0c0-0", "state": "clad"}]}
        for value in (by_hand, readers("f" * 16, "fake"), readers(REQ, "other-model")):
            old = json.dumps(value)
            with open(self.answers, "w") as f:
                f.write(old)
            self.assertEqual(self.run_reader()[0], 2, old)
            self.assertEqual(self.content(self.answers), old)
        # Asked for, but the key is refused: still nothing is lost.
        Fake.script = [(401, "")]
        self.assertEqual(self.run_reader("--fresh")[0], 2)
        self.assertEqual(self.content(self.answers), old)
        Fake.seen, Fake.script = [], [(200, said("finished"))]
        self.assertEqual(self.run_reader("--fresh")[0], 0)
        self.assertEqual(self.faces(), ["finished", "finished"])

    def test_a_blank_template_copy_is_replaced_and_a_broken_file_is_not(self):
        Fake.script = [(200, said())]
        with open(self.answers, "w") as f:
            f.write('{"request": "1", "reader": "by hand", "readings": [{"id": "r0c0-0", "state": ""}]}')
        self.assertEqual(self.run_reader()[0], 0)
        with open(self.answers, "w") as f:
            f.write('{"readings": [ typo')
        self.assertEqual(self.run_reader()[0], 2)
        self.assertEqual(self.content(self.answers), '{"readings": [ typo')

    def test_nothing_read_writes_nothing(self):
        for status in (401, 429, 500):
            Fake.seen, Fake.script = [], [(status, "")]
            self.run_reader()
            self.assertFalse(os.path.exists(self.answers), status)

    def test_plain_http_to_another_computer_is_refused(self):
        os.environ["SITEFLIGHTS_API_BASE"] = "http://example.com/v1"
        self.assertEqual(self.run_reader()[0], 2)


if __name__ == "__main__":
    unittest.main()
