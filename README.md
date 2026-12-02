# metro-flow-housing

공공데이터의 수도권 지하철역별 승하차 인원과 국토교통부 부동산 실거래가를 연동해, 역세권 유동인구 변화로 주택 가격을 예측하는 프로젝트입니다.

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
