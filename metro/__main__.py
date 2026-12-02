"""python -m metro stations | predict | web"""

import sys


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command == "stations":
        from . import stations
        stations.build()
    elif command == "predict":
        from . import forecast
        forecast.run()
    elif command == "web":
        from . import web
        web.build()
    else:
        sys.exit(__doc__)


main()
