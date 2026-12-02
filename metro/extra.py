"""Further inputs of the second analysis: regional supply, regional loans and land prices, and housing rules."""

# name: (ECOS key, months until published, what it is); {area} is 서울, 인천 or 경기
AREAS = {"서울": ("A00", "P65B"), "인천": ("D00", "P65E"), "경기": ("L00", "P65J")}
ECOS = {}
for _area, (_loan, _land) in AREAS.items():
    ECOS[f"loans_{_area}"] = (f"151Y003/M/11110A0/{_loan}", 2, f"예금은행 주택관련대출 잔액({_area})")
    ECOS[f"land_{_area}"] = (f"901Y064/M/{_land}", 1, f"지가변동률({_area})")
