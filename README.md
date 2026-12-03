# metro-flow-housing

공공데이터의 수도권 지하철역별 승하차 인원과 국토교통부 부동산 실거래가를 연동해, 역세권 유동인구 변화로 주택 가격을 예측하는 프로젝트입니다.

## 예측

```bash
make update     # 최근 자료 수집 → 규제 반영 → 예측·검증·상관 분석 → web/
make all        # 수집 없이 규제 반영 + 예측 + HTML
make cron-install   # 매월 5일·20일 07:30 make monthly (로그 logs/monthly.log). 해제: make cron-remove
make            # 전체 명령
make mail-dry       # 결과 메일 미리 보기 (logs/last_report.html). make mail: 마지막 실행 결과 보내기
make predict WORKERS=8   # 병렬 프로세스 수 (비우면 프로세서의 1/4, 최대 32. 1 이면 병렬 없음)
```

웹: http://birkin.lge.com:8080/metro_flow/ (`../webserver` 가 `web/` 를 보여 준다)

| 묶음 | 페이지 |
|---|---|
| 요약 | `index.html`: 두 분석의 결론 |
| ① 지하철 ↔ 부동산 (처음 질문) | `forecast.html?g=a`, `region.html?g=a`, `backtest.html?g=a` |
| ② 여러 요인 함께 | `forecast.html?g=b`, `region.html?g=b`, `backtest.html?g=b`, `factors.html`(요인 상관 분석) |
| 공통 | `method.html`, `guide.html` |
| 각 묶음 | `models.html`: 모델 설명. `region.html` 그래프에는 과거 그 시점의 예측선(`history.js`)도 그린다 |

화면 원본은 `metro/site/`, 아이콘은 `metro/site/icon.svg`.

| 파일 | 내용 | git |
|---|---|---|
| `data/predictions/<기준월>.csv` | ① 의 시군구·기간·모델별 예측. `chosen=1` 은 과거 검증에서 오차가 가장 작은 모델 | 관리 |
| `data/predictions_factors/<기준월>.csv` | ② 의 예측 | 관리 |
| `data/outcomes.csv` | 목표 월이 지난 예측과 실제의 비교 | 관리 |
| `data/policy/` | 규제지역·LTV·DSR·세금 자료와 근거 주소 ([설명](data/policy/README.md)) | 관리 |
| `data/station_region.csv` | 역 → 시군구 (`make stations`) | 관리 |
| `data/summary.json`, `web/` | HTML 용 중간 결과와 페이지 | 제외 |

### 방법

- 대상: 수도권 시군구의 R-ONE 아파트 매매가격지수 변화율. 역은 좌표로 시군구에 배정한다 (역 반경이 아니라 시군구 전체).
- 검증: 2019-01 부터 매달 그 시점에 알던 자료만으로 다시 학습 (walk-forward). 월별 자동 선택도 그때까지의 성적으로만 고른다 (모든 지역 공통. 지역별로 따로 고른 결과는 과거 검증 페이지의 비교용).
- ②의 입력: 금리·대출·인허가(전국), 시도 준공·착공·인허가·대출·지가, 시군구 미분양, 규제지역·LTV·DSR·주담대 한도·세금·대책.

### 현재 결과 (기준월 2026-10, 평균 절대오차 %p, 작을수록 좋음)

| 기간 | 변화 없음 | 추세 연장 | 가격·전세·거래량 | ① +지하철 | ② 전부(선형) | ② 부스팅 | ② 월별 자동 선택 |
|---|---|---|---|---|---|---|---|
| 3개월 | 2.07 / 2.14 | 1.67 / 1.73 | 1.62 / 1.68 | 1.66 | 2.34 | **1.64** | 1.74 |
| 6개월 | 4.01 / 4.15 | **3.93** / 4.09 | 4.19 / 4.39 | 4.38 | 5.52 | 4.00 | 4.36 |
| 12개월 | **7.67** / 7.86 | 9.08 / 9.38 | 11.65 / 11.92 | 9.44 | 10.41 | 7.81 | 11.02 |

빗금 앞은 ①, 뒤는 ②의 값이다(②는 모든 입력이 있는 사례만 써서 조금 다르다). ① 의 지하철 열은 ① 기준이다.

- ①: 지하철 승하차는 변화율의 크기를 뚜렷하게 더 잘 맞히지 못했다. 방향 적중률은 가장 높았다(3·6·12개월 80·74·79%, "무조건 상승" 63·66·69%).
- ②: 부스팅이 6·12개월에 가장 작았지만 "변화 없음"·추세보다 뚜렷하게 낫지는 않다.
- 지하철·금리의 강한 음의 상관은 2020~2023년을 빼면 크게 약해진다. 상관은 원인의 증명이 아니다.

## 결과 메일

`make monthly`(cron)는 끝나면(실패해도) HTML 요약 메일을 보내고 이번 실행 로그를 첨부한다. 구성은 stock_index 의 일일 결과 메일을 따랐다: 성공/실패, 확인이 필요한 로그, 한 일과 자료의 최신 월, 두 분석의 기간별 예측과 과거 성적, 지난 예측의 실제 성적, 코드 변경, 실행 환경.

- 제목 끝에는 보낸 컴퓨터 이름이 붙는다. 예: `… 기준월 2026-10 (birkin)`
- 보내는 계정: `GMAIL_SENDER`, `GMAIL_APP_PASSWORD`. 받는 주소: `METRO_MAIL_TO`(쉼표로 여러 곳), 없으면 보내는 계정.
- 키·비밀번호 값은 본문과 첨부에서 `***` 로 가린다.
- 보내지 않으려면 `make monthly MAIL=0`.

## 데이터 수집

수집과 저장은 `~/market-data-hub` 가 한다 (`market_data_hub/public_data.py`). DB 는 `~/market-data-hub/data/hub.db`.

`.env`(또는 market-data-hub 가 읽는 env 파일)에 키가 필요하다. 부동산은 R-ONE 을 기본으로 쓰고, 국토부 실거래가(`apt`)는 개별 거래가 필요할 때만 쓴다.

| 변수 | 발급 |
|---|---|
| `SEOUL_OPEN_API_KEY` | [서울 열린데이터광장](https://data.seoul.go.kr) 인증키 |
| `RONE_API_KEY` | [부동산통계정보 R-ONE](https://www.reb.or.kr/r-one) 인증키 |
| `DATA_GO_KR_API_KEY` | [공공데이터포털](https://www.data.go.kr) "국토교통부_아파트 매매 실거래가 자료" 활용신청 |

```bash
python3 collect.py subway-monthly 201501 202610   # 역별 월간 합계 (장기 분석용)
python3 collect.py subway 202603 202611           # 일별. API 가 최근 몇 달만 준다 (2026-12-02 기준 2026-03-01 부터)
python3 collect.py rone 202601 202610
python3 collect.py apt 202601 202610            # 서울 25개 구, 뒤에 시군구코드를 적으면 그 지역만
```

## License

[Apache License 2.0](LICENSE)
