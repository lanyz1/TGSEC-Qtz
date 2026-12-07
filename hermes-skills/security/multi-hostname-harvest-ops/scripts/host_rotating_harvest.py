#!/usr/bin/env python3
"""Hostname-rotating collector for one backend reachable under N hostnames.

Usage:
    python3 host_rotating_harvest.py \
        --accounts accounts.json --hosts hosts.txt \
        --jobs jobs.jsonl --out rows.jsonl [--sleep 0.4] [--workers 2]

  accounts.json : [{"phone": "...", "pw": "..."}, ...]
  hosts.txt     : one base URL per line, e.g. https://a.example.com
  jobs.jsonl    : {"key": "<stable id>", "path": "/api/v1/..."}
                  (path is appended verbatim to the host base)
  rows.jsonl    : appended per finished job: {"key","ok","code","items"}

Resume: keys that already appear in --out with ok=1 are skipped.

DO NOT "improve" these away -- they are the whole point:
  * one session bound to (account, host); host rotates on 429, session re-login
    ONLY on 401
  * never re-login on a page counter; that self-DDoSes the login route
  * 429 -> switch host (limits are bucketed per Host on most Laravel apps)
"""
import argparse
import json
import random
import threading
import time

import requests


class Session(object):
    def __init__(self, host, acc, sleep):
        self.host = host.rstrip("/")
        self.acc = acc
        self.sleep = sleep
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
        })
        self.logged = False
        self.token = None

    def login(self):
        self.logged = False
        self.token = None
        try:
            # XSRF cookie preflight (Laravel/Sanctum style); adapt per target.
            self.s.get(self.host + "/api/v1/session", timeout=20)
            xs = self.s.cookies.get("XSRF-TOKEN")
            h = {"Content-Type": "application/json"}
            if xs:
                from urllib.parse import unquote
                h["X-XSRF-TOKEN"] = unquote(xs)
            payload = {}
            if "phone" in self.acc:
                payload["phone"] = self.acc["phone"]
            if "pw" in self.acc:
                payload["password"] = self.acc["pw"]
            payload.update(self.acc.get("extra", {}))
            r = self.s.post(self.host + "/api/v1/login", json=payload, headers=h, timeout=25)
            if r.status_code == 200:
                d = r.json().get("data") or {}
                self.token = d.get("token") or d.get("access_token")
                if self.token:
                    self.s.headers["Authorization"] = "Bearer " + self.token
                self.logged = True
            return r.status_code
        except Exception:
            return -1

    def get(self, path):
        if not self.logged:
            self.login()
        time.sleep(self.sleep)
        try:
            r = self.s.get(self.host + path, timeout=25)
        except Exception:
            return -1, None
        return r.status_code, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--accounts", required=True)
    ap.add_argument("--hosts", required=True)
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sleep", type=float, default=0.4)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()

    accounts = json.load(open(a.accounts))
    hosts = [l.strip() for l in open(a.hosts) if l.strip() and not l.startswith("#")]
    jobs = [json.loads(l) for l in open(a.jobs) if l.strip()]

    done = set()
    try:
        for l in open(a.out):
            try:
                j = json.loads(l)
            except Exception:
                continue
            if j.get("ok"):
                done.add(j.get("key"))
    except FileNotFoundError:
        pass

    todo = [j for j in jobs if j.get("key") not in done]
    print("jobs %d done %d todo %d hosts %d" % (len(jobs), len(done), len(todo), len(hosts)))

    lock = threading.Lock()
    fh = open(a.out, "a", encoding="utf-8")
    stats = {"ok": 0, "401": 0, "404": 0, "429": 0, "err": 0}
    queue = list(todo)

    def worker(wid):
        sess = Session(hosts[wid % len(hosts)], accounts[wid % len(accounts)], a.sleep)
        cooldown = {}
        while True:
            with lock:
                if not queue:
                    return
                job = queue.pop(0)
            key = job.get("key")
            path = job["path"]
            got = None
            for attempt in range(6):
                now = time.time()
                if cooldown.get(sess.host, 0) > now:
                    sess.host = hosts[(hosts.index(sess.host) + 1) % len(hosts)]
                    sess.logged = False
                    sess.s = requests.Session()
                    sess.s.headers.update({"X-Requested-With": "XMLHttpRequest"})
                code, r = sess.get(path)
                if code == 401:
                    with lock:
                        stats["401"] += 1
                    sess.login()
                    continue
                if code == 429:
                    with lock:
                        stats["429"] += 1
                    cooldown[sess.host] = time.time() + 60
                    sess.host = hosts[(hosts.index(sess.host) + 1) % len(hosts)]
                    sess.logged = False
                    sess.s = requests.Session()
                    sess.s.headers.update({"X-Requested-With": "XMLHttpRequest"})
                    time.sleep(0.5 + random.random())
                    continue
                got = (code, r)
                break
            if got is None:
                with lock:
                    stats["err"] += 1
                continue
            code, r = got
            rec = {"key": key, "ok": False, "code": code, "host": sess.host}
            if code == 200:
                try:
                    j = r.json()
                    d = j.get("data")
                    if isinstance(d, list):
                        items = d
                    elif isinstance(d, dict):
                        items = d.get("items") or d.get("list") or d.get("data") or []
                    else:
                        items = []
                    rec["ok"] = True
                    rec["items"] = items
                    with lock:
                        stats["ok"] += 1
                except Exception:
                    rec["raw"] = (r.text or "")[:400]
                    with lock:
                        stats["err"] += 1
            else:
                with lock:
                    stats["404" if code == 404 else "err"] += 1
                rec["body"] = (r.text or "")[:200]
            with lock:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()

    ths = [threading.Thread(target=worker, args=(i,)) for i in range(a.workers)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    fh.close()
    print("DONE", stats)


if __name__ == "__main__":
    main()
