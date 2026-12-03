# metro-flow-housing — `make` 만 치면 도움말. 파이썬은 uv 로 실행한다.
.DEFAULT_GOAL := help

UV ?= uv
PY = $(UV) run --quiet python -B
FIRST ?= 201501
# 2~3년 전 착공을 보려면 공급 자료는 더 일찍부터 필요하다
SUPPLY_FIRST ?= 201101
MAIL ?= 1
# 예측 계산에 나눠 쓸 프로세스 수. 비우면 프로세서의 1/4(최대 32), 1 이면 병렬 없음
WORKERS ?=
# 다시 받아 볼 개월 수: 최근 몇 달은 새로 공개되거나 고쳐진다
RECENT ?= 3
SINCE = $(shell date -d "$$(date +%Y-%m-01) -$(RECENT) month" +%Y%m)
NOW = $(shell date +%Y%m)

REPO := $(abspath .)
# R-ONE 은 전달 지수를 중순에, 지하철 월간 승하차는 월초에 공개한다
# 20일이 본 갱신이고, 5일은 늦게 올라오거나 고쳐진 자료·실패한 실행에 대비한 한 번 더 (바뀐 것이 없을 수 있다)
CRON_TAG := metro-flow-housing-monthly
CRON_LINE := 30 7 5,20 * * cd $(REPO) && mkdir -p logs && make monthly UV=$(shell command -v $(UV)) >> logs/monthly.log 2>&1  \# $(CRON_TAG)

.PHONY: help sync collect collect-all stations policy predict web all update monthly mail mail-dry cron-install cron-remove test open clean

help: ## 이 도움말
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  make %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

sync: ## 가상환경(.venv) 설치
	$(UV) sync

collect: ## 최근 자료만 수집 (RECENT=3). 아직 공개되지 않은 달은 오류가 아니다
	@s=0; $(PY) collect.py subway-monthly $(SINCE) $(NOW) || s=1; $(PY) collect.py rone $(SINCE) $(NOW) || s=1; $(PY) collect.py supply $(SINCE) $(NOW) || s=1; $(PY) collect.py economy || s=1; exit $s

collect-all: ## 전체 기간 수집 (FIRST=201501). 받은 원본은 다시 받지 않는다
	@s=0; $(PY) collect.py subway-monthly $(FIRST) $(NOW) || s=1; $(PY) collect.py rone $(FIRST) $(NOW) || s=1; $(PY) collect.py supply $(SUPPLY_FIRST) $(NOW) || s=1; $(PY) collect.py economy || s=1; exit $s

stations: ## 역 → 시군구 표(data/station_region.csv) 다시 만들기. 새 역이 생겼을 때
	$(PY) -m metro stations

policy: ## 규제 자료(data/policy/*.csv)를 hub 에 반영
	$(PY) -m metro policy

predict: ## 예측·검증·상관 분석 (data/predictions*/, data/summary.json). 몇 분 걸린다
	OMP_NUM_THREADS=4 WORKERS=$(WORKERS) $(PY) -m metro predict

web: ## HTML 만들기 (web/index.html)
	$(PY) -m metro web

all: policy predict web ## 저장된 자료로 예측 + HTML

update: collect all ## 새 자료 수집 + 예측 + HTML

monthly: ## cron 이 부르는 월간 갱신: 수집이 실패해도 예측까지 하고, 결과를 메일로 보낸다 (MAIL=0: 보내지 않음)
	@mkdir -p logs; begin=$$(date +%s); s=0; \
	 { echo "=== $$(date '+%F %T') 월간 갱신 시작"; \
	   $(MAKE) --no-print-directory collect || s=1; $(MAKE) --no-print-directory all || s=1; \
	   if [ $$s = 0 ]; then echo "=== $$(date '+%F %T') 월간 갱신 완료"; else echo "=== $$(date '+%F %T') 월간 갱신 실패 (위의 error 확인. 수집만 실패하면 저장된 자료로 예측한다)"; fi; \
	 } > logs/last_run.log 2>&1; cat logs/last_run.log; \
	 how=mail; [ "$(MAIL)" = 0 ] && how=mail-dry; \
	 RUN_OK=$$((1 - s)) RUN_SECONDS=$$(($$(date +%s) - begin)) $(PY) -m metro $$how || { echo "=== 메일 실패"; s=1; }; \
	 exit $$s

mail: ## 마지막 월간 실행 결과를 메일로 다시 보내기
	$(PY) -m metro mail

mail-dry: ## 메일을 보내지 않고 logs/last_report.html 만 만들기
	$(PY) -m metro mail-dry

cron-install: ## 매월 5일·20일 07:30 갱신 등록 (이미 있으면 바꿔 씀)
	mkdir -p logs
	(crontab -l 2>/dev/null | grep -v '$(CRON_TAG)'; \
	 echo '# [metro-flow-housing] 매월 5일·20일 07:30 — 수집, 예측, web/ 갱신, 결과 메일. 로그 $(REPO)/logs/monthly.log ($(CRON_TAG))'; \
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
