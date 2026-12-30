#!/usr/bin/env python3
"""Read the crops of a siteflights request with one or two OpenAI-compatible vision models.

    export SITEFLIGHTS_API_BASE=https://example.com/v1
    export SITEFLIGHTS_API_KEY=...
    export SITEFLIGHTS_MODEL=one-vision-model,another    # or just one
    python3 reader/read.py PROJECT/visits/VISIT/request/request.json

Each reader is shown a cell's crop and then its context picture, and reports three
facts; the engine turns the facts into a state. Writes PROJECT/visits/VISIT/answers.json
and, beside it, one answers.usage.MODEL.json per reader. Standard library only. The
pictures are sent to the endpoint you name; nothing else is sent anywhere.
"""
import argparse
import base64
import http.client
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

# What a reader may say about each fact. Anything else is no answer.
FACTS = {"hidden": ("yes", "no"),
         "openings": ("empty", "fitted", "none", "unsure"),
         "face": ("bare", "insulation", "finished", "unsure")}
CROP = re.compile(r"^crops/[A-Za-z0-9_-]+\.jpg$")
CONTEXT = re.compile(r"^context/[A-Za-z0-9_-]+\.jpg$")
CELL_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
REQUEST_ID = re.compile(r"[0-9a-f]{16}")
MAX_REQUEST_BYTES = 1_000_000
MAX_PROMPT = 20_000
MAX_CROP_BYTES = 8_000_000
MAX_REPLY_BYTES = 1_000_000


class Stop(Exception):
    """Ends the whole run: rate limit, refused key, call cap, bad setup."""


class Failed(Exception):
    """No reply arrived for a cell, after every attempt. Not the model's answer."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # A redirect would carry the key to another address.
    def redirect_request(self, *args, **kwargs):
        return None


def inside(path, root):
    """True when `path`, with every link followed, lies under the folder `root`."""
    return os.path.realpath(path).startswith(os.path.join(os.path.realpath(root), ""))


def safe_file(path, root):
    """The real file behind `path`: a plain file that does not leave `root`."""
    real = os.path.realpath(path)
    try:
        plain = stat.S_ISREG(os.stat(real).st_mode)
    except OSError:
        plain = False
    if not plain or not inside(real, root):
        raise Stop(f"missing or unsafe file: {os.path.basename(path)}")
    return real


def read_bounded(path, cap):
    with open(path, "rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        raise Stop(f"{os.path.basename(path)} is too large")
    return data


def load_request(path):
    real = safe_file(path, os.path.dirname(os.path.abspath(path)))
    try:
        req = json.loads(read_bounded(real, MAX_REQUEST_BYTES))
        cells = req["cells"]
        assert REQUEST_ID.fullmatch(req["request"]) and isinstance(req["prompt"], str)
        assert len(req["prompt"]) <= MAX_PROMPT
        assert isinstance(cells, list) and len(cells) <= 2000
        for c in cells:
            assert CELL_ID.fullmatch(c["id"])
    except (ValueError, KeyError, TypeError, AssertionError, RecursionError):
        raise Stop("that is not a siteflights request.json")
    return req


def picture_path(folder, name, pattern):
    """A picture the request names, only if it really lies in the request folder."""
    if not isinstance(name, str) or not pattern.fullmatch(name):
        raise Stop("the request names a picture outside crops/ or context/ (or has no context: "
                   "run `siteflights request` again)")
    return safe_file(os.path.join(folder, name), folder)


def default_out(folder):
    """../answers.json of PROJECT/visits/VISIT/request, if nothing leads outside PROJECT."""
    visit = os.path.dirname(folder)
    visits = os.path.dirname(visit)
    if os.path.basename(folder) != "request" or os.path.basename(visits) != "visits":
        raise Stop("that request is not inside PROJECT/visits/VISIT/request; name the answers file with --out")
    project = os.path.dirname(visits)
    if not inside(visit, project) or not inside(folder, visit):
        raise Stop("the visit folder leads outside the project")
    return os.path.join(visit, "answers.json")


def endpoint(base):
    u = urllib.parse.urlsplit(base)
    local = u.hostname in ("localhost", "127.0.0.1", "::1")
    if not u.hostname or not (u.scheme == "https" or (u.scheme == "http" and local)):
        raise Stop("SITEFLIGHTS_API_BASE must be https (http only for this computer)")
    return base.rstrip("/") + "/chat/completions"


def opener(url):
    """No redirects; and a plain http address (this computer) is never sent to a proxy."""
    handlers = [NoRedirect]
    if urllib.parse.urlsplit(url).scheme == "http":
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def facts_of(text):
    """The model's words are untrusted: all three facts with allowed values, or None."""
    if not isinstance(text, str) or len(text) > 2000:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())

    def once(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("a key twice")
        return dict(pairs)

    try:
        value = json.loads(text, object_pairs_hook=once)
    except (ValueError, RecursionError):
        return None
    return checked(value)


def checked(value):
    if not isinstance(value, dict):
        return None
    out = {k: value.get(k) for k in FACTS}
    if all(isinstance(v, str) and v in FACTS[k] for k, v in out.items()):
        return out
    return None


def number(value):
    return value if type(value) in (int, float) and 0 <= value < 1e15 else 0


def numbers(value, name="", depth=0):
    """Every number in a small JSON object, under its dotted name."""
    if type(value) in (int, float):
        yield name, number(value)
    elif isinstance(value, dict) and depth < 4:
        for k, v in value.items():
            yield from numbers(v, f"{name}.{k}" if name else str(k), depth + 1)


KEPT_REPLIES = 100


class Usage:
    """What one reader has cost, over all the runs on these crops."""

    def __init__(self, model, request_id):
        self.total = {"reader": model, "request": request_id, "calls": 0, "input_tokens": 0,
                      "output_tokens": 0, "wall_seconds": 0.0}
        self.seconds_before = 0.0

    def resume(self, path):
        try:
            if os.path.islink(path) or not os.path.isfile(path):
                return
            old = json.loads(read_bounded(path, MAX_REQUEST_BYTES))
            if (old["reader"], old["request"]) != (self.total["reader"], self.total["request"]):
                return
            for k in ("calls", "input_tokens", "output_tokens", "wall_seconds"):
                self.total[k] = number(old[k])
            if isinstance(old.get("opencode"), list) and isinstance(old.get("opencode_totals"), dict):
                self.total["opencode"] = old["opencode"]
                self.total["opencode_totals"] = {k: number(v) for k, v in old["opencode_totals"].items()}
            self.seconds_before = self.total["wall_seconds"]
        except (OSError, ValueError, KeyError, TypeError, RecursionError, Stop):
            # Going on would write over the record of what was already spent.
            raise Stop(f"cannot read {path}: move it away to start a new cost record")

    def add(self, reply):
        u = reply.get("usage") if isinstance(reply, dict) else None
        if not isinstance(u, dict):
            return
        self.total["input_tokens"] += number(u.get("prompt_tokens"))
        self.total["output_tokens"] += number(u.get("completion_tokens"))
        # OpenCode Go's own figures (list cost, allowance): kept as sent, and added up.
        extra = u.get("opencode")
        if isinstance(extra, dict) and len(json.dumps(extra, indent=1)) <= 2000:
            kept = self.total.setdefault("opencode", [])
            kept.append(extra)
            del kept[:-KEPT_REPLIES]
            sums = self.total.setdefault("opencode_totals", {})
            for k, v in numbers(extra):
                sums[k] = sums.get(k, 0) + v


class Cap:
    """The call cap of one run, shared by all workers."""

    def __init__(self, limit):
        self.limit, self.calls = limit, 0
        self.lock = threading.Lock()

    def take(self):
        with self.lock:
            if self.calls >= self.limit:
                raise Stop(f"call cap of {self.limit} reached")
            self.calls += 1


class Client:
    def __init__(self, url, key, model, timeout, retries, cap, max_tokens, pause, usage):
        self.url, self.key, self.model = url, key, model
        self.timeout, self.retries, self.cap = timeout, retries, cap
        self.max_tokens, self.pause, self.usage = max_tokens, pause, usage
        self.stopped = ""
        self.lock = threading.Lock()
        # OpenCode Go asks every client for a session id to route one run's calls together.
        self.session = str(uuid.uuid4()) if urllib.parse.urlsplit(url).hostname == "opencode.ai" else ""
        self.opener = opener(url)

    def post(self, body):
        headers = {"Content-Type": "application/json", "User-Agent": "siteflights-reader/1"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        if self.session:
            headers["x-opencode-session"] = self.session
        request = urllib.request.Request(self.url, data=body, headers=headers)
        with self.opener.open(request, timeout=self.timeout) as reply:
            data = reply.read(MAX_REPLY_BYTES + 1)
        if len(data) > MAX_REPLY_BYTES:
            raise ValueError("reply too large")
        return json.loads(data)

    def ask(self, prompt, crop, context):
        """The facts, or None when the model replied and the reply is no answer.
        Failed when no reply arrived; Stop ends this reader's run."""
        content = [{"type": "text", "text": prompt}]
        for jpeg in (crop, context):
            picture = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
            content.append({"type": "image_url", "image_url": {"url": picture}})
        body = json.dumps({"model": self.model, "max_tokens": self.max_tokens,
                           "messages": [{"role": "user", "content": content}]}).encode()
        for attempt in range(self.retries + 1):
            if self.stopped:
                raise Stop(self.stopped)
            try:
                self.cap.take()
                with self.lock:
                    self.usage.total["calls"] += 1
                reply = self.post(body)
                with self.lock:
                    self.usage.add(reply)
                return facts_of(reply["choices"][0]["message"]["content"])
            except Stop as e:
                self.stopped = str(e)
                raise
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    self.stopped = ("the endpoint says too many requests (429); run again later"
                                    if e.code == 429 else f"the endpoint refused the call (HTTP {e.code})")
                    raise Stop(self.stopped)
                why = f"HTTP {e.code}"
            except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError,
                    RecursionError) as e:
                why = type(e).__name__
            print(f"  {self.model}: call failed ({why}), attempt {attempt + 1}", file=sys.stderr)
            if attempt < self.retries:
                time.sleep(self.pause * (attempt + 1))
        raise Failed(why)


def write_json(path, value):
    # A new file under a name nobody can plant beforehand, then moved into place.
    handle, tmp = tempfile.mkstemp(prefix=".answers-", suffix=".part",
                                   dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(handle, "w") as f:
            json.dump(value, f, indent=1)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write_answers(path, request_id, readings, ids):
    """`readings` maps each reader to {id: facts}. Every reader asked for is written,
    so one that has not read yet leaves its cells "Check this", not read once."""
    write_json(path, {"version": 1, "request": request_id, "readers": [
        {"reader": reader, "readings": [{"id": i, **(got.get(i) or {})} for i in ids]}
        for reader, got in readings.items()]})


def usage_paths(out, models):
    stem = out[:-5] if out.endswith(".json") else out
    paths = {}
    for model in models:
        slug = re.sub(r"[^A-Za-z0-9._-]", "-", model)[:80]
        path, n = f"{stem}.usage.{slug}.json", 1
        while path in paths.values():
            n += 1
            path = f"{stem}.usage.{slug}-{n}.json"
        paths[model] = path
    return paths


def earlier(path, request_id, models, ids):
    """What an interrupted run of the same crops by the same readers already read.
    Any other file with something in it is somebody's work and is not replaced."""
    got = {model: {} for model in models}
    if not os.path.exists(path):
        return got
    keep = f"{path} holds other answers; move it away or pass --fresh to replace it"
    try:
        old = json.loads(read_bounded(path, MAX_REQUEST_BYTES))
        readers = old["readers"] if "readers" in old else [old]
        for r in readers:
            filled = {x["id"]: x for x in r["readings"]
                      if x.get("state") or any(x.get(k) for k in FACTS)}
            if not filled:
                continue
            if "readers" not in old or old["request"] != request_id or r["reader"] not in got \
                    or any(x.get("state") for x in filled.values()):
                raise Stop(keep)
            got[r["reader"]] = {i: checked(x) for i, x in filled.items() if i in ids and checked(x)}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Stop(keep)
    return got


def read_all(clients, prompt, paths, readings, workers, save):
    """Ask every reader for every cell it has not read, `workers` calls at a time.
    Returns how many were asked for and how many of those calls failed."""
    def one(client, cell_id):
        if client.stopped:
            return None
        crop, context = (read_bounded(p, MAX_CROP_BYTES) for p in paths[cell_id])
        try:
            return client.ask(prompt, crop, context)
        except Stop:
            return None
        except Failed as e:
            return e

    failed = 0
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        jobs = {pool.submit(one, c, i): (c, i) for i in paths for c in clients
                if i not in readings[c.model]}
        for job in as_completed(jobs):
            client, cell_id = jobs[job]
            facts = job.result()
            if isinstance(facts, Failed):
                failed += 1
                print(f"{cell_id} {client.model}: call failed")
                facts = None
            elif facts:
                readings[client.model][cell_id] = facts
                print(f"{cell_id} {client.model}: " + " ".join(f"{k}={v}" for k, v in facts.items()))
            elif not client.stopped:
                print(f"{cell_id} {client.model}: no answer")
            save(bool(facts))
    finally:
        # An interrupted run starts no more calls.
        for c in clients:
            c.stopped = c.stopped or "interrupted"
        pool.shutdown(wait=True, cancel_futures=True)
    return len(jobs), failed


def main(argv=None):
    p = argparse.ArgumentParser(description="Read siteflights crops with one or two vision models.")
    p.add_argument("request", help="request.json written by `siteflights request`")
    p.add_argument("--out", help="answers file (default: ../answers.json)")
    p.add_argument("--crops", help="folder that holds crops/ and context/ (default: beside the request)")
    p.add_argument("--prompt-file", help="use this prompt instead of the request's")
    p.add_argument("--timeout", type=float, default=120)
    p.add_argument("--retries", type=int, default=2)
    p.add_argument("--max-calls", type=int, default=200, help="for this run, all readers together")
    p.add_argument("--max-tokens", type=int, default=6000)
    p.add_argument("--workers", type=int, default=4, help="calls at the same time")
    p.add_argument("--pause", type=float, default=2.0, help="seconds between retries")
    p.add_argument("--fresh", action="store_true", help="replace an earlier answers file")
    a = p.parse_args(argv)
    cap = Cap(a.max_calls)
    try:
        base = os.environ.get("SITEFLIGHTS_API_BASE", "")
        models = [m.strip() for m in os.environ.get("SITEFLIGHTS_MODEL", "").split(",") if m.strip()]
        if not base or not models:
            raise Stop("set SITEFLIGHTS_API_BASE and SITEFLIGHTS_MODEL (and SITEFLIGHTS_API_KEY)")
        if len(models) > 2 or len(set(models)) != len(models) or any(len(m) > 120 for m in models):
            raise Stop("SITEFLIGHTS_MODEL takes one model name, or two different ones with a comma")
        url = endpoint(base)
        req = load_request(a.request)
        folder = os.path.dirname(os.path.abspath(a.request))
        crops = a.crops or folder
        out = os.path.abspath(a.out) if a.out else default_out(folder)
        # An answers file that is a link to somewhere else is neither read nor replaced.
        if os.path.lexists(out):
            safe_file(out, os.path.dirname(out))
        prompt = req["prompt"]
        if a.prompt_file:
            prompt = read_bounded(a.prompt_file, 20_000).decode("utf-8")
        # Every picture is checked before the first one is sent.
        paths = {c["id"]: (picture_path(crops, c.get("crop"), CROP),
                           picture_path(crops, c.get("context"), CONTEXT)) for c in req["cells"]}
        readings = {m: {} for m in models} if a.fresh else earlier(out, req["request"], models, paths)
        sidecars = usage_paths(out, models)
        key = os.environ.get("SITEFLIGHTS_API_KEY", "").strip()
        clients = []
        for model in models:
            usage = Usage(model, req["request"])
            if not a.fresh:
                usage.resume(sidecars[model])
            clients.append(Client(url, key, model, a.timeout, min(max(a.retries, 0), 5), cap,
                                  a.max_tokens, a.pause, usage))
        before = {c.model: c.usage.total["calls"] for c in clients}
        read_now = 0
        started = time.monotonic()

        def save(answered):
            nonlocal read_now
            read_now += answered
            for c in clients:
                with c.lock:
                    if c.usage.total["calls"] != before[c.model]:
                        c.usage.total["wall_seconds"] = round(
                            c.usage.seconds_before + time.monotonic() - started, 1)
                        write_json(sidecars[c.model], c.usage.total)
            # Nothing read, nothing written: a failed run leaves the file as it was.
            if read_now:
                write_answers(out, req["request"], readings, paths)

        asked, failed = read_all(clients, prompt, paths, readings, min(max(a.workers, 1), 16), save)
        for c in clients:
            got = sum(1 for i in paths if i in readings[c.model])
            print(f"{c.model}: {got} answered, {len(paths) - got} without an answer")
        print(f"{'wrote' if read_now else 'left unchanged'} {out}: {cap.calls} calls")
        stopped = [c for c in clients if c.stopped and c.stopped != "interrupted"]
        for c in stopped:
            print(f"read.py: {c.model}: {c.stopped} ({cap.calls} calls)", file=sys.stderr)
        if stopped:
            return 2
        # Exit 1: something is missing that another run may get.
        if failed or (asked and not read_now):
            print(f"read.py: {failed} calls got no reply, {read_now} of {asked} cells read", file=sys.stderr)
            return 1
        return 0
    except Stop as e:
        print(f"read.py: {e} ({cap.calls} calls)", file=sys.stderr)
        return 2
    except (OSError, UnicodeError) as e:
        print(f"read.py: cannot use a file: {type(e).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
