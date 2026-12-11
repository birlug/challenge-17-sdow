#!/usr/bin/env python3
import argparse
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

UA = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
}
TIMEOUT = 20
MAX_MB = 10
CPUS = "1"
MEM = "512m"
TAG = "ch17-bench"
CONTAINER = "ch17-bench-run"
ASN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "AS14907.txt")
DST_IP_RE = re.compile(r">\s+([0-9a-fA-F:.]+)\.\d+:")


def norm(url: str) -> str:
    return urllib.parse.unquote(urllib.parse.urlparse(url.strip()).path)


def dir_size_bytes(path: str) -> int:
    return sum(
        os.lstat(os.path.join(root, f)).st_size
        for root, _, files in os.walk(path)
        for f in files
    )


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def valid_path(src: str, dst: str, path: list[str]) -> bool:
    if not (2 <= len(path) <= 7):
        return False
    if norm(path[0]) != norm(src) or norm(path[-1]) != norm(dst):
        return False
    return all(norm(v) in fetch_html(u) for u, v in zip(path, path[1:]))


def check_ips(tcpdump_out: str) -> list[str]:
    with open(ASN_FILE) as f:
        nets = [ipaddress.ip_network(line.strip()) for line in f if line.strip()]
    bad = set()
    for m in DST_IP_RE.findall(tcpdump_out):
        try:
            ip = ipaddress.ip_address(m)
        except ValueError:
            continue
        if ip.is_global and not any(ip in net for net in nets):
            bad.add(str(ip))
    return sorted(bad)


def run_program(repo_dir: str, src: str, dst: str) -> tuple[str, float, str]:
    subprocess.run(
        ["docker", "build", "-q", "-t", TAG, repo_dir],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    cap = subprocess.Popen(
        ["tcpdump", "-l", "--immediate-mode", "-nn", "-i", "docker0", "not port 53"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.2)
    if cap.poll() is not None:
        sys.exit(f"tcpdump failed: {cap.stderr.read().strip()}")
    start = time.monotonic()
    proc = subprocess.Popen(
        [
            "docker",
            "run",
            "--rm",
            "--name",
            CONTAINER,
            f"--cpus={CPUS}",
            f"--memory={MEM}",
            TAG,
            src,
            dst,
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        out, _ = proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "stop", "-t", "2", CONTAINER],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        out, _ = proc.communicate()
    elapsed = time.monotonic() - start
    cap.terminate()
    cap_out, _ = cap.communicate()
    return out, elapsed, cap_out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    args = ap.parse_args()

    size_mb = dir_size_bytes(args.dir) / 2**20
    if size_mb > MAX_MB:
        sys.exit(f"repo is {size_mb:.2f}MB, limit is {MAX_MB}MB")

    out, elapsed, cap_out = run_program(args.dir, args.src, args.dst)
    try:
        paths = json.loads(out)
    except json.JSONDecodeError:
        paths = []

    seen, valid = set(), []
    for path in paths:
        mid = frozenset(norm(x) for x in path[1:-1])
        if mid in seen or not valid_path(args.src, args.dst, path):
            continue
        seen.add(mid)
        valid.append(path)

    bad_ips = check_ips(cap_out)
    print(
        json.dumps(
            {
                "total_unique_paths": len(valid),
                "elapsed": round(elapsed, 3),
                "disallowed_ips": bad_ips,
            }
        )
    )


if __name__ == "__main__":
    main()
