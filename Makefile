# metro-flow-housing — `make` 만 치면 도움말. 파이썬은 uv 로 실행한다.
.DEFAULT_GOAL := help

UV ?= uv
PY = $(UV) run --quiet python -B
FIRST ?= 201501
# 다시 받아 볼 개월 수: 최근 몇 달은 새로 공개되거나 고쳐진다
RECENT ?= 3
SINCE = $(shell date -d "$$(date +%Y-%m-01) -$(RECENT) month" +%Y%m)
NOW = $(shell date +%Y%m)

REPO := $(abspath .)
# R-ONE 은 전달 지수를 중순에, 지하철 월간 승하차는 월초에 공개한다
CRON_TAG := metro-flow-housing-monthly
CRON_LINE := 30 7 20 * * cd $(REPO) && mkdir -p logs && make monthly UV=$(shell command -v $(UV)) >> logs/monthly.log 2>&1  \# $(CRON_TAG)

.PHONY: help sync collect collect-all stations predict web all update monthly cron-install cron-remove test open clean

help: ## 이 도움말
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  make %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

sync: ## 가상환경(.venv) 설치
	$(UV) sync

collect: ## 최근 자료만 수집 (RECENT=3). 아직 공개되지 않은 달은 오류가 아니다
	@s=0; $(PY) collect.py subway-monthly $(SINCE) $(NOW) || s=1; $(PY) collect.py rone $(SINCE) $(NOW) || s=1; exit $$s

collect-all: ## 전체 기간 수집 (FIRST=201501). 받은 원본은 다시 받지 않는다
	@s=0; $(PY) collect.py subway-monthly $(FIRST) $(NOW) || s=1; $(PY) collect.py rone $(FIRST) $(NOW) || s=1; exit $$s

stations: ## 역 → 시군구 표(data/station_region.csv) 다시 만들기. 새 역이 생겼을 때
	$(PY) -m metro stations

predict: ## 예측과 과거 검증 (data/predictions/, data/summary.json)
	$(PY) -m metro predict

web: ## HTML 만들기 (web/index.html)
	$(PY) -m metro web

all: predict web ## 저장된 자료로 예측 + HTML

update: collect all ## 새 자료 수집 + 예측 + HTML

monthly: ## cron 이 부르는 월간 갱신: 수집이 실패해도 예측까지 하고, 시각과 결과를 남긴다
	@echo "=== $$(date '+%F %T') 월간 갱신 시작"
	@s=0; $(MAKE) --no-print-directory collect || s=1; $(MAKE) --no-print-directory all || s=1; \
	 if [ $$s = 0 ]; then echo "=== $$(date '+%F %T') 월간 갱신 완료"; else echo "=== $$(date '+%F %T') 월간 갱신 실패 (위의 error 확인. 수집만 실패하면 저장된 자료로 예측한다)"; fi; exit $$s

cron-install: ## 매월 20일 07:30 갱신 등록 (이미 있으면 바꿔 씀)
	mkdir -p logs
	(crontab -l 2>/dev/null | grep -v '$(CRON_TAG)'; \
	 echo '# [metro-flow-housing] 매월 20일 07:30 — 지하철·R-ONE 수집, 예측, web/ 갱신. 로그 $(REPO)/logs/monthly.log ($(CRON_TAG))'; \
	 echo '$(CRON_LINE)') | crontab -
	crontab -l | grep '$(CRON_TAG)'

cron-remove: ## 등록한 cron 지우기
	crontab -l | grep -v '$(CRON_TAG)' | crontab -

test: ## 테스트
	$(PY) -m unittest discover -s tests

open: ## 웹 주소 안내
	@echo "http://birkin.lge.com:8080/metro_flow/"

clean: ## .venv, web/, __pycache__ 삭제 (data/ 는 남긴다)
	rm -rf .venv web
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
