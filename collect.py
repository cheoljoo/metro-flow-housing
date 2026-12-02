#!/usr/bin/env python3
"""Collect subway ridership and apartment figures through ~/market-data-hub.

  python3 collect.py subway-monthly 201501 202610   서울 열린데이터광장, 월간 합계
  python3 collect.py subway 202603 202611           서울 열린데이터광장, 일별 (최근 몇 달만 제공)
  python3 collect.py rone 202601 202610       한국부동산원 R-ONE (전 지역)
  python3 collect.py supply 201101 202610     R-ONE 수도권 준공·착공·인허가·미분양·분양
  python3 collect.py economy                  한국은행 ECOS 금리·대출·공급·지가
  python3 collect.py apt 202601 202610 [시군구코드 ...]    국토부 실거래가 (기본: 서울 25개 구)
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / "market-data-hub"))
from market_data_hub import Hub, HubError, public_data  # noqa: E402
from metro import extra, macro  # noqa: E402

SEOUL = ("11110 11140 11170 11200 11215 11230 11260 11290 11305 11320 11350 11380 11410 "
         "11440 11470 11500 11530 11545 11560 11590 11620 11650 11680 11710 11740").split()


def months(first, last):
    year, month = int(first[:4]), int(first[4:])
    while f"{year}{month:02d}" <= last:
        yield f"{year}{month:02d}"
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def economy(hub):
    """The Bank of Korea series the forecasts read; the hub downloads one only when its copy is older than 12 hours."""
    for key, _, label in [*macro.SERIES.values(), *extra.ECOS.values()]:
        result = hub.series("ecos", key)
        print(key, label, result.rows[-1]["date"][:7], "(old copy: the refresh failed)" if result.stale else "", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["subway", "subway-monthly", "rone", "supply", "economy", "apt"])
    parser.add_argument("first", nargs="?", help="YYYYMM")
    parser.add_argument("last", nargs="?", help="YYYYMM")
    parser.add_argument("districts", nargs="*", default=SEOUL)
    args = parser.parse_args()
    if args.what != "economy" and not (args.first and args.last):
        parser.error("first and last month are needed")
    hub = Hub("metro-flow-housing")
    try:
        if args.what == "economy":
            economy(hub)
            return
        with hub.bulk():  # one change_log row for the whole run
            for month in months(args.first, args.last):
                if args.what == "subway":
                    print(month, "subway", len(public_data.subway_month(hub, month)), "rows", flush=True)
                elif args.what == "subway-monthly":
                    print(month, "subway-monthly", len(public_data.subway_history(hub, month)), "stations", flush=True)
                elif args.what == "supply":
                    print(month, "supply", len(public_data.rone_supply(hub, month)), "regions", flush=True)
                elif args.what == "rone":
                    print(month, "rone", len(public_data.rone_month(hub, month)), "regions", flush=True)
                else:
                    for district in args.districts:
                        print(month, district, len(public_data.apt_trades(hub, district, month)), "trades")
    except HubError as error:
        if "no data" in str(error) or "INFO-200" in str(error):  # the months run forward: the rest is not there either
            print(f"not published yet: {error}")
        else:
            sys.exit(f"error: {error}")
    finally:
        hub.close()


if __name__ == "__main__":
    main()
