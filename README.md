# metro-flow-housing

공공데이터의 수도권 지하철역별 승하차 인원과 국토교통부 부동산 실거래가를 연동해, 역세권 유동인구 변화로 주택 가격을 예측하는 프로젝트입니다.

## 예측

```bash
make update     # 최근 자료 수집 → 예측·검증 → web/index.html
make all        # 수집 없이 예측 + HTML
make cron-install   # 매월 20일 07:30 make monthly (로그 logs/monthly.log). 해제: make cron-remove
make            # 전체 명령
```

웹: http://birkin.lge.com:8080/metro_flow/ (`../webserver` 가 `web/` 를 보여 준다)

| 페이지 | 내용 |
|---|---|
| `index.html` | 결론, 대표 수치, 상승·하락 상위 지역 |
| `forecast.html` | 시군구별 예측 순위와 표 |
| `region.html` | 지역별 가격지수·예측·승하차 흐름 |
| `backtest.html` | 모델별·연도별 과거 검증 |
| `method.html` | 자료·방법·한계 |

원본은 `metro/site/` 이고 `make web` 이 `data.js` 를 만들어 함께 `web/` 에 둔다.

| 파일 | 내용 | git |
|---|---|---|
| `data/predictions/<기준월>.csv` | 시군구·기간(3/6/12개월)·모델별 예측 변화율, 80% 범위, 예측 지수·단가. `chosen=1` 은 과거 검증에서 오차가 가장 작은 모델 | 관리 |
| `data/outcomes.csv` | 목표 월이 지난 예측과 실제의 비교 (예측할 때마다 갱신) | 관리 |
| `data/station_region.csv` | 역 → 시군구 (`make stations`) | 관리 |
| `data/summary.json`, `web/` | HTML 용 중간 결과와 페이지 | 제외 |

### 방법과 현재 결과 (기준월 2026-10)

- 대상: 수도권 시군구의 R-ONE 아파트 매매가격지수 변화율. 역은 좌표로 시군구에 배정한다 (역 반경이 아니라 시군구 전체).
- 비교 모델: 변화 없음 / 최근 3개월 추세 연장 / 가격·전세·거래량 릿지 회귀 / 거기에 지하철 승하차 증감률 추가.
- 검증: 2019-01 부터 매달 그 시점에 알던 자료만으로 다시 학습 (walk-forward).

| 기간 | 오차가 가장 작은 모델 (평균 절대오차) | 지하철 자료를 더한 효과 |
|---|---|---|
| 3개월 | 가격·전세·거래량 (1.62%p) | 뚜렷한 차이 없음 |
| 6개월 | 추세 연장 (3.93%p) | 뚜렷한 차이 없음 |
| 12개월 | 변화 없음 (7.67%p) | 뚜렷한 차이 없음 |

**현재 자료와 방법으로는 지하철 유동인구가 가격 예측을 개선한다는 증거가 없다.** 승하차 자료에 없는 노선(인천 1·2호선, 신분당선, GTX 등), 금리·대출 규제·공급은 반영하지 않았다.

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
