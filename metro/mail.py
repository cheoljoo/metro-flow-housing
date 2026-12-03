"""The result mail of the monthly run, in the manner of stock_index: what was done, what to check, code and machine.

Sent through Gmail (GMAIL_SENDER, GMAIL_APP_PASSWORD) to METRO_MAIL_TO, else to the sender. Values of secrets are
replaced by *** in the body and in the attached log.
"""

import csv
import datetime as dt
import html
import json
import os
import re
import smtplib
import socket
import subprocess
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from . import DATA, ROOT, sysinfo

SITE = "http://birkin.lge.com:8080/metro_flow/"
STATE = DATA / "last_report.json"
LOG = ROOT / "logs" / "last_run.log"
PREVIEW = ROOT / "logs" / "last_report.html"
SECRETS = ("SEOUL_OPEN_API_KEY", "RONE_API_KEY", "ECOS_API_KEY", "DATA_GO_KR_API_KEY", "GMAIL_APP_PASSWORD")
PROBLEM = re.compile(r"Traceback|Error\b|error:|ERROR|실패|WARNING|\(old copy")
IGNORE = re.compile(r"not published yet")
STYLE = """:root{color-scheme:light dark}body{margin:0;padding:16px;background:#f4f5f7;color:#1f2328;font-family:-apple-system,'Segoe UI','Noto Sans KR',sans-serif;font-size:14px}
.wrap{max-width:720px;margin:0 auto}.card{background:#fff;border:1px solid #d8dde3;border-radius:8px;padding:14px 16px;margin-bottom:12px}
h1{font-size:19px;margin:0 0 4px}h2{font-size:15px;margin:0 0 8px}h3{font-size:13px;margin:10px 0 4px}.muted{color:#656d76;font-size:12px}
table{border-collapse:collapse;width:100%}th,td{text-align:right;padding:4px 6px;border-bottom:1px solid #e6e9ed;font-size:13px}th:first-child,td:first-child{text-align:left}
.up{color:#c62828}.down{color:#1565c0}.ok{color:#1a7f37}.bad{color:#cf222e}.badge{background:#fff3c4;color:#6b4e00;border-radius:4px;padding:0 4px;font-size:11px}
.env td{text-align:left;vertical-align:top;word-break:break-all}.env td:first-child{white-space:nowrap;word-break:normal}
pre{white-space:pre-wrap;word-break:break-all;background:#f4f5f7;padding:8px;border-radius:6px;font-size:12px;margin:0}a{color:#0969da}
@media (prefers-color-scheme:dark){body{background:#0d1117!important;color:#e6edf3!important}.card{background:#161b22!important;border-color:#30363d!important}
.muted{color:#8b949e!important}th,td{border-bottom-color:#262c36!important}.up{color:#ff7b72!important}.down{color:#79c0ff!important}.ok{color:#56d364!important}
.bad{color:#ff7b72!important}.badge{background:#4d3800!important;color:#ffdf80!important}pre{background:#0d1117!important}a{color:#58a6ff!important}}"""
e = lambda value: html.escape(str(value))


def mask(text, values):
    for value in sorted({v for v in values if v and len(v) >= 6}, key=len, reverse=True):
        text = text.replace(value, "***")
    return text


def secret_values():
    from market_data_hub import secret

    found = [v for k, v in os.environ.items() if re.search(r"KEY|PASS|TOKEN|SECRET", k)]
    for name in SECRETS:
        value = secret(name)
        if value:
            found += [value, value.split()[0]]
    return found


def problems(log):
    return list(dict.fromkeys(line.strip() for line in log.splitlines() if PROBLEM.search(line) and not IGNORE.search(line)))[:30]


def table(header, rows):
    return ("<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in header) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows) + "</table>")


def signed(value):
    return f'<span class="{"up" if value > 0 else "down" if value < 0 else "muted"}">{value:+.2f}%</span>'


def study_card(title, study, previous):
    """One analysis: per horizon the most accurate model, its past error and what it says now."""
    lines, tops = [], []
    for h, test in study["tests"].items():
        scores = test["scores"]
        chosen = test["chosen"]
        shown = chosen if chosen != "flat" else min((m for m in scores if m != "flat"), key=lambda m: scores[m]["mae"])
        mine = sorted((r for r in study["predictions"] if str(r["horizon"]) == str(h) and r["model"] == shown), key=lambda r: r["change_pct"])
        mean = sum(r["change_pct"] for r in mine) / max(len(mine), 1)
        before = previous.get(str(h))
        change = f' <span class="muted">(지난 보고 {before:+.2f}%)</span>' if before is not None else ""
        direction = scores[shown]["direction"]
        lines.append([f"{e(h)}개월", e(study["models"][chosen]), f'{scores[chosen]["mae"]:.2f} / {scores["flat"]["mae"]:.2f}',
                      signed(mean) + change, f'{sum(r["change_pct"] > 0 for r in mine)} / {sum(r["change_pct"] < 0 for r in mine)}',
                      f'{direction:.0f}% / {test["always_up"]:.0f}%'])
        if str(h) == "3" and mine:
            name = lambda r: e(r["region"].replace("/", " "))
            tops.append(f'<h3>3개월 예측 상위·하위 ({e(study["models"][shown])})</h3>' + table(
                ["지역", "예측", "80% 범위"], [[name(r), signed(r["change_pct"]), f'{r["low_pct"]:+.1f} ~ {r["high_pct"]:+.1f}%'] for r in mine[::-1][:5] + mine[:5][::-1]]))
    note = ("★ 기간의 1등이 '변화 없음'이면 예측 열은 그 다음 모델의 값(참고용). 오차는 %p, 작을수록 좋음.")
    return (f'<div class="card"><h2>{e(title)}</h2>' + table(["기간", "★ 모델", "오차 / 변화없음", "평균 예측", "상승/하락", "방향적중 / 무조건상승"], lines)
            + f'<div class="muted">{note}</div>' + "".join(tops) + "</div>")


def means(study):
    out = {}
    for h, test in study["tests"].items():
        scores = test["scores"]
        shown = test["chosen"] if test["chosen"] != "flat" else min((m for m in scores if m != "flat"), key=lambda m: scores[m]["mae"])
        values = [r["change_pct"] for r in study["predictions"] if str(r["horizon"]) == str(h) and r["model"] == shown]
        out[str(h)] = round(sum(values) / max(len(values), 1), 3)
    return out


def settled():
    """Forecasts whose target month has arrived (data/outcomes.csv), summed per target month."""
    try:
        with open(DATA / "outcomes.csv", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    except OSError:
        return []
    found = {}
    for r in rows:
        found.setdefault((r["target"][:7], r["study"], r["horizon"], r["origin"][:7]), []).append(float(r["error_pp"]))
    return [(*key, len(v), sum(v) / len(v)) for key, v in sorted(found.items(), reverse=True)[:12]]


def newest(summary):
    found = {item["name"]: item["newest"][:7] for item in summary["economy"]}
    found["아파트 지수·지하철 승하차 (예측 기준월)"] = summary["origin"][:7]
    return found


def git(*args):
    return sysinfo.run("git", "-C", str(ROOT), *args)


def build(summary, log, ok, seconds, previous, environment):
    """(subject, html, state to remember)."""
    host, now = socket.gethostname(), dt.datetime.now().astimezone()
    found = problems(log)
    origin = summary["origin"][:7] if summary else "?"
    cards = [f'<div class="card"><h1>metro-flow-housing 월간 갱신 <span class="{"ok" if ok else "bad"}">{"성공" if ok else "실패"}</span></h1>'
             f'<div class="muted">{now:%Y-%m-%d %H:%M %Z} · {e(host)}' + (f" · {seconds}초 소요" if seconds is not None else "") + "</div>"
             f'<div><a href="{e(SITE)}">웹 페이지 열기</a></div></div>']
    if found:
        cards.append(f'<div class="card"><h2 class="bad">확인이 필요한 로그 {len(found)}줄</h2><pre>{e(chr(10).join(found))}</pre></div>')
    state = dict(previous)
    if summary:
        fresh = newest(summary)
        before = previous.get("newest", {})
        isnew = previous.get("origin") not in (None, summary["origin"])
        done = [f'기준월 <b>{e(origin)}</b>' + (f' <span class="badge">새 달 (지난 보고 {e(previous["origin"][:7])})</span>' if isnew else " (지난 보고와 같음)" if previous else ""),
                f'지역 {len({r["region"] for r in summary["studies"]["b"]["predictions"]})}곳의 3·6·12개월 예측과 2019년부터의 과거 검증을 다시 계산',
                f"결과가 나온 과거 예측 {summary['settled']}건"]
        cards.append('<div class="card"><h2>이번에 한 일</h2><ul>' + "".join(f"<li>{d}</li>" for d in done) + "</ul>"
                     + table(["자료", "DB의 최신 월"], [[e(k), e(v) + (' <span class="badge">새 데이터</span>' if before and before.get(k) != v else "")]
                                                   for k, v in sorted(fresh.items())]) + "</div>")
        for key, title in (("a", "① 지하철 ↔ 부동산"), ("b", "② 여러 요인 함께 (금리·대출·공급·규제)")):
            cards.append(study_card(title, summary["studies"][key], previous.get("means", {}).get(key, {})))
        effect = summary["studies"]["a"]["tests"]
        words = [f"{h}개월: " + ("도움" if t["effects"]["subway"]["low"] > 0 else "방해" if t["effects"]["subway"]["high"] < 0 else "뚜렷하지 않음")
                 for h, t in effect.items()]
        cards.append(f'<div class="card"><h2>지하철 자료가 오차를 줄였나</h2><div>{e(" · ".join(words))}</div></div>')
        hits = settled()
        cards.append('<div class="card"><h2>지난 예측의 실제 성적</h2>' + (table(["목표 월", "분석", "기간", "예측한 달", "지역 수", "평균 오차(%p)"],
                     [[e(t), "①" if s == "a" else "②", e(h) + "개월", e(o), n, f"{err:.2f}"] for t, s, h, o, n, err in hits])
                     if hits else '<div class="muted">아직 목표 월이 지난 예측이 없습니다.</div>') + "</div>")
        state = {"origin": summary["origin"], "newest": fresh, "means": {k: means(v) for k, v in summary["studies"].items()}}
    head, old = git("rev-parse", "--short", "HEAD"), previous.get("head")
    commits = git("log", "--oneline", f"{old}..HEAD") if old else git("log", "--oneline", "-3")
    dirty = git("status", "--porcelain")
    cards.append(f'<div class="card"><h2>코드 변경</h2><div class="muted">현재 {e(head)} · 지난 보고 이후 커밋{"" if commits else " 없음"}</div>'
                 + (f"<pre>{e(commits)}</pre>" if commits else "")
                 + (f'<div class="muted">커밋하지 않은 변경 (cron 은 작업 디렉터리를 그대로 실행)</div><pre>{e(dirty)}</pre>' if dirty else "") + "</div>")
    state["head"] = head
    cards.append('<div class="card"><h2>실행 환경</h2><table class="env">' + "".join(
        f"<tr><td>{e(name)}</td><td>{'<br>'.join(e(line) for line in lines)}</td></tr>" for name, lines in environment) + "</table></div>")
    cards.append('<div class="muted">전체 실행 로그는 첨부 파일을 보세요. 예측은 연구용 추정치이며 매매 판단의 근거가 아닙니다.</div>')
    body = (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="color-scheme" content="light dark"><style>{STYLE}</style></head>'
            f'<body><div class="wrap">{"".join(cards)}</div></body></html>')
    subject = f"[metro-flow-housing] {now:%Y-%m-%d} 월간 갱신 {'성공' if ok else '실패'} — 기준월 {origin}" + (f", 확인 필요 {len(found)}줄" if found else "")
    subject += f" ({host.split('.')[0]})"  # which machine sent it
    return subject, body, state


def send_message(subject, body, log):
    from market_data_hub import secret

    sender, password = secret("GMAIL_SENDER"), secret("GMAIL_APP_PASSWORD")
    if not sender or not password:
        raise SystemExit("GMAIL_SENDER / GMAIL_APP_PASSWORD are not set: no mail sent")
    to = [a.strip() for a in (secret("METRO_MAIL_TO") or sender).split(",") if a.strip()]
    message = MIMEMultipart("mixed")
    message["Subject"], message["From"], message["To"] = subject, sender, ", ".join(to)
    message.attach(MIMEText(body, "html", "utf-8"))
    attached = MIMEApplication(log.encode("utf-8"), _subtype="octet-stream")
    attached.add_header("Content-Disposition", "attachment", filename="metro-flow-housing-run.log")
    message.attach(attached)
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as server:
        server.starttls()
        server.login(sender, password)
        server.sendmail(sender, to, message.as_string())
    return len(to)


def report(ok=True, seconds=None, send=True):
    """Build the mail of the last run; send it, or only write logs/last_report.html."""
    def read(path, default):
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return default

    log = read(LOG, "(실행 로그가 없습니다)")
    try:  # a failed run may leave no summary, or the one of the run before
        summary = json.loads(read(DATA / "summary.json", ""))
    except ValueError:
        summary = None
    previous = json.loads(read(STATE, "{}"))
    subject, body, state = build(summary, log, ok, seconds, previous, sysinfo.collect(SITE))
    values = secret_values()
    subject, body, log = (mask(text, values) for text in (subject, body, log))
    PREVIEW.parent.mkdir(exist_ok=True)
    PREVIEW.write_text(body, encoding="utf-8")
    if not send:
        print(f"[mail] not sent, written to {PREVIEW}: {subject}")
        return
    count = send_message(subject, body, log)
    if ok:  # what the next mail compares with
        STATE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    print(f"[mail] sent to {count} address(es): {subject}")
