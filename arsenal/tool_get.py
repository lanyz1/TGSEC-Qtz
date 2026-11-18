#!/usr/bin/env python3
"""On-demand tool provisioning for engagements.

Usage:
  tool_get --check              # show availability
  tool_get nuclei               # install/verify one tool
  tool_get --all                # fill the core missing set
  tool_get ffuf --force         # reinstall/upgrade
"""
import os, sys, json, shutil, subprocess, tempfile, zipfile, tarfile, urllib.request, re, time

LOG = "/root/.hermes/arsenal/tool_install.log"
CORE = ["nmap", "sqlmap", "ffuf", "whatweb", "wpscan", "nuclei"]
APT = {"nmap": "nmap", "sqlmap": "sqlmap", "ffuf": "ffuf", "whatweb": "whatweb",
       "masscan": "masscan", "gobuster": "gobuster", "nikto": "nikto"}
GEM = {"wpscan": "wpscan"}
GITHUB = {
    "nuclei": ("projectdiscovery/nuclei", r"linux_amd64\.zip$"),
    "subfinder": ("projectdiscovery/subfinder", r"linux_amd64\.zip$"),
    "naabu": ("projectdiscovery/naabu", r"linux_amd64\.zip$"),
    "katana": ("projectdiscovery/katana", r"linux_amd64\.zip$"),
    "dalfox": ("hahwul/dalfox", r"linux-x86_64\.tar\.gz$"),
    "gobuster": ("OJ/gobuster", r"Linux_x86_64\.tar\.gz$"),
}
VERSION_CMD = {"nuclei": ["nuclei", "-version"], "sqlmap": ["sqlmap", "--version"],
               "ffuf": ["ffuf", "-V"], "whatweb": ["whatweb", "--version"],
               "wpscan": ["wpscan", "--version"], "nmap": ["nmap", "--version"]}


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    print(msg)


def run(cmd, timeout=600):
    log("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.stdout.strip():
        print(p.stdout.strip()[-1500:])
    if p.returncode != 0 and p.stderr.strip():
        print(p.stderr.strip()[-1500:], file=sys.stderr)
    return p.returncode


def have(name):
    return shutil.which(name) is not None


def install_github(name):
    repo, pat = GITHUB[name]
    api = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(api, headers={"User-Agent": "tool-get"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    asset = next((a for a in data.get("assets", []) if re.search(pat, a["name"])), None)
    if not asset:
        raise RuntimeError(f"no asset for {name} ({pat})")
    url = asset["browser_download_url"]
    log(f"download {name} {data.get('tag_name')} -> {url}")
    fd, tmp = tempfile.mkstemp(prefix=f"{name}-", suffix=os.path.splitext(asset["name"])[1])
    os.close(fd)
    urllib.request.urlretrieve(url, tmp)
    outdir = tempfile.mkdtemp(prefix=f"{name}-x-")
    if tmp.endswith(".zip"):
        with zipfile.ZipFile(tmp) as z:
            z.extractall(outdir)
    else:
        with tarfile.open(tmp) as t:
            t.extractall(outdir)
    binary = None
    for root, _, files in os.walk(outdir):
        for f in files:
            p = os.path.join(root, f)
            if f == name:
                binary = p
                break
        if binary:
            break
    if not binary:
        raise RuntimeError(f"binary {name} not found in archive")
    dst = f"/usr/local/bin/{name}"
    shutil.copy2(binary, dst)
    os.chmod(dst, 0o755)
    log(f"installed {dst}")


def ensure(name, force=False):
    if have(name) and not force:
        log(f"[OK] {name}: {shutil.which(name)}")
        if name == "nuclei" and not os.path.isdir("/root/nuclei-templates"):
            log("templates missing; run: nuclei -update-templates")
        return True
    try:
        if name in APT:
            if run(["apt-get", "install", "-y", "-qq", APT[name]]) != 0:
                run(["apt-get", "update"])
                if run(["apt-get", "install", "-y", "-qq", APT[name]]) != 0:
                    return False
        elif name in GEM:
            if run(["gem", "install", GEM[name], "--no-document"]) != 0:
                return False
        elif name in GITHUB:
            install_github(name)
        else:
            log(f"[ERR] no installer for {name}")
            return False
        if not have(name):
            log(f"[ERR] {name} still not on PATH after install")
            return False
        log(f"[OK] {name}: {shutil.which(name)}")
        return True
    except Exception as e:
        log(f"[ERR] {name}: {e}")
        return False


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "--check":
        for n in CORE + sorted(set(list(APT) + list(GEM) + list(GITHUB)) - set(CORE)):
            print(f"{'OK ' if have(n) else 'MISS'} {n:12} {shutil.which(n) or ''}")
        return 0
    force = "--force" in args
    names = CORE if args[0] == "--all" else [a for a in args if not a.startswith("-")]
    bad = 0
    for n in names:
        if not ensure(n, force=force):
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
