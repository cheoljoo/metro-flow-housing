"""'실행 환경' of the result mail: machine, role, addresses, folders, git, account, process (as stock_index writes it).

Nothing outside is asked; the address of the web page's host name comes from DNS. What cannot be found says so.
"""

import datetime
import grp
import os
import platform
import pwd
import socket
import subprocess
import sys
import urllib.parse
from pathlib import Path

from . import ROOT

UNKNOWN = "확인 못함"


def run(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=15)
        return done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def addresses():
    out = []
    for line in run("ip", "-o", "addr", "show").splitlines():
        parts = line.split()
        if len(parts) > 3 and parts[1] != "lo" and parts[2] in ("inet", "inet6"):
            out.append(f"{parts[1]} {parts[3]}")
    return out


def resolved(url):
    host = urllib.parse.urlsplit(url).hostname
    return f"{host} → {', '.join(sorted({a[4][0] for a in socket.getaddrinfo(host, None)}))}" if host else None


def git_info(folder):
    from market_data_hub.origin import without_credentials

    def git(*args):
        return run("git", "-C", str(folder), *args)

    if not git("rev-parse", "--git-dir"):
        return None
    changed = len(git("status", "--porcelain", "--untracked-files=no").splitlines())
    return [str(folder), f"브랜치 {git('rev-parse', '--abbrev-ref', 'HEAD')} · 커밋 {git('log', '-1', '--format=%h (%H)')}",
            git("log", "-1", "--format=%ad %an: %s", "--date=iso"),
            f"원격 {without_credentials(git('remote', 'get-url', 'origin')) or '없음'}", f"커밋하지 않은 수정 {changed}개"]


def account():
    user = pwd.getpwuid(os.getuid())
    groups = ", ".join(f"{g}({grp.getgrgid(g).gr_name})" for g in os.getgroups())
    return [f"{user.pw_name} · uid {os.getuid()} · gid {os.getgid()}({grp.getgrgid(os.getgid()).gr_name})", f"그룹 {groups}", f"홈 {user.pw_dir}"]


def collect(site_url):
    """[(item, [line, ...])]"""
    items = [
        ("시스템", lambda: [f"{socket.gethostname()} (FQDN {socket.getfqdn()})", platform.platform(), f"Python {platform.python_version()}"]),
        ("IP 주소", addresses),
        ("접속 주소의 IP", lambda: resolved(site_url)),
        ("작업 폴더(cwd)", lambda: [os.getcwd()] + ([] if os.getcwd() == str(ROOT) else [f"프로젝트 {ROOT}"])),
        ("git (소스)", lambda: git_info(ROOT)),
        ("git (DB·백업)", lambda: git_info(Path.home() / "market-data-hub")),
        ("실행 계정(id)", account),
        ("프로세스", lambda: [f"PID {os.getpid()} · 부모 {os.getppid()}", " ".join(sys.argv),
                            f"{datetime.datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z (UTC%z)}"]),
    ]
    out = []
    for name, make in items:
        try:
            value = make() or UNKNOWN
        except Exception:  # a missing item must not stop the mail
            value = UNKNOWN
        out.append((name, value if isinstance(value, list) else [value]))
    return out
