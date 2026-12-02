"""Where the code behind a page lives."""

import re
from pathlib import Path

from . import ROOT


def page_address(remote):
    """The web address of a git remote ('git@host:me/x.git' -> 'https://host/me/x'), without any credentials."""
    from market_data_hub.origin import without_credentials

    address = without_credentials(remote)
    address = re.sub(r"^[\w.-]+@([\w.-]+):", r"https://\1/", address)
    address = re.sub(r"^ssh://([^/:]+)(:\d+)?/", r"https://\1/", address)
    address = re.sub(r"\.git/?$", "", address)
    return address if address.startswith(("https://", "http://")) else ""


def read():
    from market_data_hub import core, origin

    out = []
    for role, name, script in (("예측·화면", "metro-flow-housing", ROOT / "collect.py"),
                               ("자료 수집·저장", "market-data-hub", Path(core.__file__))):
        found = origin.of_program(str(script))
        if found:
            remote, commit = found
            out.append({"role": role, "name": name, "url": page_address(remote), "commit": commit.removesuffix("+dirty"),
                        "dirty": commit.endswith("+dirty")})
    return out
