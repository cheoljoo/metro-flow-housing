"""python -m metro stations | policy | predict | web | mail | mail-dry"""

import os
import sys


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command == "stations":
        from . import stations
        stations.build()
    elif command == "policy":
        from . import policy
        policy.store()
    elif command == "predict":
        from . import forecast
        forecast.run()
    elif command in ("mail", "mail-dry"):
        from . import mail
        seconds = os.environ.get("RUN_SECONDS")
        mail.report(ok=os.environ.get("RUN_OK", "1") == "1", seconds=int(seconds) if seconds else None, send=command == "mail")
    elif command == "web":
        from . import web
        web.build()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":  # the worker processes of parallel.py import this module again
    main()
