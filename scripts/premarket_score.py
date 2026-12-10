#!/usr/bin/env python3
"""盤前預估分數：用美股隔夜（台積電 ADR / 費半 / 標普）估算今天大盤偏多偏空。

不碰外部評分引擎——讀 index.html 裡引擎已算好的「昨收 composite」，自己抓
隔夜行情、算出盤前預估分數，再把一個「盤前預估・非正式」的徽章注入 index.html。
收盤後引擎重生頁面會蓋掉它，隔天早上的排程再算一次（見 PREMARKET_SCORE.md）。

用法:
    python scripts/premarket_score.py            # 抓行情、算分、寫回 index.html
    python scripts/premarket_score.py --dry-run  # 只印出，不改檔
    python scripts/premarket_score.py --self-test # 不連網，用假資料測算法/注入
    python scripts/premarket_score.py --window   # 只在台北週一至週五開盤前才算（排程用）

行情來源：先試 Yahoo，失敗改用 Stooq（資料中心 IP 較不會被擋）。
全部抓不到時：不動 index.html（寧可不顯示，也不顯示壞掉的數字）。
"""
import csv
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import bands

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")

# 領先指標（台指夜盤 Yahoo/Stooq 抓不到，採 PREMARKET_SCORE.md 的 fallback 配置）
# 每個指標給 Yahoo 與 Stooq 兩種代號；SEMI 用 SOXX ETF 當費半的可靠代理。
INSTRUMENTS = {
    "ADR":  {"weight": 0.60, "name": "ADR",  "yahoo": "TSM",   "stooq": "tsm.us"},
    "SEMI": {"weight": 0.25, "name": "費半", "yahoo": "^SOX",  "stooq": "soxx.us"},
    "SPX":  {"weight": 0.15, "name": "標普", "yahoo": "^GSPC", "stooq": "^spx"},
}
K = 3.0          # 敏感度：隔夜每 +1% ≈ +3 分
DELTA_CAP = 12   # 偏移上下限，避免暴衝

PREMARKET_RE = re.compile(r'<div id="premarket".*?</div>', re.S)
# 主分數區塊：<h2>進場分數 NN</h2><p>……</p>
VERDICT_RE = re.compile(r'(<h2>進場分數\s*\d+</h2><p>.*?</p>)', re.S)


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode()


def _pct(prev, last):
    if prev in (None, 0) or last is None:
        raise ValueError("收盤資料不足")
    return (last - prev) / prev * 100.0


def fetch_yahoo(sym):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(sym) + "?range=5d&interval=1d")
    closes = json.loads(_get(url))["chart"]["result"][0]["indicators"]["quote"][0]["close"]
    closes = [c for c in closes if c is not None]
    return _pct(closes[-2], closes[-1])


def fetch_stooq(sym):
    url = "https://stooq.com/q/d/l/?s=" + urllib.parse.quote(sym) + "&i=d"
    rows = list(csv.DictReader(io.StringIO(_get(url))))
    closes = [float(r["Close"]) for r in rows if r.get("Close") not in (None, "", "N/D")]
    return _pct(closes[-2], closes[-1])


def fetch_change_pct(inst):
    """先 Yahoo 後 Stooq，回傳最近一個交易日收盤漲跌 %。"""
    errs = []
    for src, sym in (("yahoo", inst["yahoo"]), ("stooq", inst["stooq"])):
        try:
            return (fetch_yahoo if src == "yahoo" else fetch_stooq)(sym)
        except Exception as e:
            errs.append(f"{src}:{e}")
    raise RuntimeError("；".join(errs))


def read_composite(html):
    """從 index.html 取引擎算好的昨收 composite。"""
    m = re.search(r'"composite":\s*([0-9.]+)', html)
    if not m:
        raise SystemExit("index.html 找不到 composite")
    return float(m.group(1))


# 每一區的盤前短句；區名與門檻讀 bands.json，跟首頁、個股頁同一套
PHRASES = {
    "遍地黃金區": "恐慌給的折扣不常有",
    "機會偏多區": "數據站在買方這邊",
    "中性區": "沒戲，把手機關掉",
    "偏熱謹慎區": "想追的先想想上次的下場",
    "過熱危險區": "逞英雄沒獎品",
}


# 低分區依引擎判斷的原因換說法（引擎 config.LOW_BAND_VARIANTS；名稱由 tests/test_bands.py 比對）
# key＝(基本區名, 原因)；原因由 index.html 內嵌的 "band_reason" 提供（panic/hot/weak）。
VARIANTS = {
    ("偏熱謹慎區", "panic"): ("恐慌觀望區", "接刀不急在今天"),
    ("過熱危險區", "panic"): ("恐慌亂流區", "先站開、別加碼"),
    ("偏熱謹慎區", "weak"): ("偏弱謹慎區", "照原本節奏就好"),
    ("過熱危險區", "weak"): ("轉弱警戒區", "沒人想買時不用搶第一"),
}


def read_band_reason(html):
    """從 index.html 取引擎判斷的低分原因（panic/hot/weak）；舊頁沒有就回 None。"""
    m = re.search(r'"band_reason":\s*"(\w+)"', html)
    return m.group(1) if m else None


def band_phrase(score, reason=None):
    name = bands.band(score)["name"]
    if (name, reason) in VARIANTS:
        return "%s，%s" % VARIANTS[(name, reason)]
    return f"{name}，{PHRASES[name]}" if name in PHRASES else name


# 台指期籌碼面（外資淨未平倉）對盤前的最大影響與「滿格」口數。
TAIFEX_CAP = 3.0
TAIFEX_FULL = 30000   # 外資台指期淨未平倉達 ±3 萬口 ≈ 滿格 ±TAIFEX_CAP 分


def taifex_adjust():
    """讀 taifex.json 外資台指期淨未平倉 → 盤前籌碼修正分（偏多為正）+ 說明。
    抓不到或資料缺就回 (0, '')。"""
    try:
        d = json.load(open(os.path.join(ROOT, "taifex.json"), encoding="utf-8"))
        oi = (d.get("inst") or {}).get("foreign_net_oi")
        if oi is None:
            return 0.0, ""
        adj = max(-TAIFEX_CAP, min(TAIFEX_CAP, oi / TAIFEX_FULL * TAIFEX_CAP))
        if abs(adj) < 0.5:                       # 部位不大就不標註、不影響
            return 0.0, ""
        side = "偏多" if oi > 0 else "偏空"
        return round(adj, 1), f"外資台指 {oi:+,} 口→籌碼{side} {adj:+.0f}"
    except Exception:                            # noqa: BLE001 — 缺檔/壞檔都跳過
        return 0.0, ""


def compute(composite, changes, taifex_adj=0.0):
    """changes: {canon_key: pct}。回傳 (premarket_score, delta, basis_str)。
    score = 昨收 composite + 隔夜美股 delta + 台指籌碼修正(taifex_adj)。"""
    have = [k for k in INSTRUMENTS if k in changes]
    wsum = sum(INSTRUMENTS[k]["weight"] for k in have)
    ovn = sum(INSTRUMENTS[k]["weight"] * changes[k] for k in have)
    if wsum > 0:  # 缺指標時把權重正規化回總和，避免低估
        ovn = ovn / wsum * sum(i["weight"] for i in INSTRUMENTS.values())
    delta = max(-DELTA_CAP, min(DELTA_CAP, ovn * K))
    score = int(round(max(0, min(100, composite + delta + taifex_adj))))
    basis = " / ".join(f"{INSTRUMENTS[k]['name']} {changes[k]:+.1f}%" for k in have)
    return score, round(delta, 1), basis


def badge_html(score, basis, reason=None):
    phrase = band_phrase(score, reason)
    return (
        '<div id="premarket" style="margin:8px 0 2px;padding:7px 11px;'
        'border-radius:10px;background:rgba(47,124,196,.08);'
        'border:1px solid #d8e2ec;font-size:12.5px;'
        'line-height:1.5;color:#3f5468">'
        f'📡 盤前預估 <b>{score}</b>・非正式 — {phrase}。<br>'
        f'<span style="color:#5f7183">依隔夜行情估算（{basis}），'
        '收盤後更新正式分數。</span></div>'
    )


def inject(html, badge):
    """移除舊的盤前徽章（冪等），把新的接在主分數段落後。"""
    html = PREMARKET_RE.sub('', html)
    if not VERDICT_RE.search(html):
        raise SystemExit("index.html 找不到主分數區塊，無法注入盤前徽章")
    return VERDICT_RE.sub(lambda m: m.group(1) + badge, html, count=1)


# 「盤前」只在開盤前有意義。GitHub 排程常延遲好幾小時（實測 08:30 的排程拖到
# 12:52～15:01 才跑），沒有這道門，盤中甚至收盤後還會冒出一個「盤前預估」。
OPEN_HHMM = 900                   # 台股 09:00 開盤
TPE = timezone(timedelta(hours=8))


def in_premarket_window(now=None):
    now = now or datetime.now(TPE)
    return now.weekday() < 5 and now.hour * 100 + now.minute < OPEN_HHMM


def main():
    dry = "--dry-run" in sys.argv
    if "--window" in sys.argv and not in_premarket_window():
        print(f"現在台北 {datetime.now(TPE):%a %H:%M}，不在開盤前，不算盤前分數。")
        return
    if "--self-test" in sys.argv:
        html = open(INDEX, encoding="utf-8").read()
        comp = read_composite(html)
        changes = {"ADR": -2.24, "SEMI": -2.0, "SPX": -0.6}  # 假資料：昨晚美股收黑
        tx_adj, tx_note = taifex_adjust()
        score, delta, basis = compute(comp, changes, tx_adj)
        if tx_note:
            basis += "・" + tx_note
        reason = read_band_reason(html)
        out = inject(html, badge_html(score, basis, reason))
        assert out.count('id="premarket"') == 1, "注入應只有一個徽章"
        out2 = inject(out, badge_html(score, basis, reason))   # 冪等
        assert out2.count('id="premarket"') == 1, "重跑不應重複注入"
        print(f"[self-test] composite={comp} → 盤前 {score}（delta {delta}）｜{basis}")
        print("[self-test] 注入冪等 OK")
        return

    html = open(INDEX, encoding="utf-8").read()
    composite = read_composite(html)
    changes = {}
    for key, inst in INSTRUMENTS.items():
        try:
            changes[key] = fetch_change_pct(inst)
        except Exception as e:
            print(f"⚠️ 抓 {inst['name']} 失敗：{e}", file=sys.stderr)
    if not changes:
        print("⚠️ 沒抓到任何隔夜行情，保持原樣不動 index.html。", file=sys.stderr)
        return
    tx_adj, tx_note = taifex_adjust()
    score, delta, basis = compute(composite, changes, tx_adj)
    if tx_note:
        basis += "・" + tx_note
    print(f"昨收 composite={composite} → 盤前預估 {score}"
          f"（美股 delta {delta:+}, 台指籌碼 {tx_adj:+}）｜{basis}")
    reason = read_band_reason(html)
    if dry:
        print(badge_html(score, basis, reason))
        print("\n[dry-run] 沒有改檔。")
        return
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(inject(html, badge_html(score, basis, reason)))
    print("已寫入 index.html ✓")


if __name__ == "__main__":
    main()
