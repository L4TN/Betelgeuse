#!/usr/bin/env python3
"""Decode speed of DFlash2 with fixed draft lengths and with --spec-draft-auto-cost. Python 3 stdlib only.

Starts the server once per configuration and pass, sends the same prompts with the same seeds, and prints one table.
The second pass runs in reverse order, so that a slow drift of the clocks does not favor one configuration.
"""
import argparse, json, shlex, signal, statistics, subprocess, sys, time, urllib.request

CODE = '''def fetch(url, retries=3):
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                return r.read()
        except OSError as e:
            last = e
            time.sleep(2 ** attempt)
    raise last


def parse(line):
    key, _, value = line.partition("=")
    return key.strip(), value.strip()


def load(path):
    out = {}
    with open(path) as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                key, value = parse(line)
                out[key] = value
    return out


def main():
    settings = load("app.conf")
    for name in settings["pages"].split(","):
        data = fetch(settings["base"] + name)
        with open(name + ".html", "wb") as f:
            f.write(data)
        print(name, len(data))
'''

PROMPTS = {  # name: (reasoning effort, prompt)
    "code":      ("low",  "Write a Python module with a thread-safe LRU cache class (get, put, delete), type hints and docstrings, then a unittest class for it. Output only the code."),
    "reasoning": ("high", "A train leaves A at 08:10 at 72 km/h. Another leaves B, 340 km away, at 08:55 at 88 km/h towards A. When and where do they meet? Then give the general formula."),
    "prose":     ("low",  "Write a short story of about 400 words about a lighthouse keeper who finds a letter from the previous keeper."),
    "rewrite":   ("low",  "Rename the function `fetch` to `download` everywhere in this file. Change nothing else. Reply with the complete file in one code block.\n\n```python\n" + CODE + "```"),
}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--server", default="bel-server", help="command that starts the server, e.g. ./build/bin/bel-server")
p.add_argument("--args", default="", help="server arguments shared by all configurations")
p.add_argument("--cost", default="0.038", help="value for --spec-draft-auto-cost")
p.add_argument("--port", type=int, default=18099)
p.add_argument("--passes", type=int, default=2)
p.add_argument("--seeds", type=int, default=3)
p.add_argument("--tokens", type=int, default=512)
p.add_argument("--only", help="comma-separated configurations")
p.add_argument("--out", default="results.json")
p.add_argument("--report", metavar="FILE", help="only print the table of an earlier run")
a = p.parse_args()

CONFIGS = {
    "fixed 4":  "--spec-draft-n-max 4",
    "fixed 7":  "--spec-draft-n-max 7",
    "fixed 15": "--spec-draft-n-max 15",
    "15, p-min 0.3": "--spec-draft-n-max 15 --spec-draft-p-min 0.3",
    "auto":     "--spec-draft-n-max 15 --spec-draft-auto-cost " + a.cost,
}
if a.only:
    CONFIGS = {k: CONFIGS[k] for k in a.only.split(",")}
URL = "http://127.0.0.1:%d" % a.port


def ask(effort, prompt, seed, tokens):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": tokens, "seed": seed, "reasoning_effort": effort,
            "temperature": 1.0, "top_p": 0.95, "top_k": 64}
    r = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=600))["timings"]


def run(name):
    cmd = shlex.split(a.server) + shlex.split(a.args) + shlex.split(CONFIGS[name]) + ["--port", str(a.port), "--parallel", "1"]
    log = open("server.log", "wb")
    proc = subprocess.Popen(cmd, stdout=log, stderr=log)
    try:
        for _ in range(300):
            if proc.poll() is not None:
                sys.exit("the server did not start, see server.log")
            try:
                urllib.request.urlopen(URL + "/health", timeout=2)
                break
            except OSError:
                time.sleep(1)
        ask("low", "Write one paragraph about rain.", 0, 128)  # warm-up, not counted
        for text, (effort, prompt) in PROMPTS.items():
            for seed in range(1, a.seeds + 1):
                t = ask(effort, prompt, seed, a.tokens)
                yield {"config": name, "text": text, "seed": seed, "tokens": t["predicted_n"], "ms": round(t["predicted_ms"], 1),
                       "tps": round(t["predicted_per_second"], 1), "drafted": t.get("draft_n", 0), "accepted": t.get("draft_n_accepted", 0)}
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=90)


rows = json.load(open(a.report)) if a.report else []
for i in range(0 if a.report else a.passes):
    for name in list(CONFIGS)[:: -1 if i % 2 else 1]:
        for row in run(name):
            rows.append({"pass": i + 1, **row})
        print("pass %d, %s done" % (i + 1, name), file=sys.stderr, flush=True)
        json.dump(rows, open(a.out, "w"), indent=0)


def pick(config, text=None):
    return [r for r in rows if r["config"] == config and text in (None, r["text"])]


def round_ms(config):  # every round gives the accepted tokens plus one
    r = pick(config)
    return sum(x["ms"] for x in r) / sum(x["tokens"] - x["accepted"] for x in r)


CONFIGS = {k: v for k, v in CONFIGS.items() if pick(k)}
print("\nmedian tok/s (min-max), %d seeds x %d passes per cell\n" % (len({r["seed"] for r in rows}), len({r["pass"] for r in rows})))
print("| draft | " + " | ".join(PROMPTS) + " | geometric mean | accepted per round | ms per round |\n|---|" + "---|" * (len(PROMPTS) + 3))
for name in CONFIGS:
    med, cells = [], []
    for text in PROMPTS:
        v = [r["tps"] for r in pick(name, text)]
        med.append(statistics.median(v))
        cells.append("%.1f (%.0f-%.0f)" % (med[-1], min(v), max(v)))
    r = pick(name)
    per_round = sum(x["accepted"] for x in r) / sum(x["tokens"] - x["accepted"] for x in r)
    print("| %s | %s | %.1f | %.2f | %.1f |" % (name, " | ".join(cells), statistics.geometric_mean(med), per_round, round_ms(name)))
if "fixed 4" in CONFIGS and "fixed 15" in CONFIGS:
    t4, t15 = round_ms("fixed 4"), round_ms("fixed 15")
    print("\nmeasured cost for this machine: %.3f" % ((t15 - t4) / (15 * t4 - 4 * t15)))
