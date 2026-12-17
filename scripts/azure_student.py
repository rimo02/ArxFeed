"""Bootstrap a dedicated, fresh Ubuntu 24.04 x86-64 student VM."""
import base64
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, check=True)


def initialize(host):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]+\.cloudapp\.azure\.com",host):
        raise SystemExit("Pass the public Azure DNS name only, without https:// or a path.")
    if Path(".env").exists():
        if "SITE_HOST="+host not in Path(".env").read_text().splitlines():
            raise SystemExit("Existing .env points elsewhere. Check it before continuing.")
        return
    values = dict(SITE_HOST=host, ORIGIN="https://"+host, DB_PASSWORD=secrets.token_hex(32),
                  PAPERFLOW_KEY=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
                  OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MALLOC_ARENA_MAX="2",
                  DAILY_AI_CALLS="0", GUEST_AI_DAILY="0", LIVE_FEED="1", EMBEDDINGS="0")
    with Path(".env").open("x") as f:
        for k,v in values.items():
            print(k+"="+v,file=f)


def main():
    if len(sys.argv)!=2 or os.geteuid()!=0:
        raise SystemExit("Run sudo python3 scripts/azure_student.py YOUR_AZURE_DNS_NAME")
    if platform.freedesktop_os_release().get("VERSION_ID")!="24.04" or platform.machine()!="x86_64":
        raise SystemExit("Use Ubuntu 24.04 LTS x86-64.")
    os.chdir(ROOT)
    os.umask(0o077)
    initialize(sys.argv[1])
    os.umask(0o022)
    swap="/paperflow.swap"
    if len(Path("/proc/swaps").read_text().splitlines())==1 and not Path(swap).exists():
        run("fallocate","-l","4G",swap)
        os.chmod(swap,0o600)
        run("mkswap",swap)
        run("swapon",swap)
        with Path("/etc/fstab").open("a") as f:
            print("\n"+swap+" none swap sw 0 0",file=f)
    if not Path("/usr/bin/docker").exists():
        run("apt-get","update")
        run("apt-get","install","-y","ca-certificates","curl")
        run("install","-m","0755","-d","/etc/apt/keyrings")
        run("curl","-fsSL","https://download.docker.com/linux/ubuntu/gpg","-o","/etc/apt/keyrings/docker.asc")
        os.chmod("/etc/apt/keyrings/docker.asc",0o644)
        Path("/etc/apt/sources.list.d/docker.sources").write_text(
            "Types: deb\nURIs: https://download.docker.com/linux/ubuntu\nSuites: noble\n"
            "Components: stable\nArchitectures: amd64\nSigned-By: /etc/apt/keyrings/docker.asc\n")
        run("apt-get","update")
        run("apt-get","install","-y","docker-ce","docker-ce-cli","containerd.io",
            "docker-buildx-plugin","docker-compose-plugin")
    run("systemctl","enable","--now","docker")
    compose=["docker","compose","-f","docker-compose.yml","-f","compose.production.yml","-f","compose.student.yml"]
    run(*compose,"config","--quiet")
    run(*compose,"build","api")
    run(*compose,"build","web")
    run(*compose,"up","-d","--no-build","--wait","--wait-timeout","420")
    run(*compose,"ps")
    run("curl","-fsS","http://127.0.0.1:8000/ready")


if __name__=="__main__":
    main()
