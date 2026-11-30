# -*- coding: utf-8 -*-
r"""國安基金進場當策略：宣布護盤後買進，真的比較好嗎？

兩個檢驗（事件日期在 config.NSF_EVENTS）：
  ① 事件研究：宣布後第 1 個交易日收盤買進（T+1；另列 T+0 對照），持有 5/20/60/120/250 日的
     報酬、之後 60 日內最大再跌幅。對照組：
       • 所有交易日（無條件）
       • 「一樣慘」的日子：加權指數距 252 日高點跌幅 ≥ 歷次事件跌幅中位數
     → 若國安基金訊號只等於「已經跌很深」，兩者應該差不多。
  ② 可執行策略（同樣的錢）：每月第一個交易日投入 BASE。
       • 純定額：每月全額買。
       • 國安加碼：每月只買 (1-RESERVE)，其餘存成現金（0 利息）；國安宣布後 T+1 一次全部投入。
     比較期末市值、貨幣加權年化報酬（XIRR）、最大回撤。

資產：加權指數 ^TWII（1997 起，價格指數不含息）＋ 0050 還原價（含息；Yahoo 2014 前資料有斷點，自動截掉）。
⚠️ 只有 10 次事件、彼此相隔數年 → 統計意義很弱；不同年代市場結構不同。這是研究，不是投資建議。

用法：  py -X utf8 nsf_backtest.py
"""
from __future__ import annotations

import datetime as dt
import io
import statistics as S
import sys

try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
except Exception:
    pass

import config as cfg
import sources as src

HORIZONS = [5, 20, 60, 120, 250]
BASE = 10000.0
RESERVE = 0.20       # 國安加碼策略：每月保留多少比例當子彈
MAX_DAILY_MOVE = 0.11  # 超過就視為資料斷點（台股漲跌幅上限 10%，2015 前 7%）


def series(sym):
    h = src.yahoo_history(sym, rng="30y")          # "max" 會被 Yahoo 降成月線，30y 仍是日線
    if not h:
        raise SystemExit("抓不到 %s" % sym)
    px = h.get("adjclose") or h["close"]
    out = [(dt.date.fromtimestamp(t), float(p)) for t, p in zip(h["timestamps"], px)
           if p is not None and p == p]
    # Yahoo 還原價偶有斷點（例：0050 在 2014-01-02 單日 −75%、2009 年超過漲跌幅的跳動）。
    # 台股單日不可能動超過 ±11%，有就從最後一個斷點之後才開始用。
    cut = 0
    for i in range(1, len(out)):
        if abs(out[i][1] / out[i - 1][1] - 1) > MAX_DAILY_MOVE:
            cut = i
    if cut:
        print("（%s：%s 有資料斷點，改從該日起算）" % (sym, out[cut][0]))
        out = out[cut:]
    return [d for d, _ in out], [p for _, p in out]


def events():
    return [(dt.date.fromisoformat(d), note) for d, note in getattr(cfg, "NSF_EVENTS", [])]


def idx_on_or_after(dates, d):
    """d 早於資料起點時回傳 None（不把舊事件算到第一天）。"""
    if not dates or d < dates[0]:
        return None
    return next((i for i, x in enumerate(dates) if x >= d), None)


def dd_from_high(px, i, look=252):
    hi = max(px[max(0, i - look + 1):i + 1])
    return px[i] / hi - 1


def fwd(px, i, n):
    return px[i + n] / px[i] - 1 if i + n < len(px) else None


def max_drawdown_after(px, i, n=60):
    seg = px[i:i + n + 1]
    return min(seg) / px[i] - 1 if len(seg) > 1 else None


def pct(x, w=7):
    return ("%+*.1f%%" % (w - 1, x * 100)) if x is not None else " " * (w - 2) + "—"


# ---------------- ① 事件研究 ----------------
def event_study(name, dates, px, lag=1):
    print("\n== ① 事件研究：%s（T+%d 收盤進場）" % (name, lag))
    print("  %-10s %-14s %7s %s %8s" % ("宣布日", "事由", "事前跌幅",
                                         "".join("%7s" % ("%d日" % h) for h in HORIZONS), "60日再跌"))
    rows, dds = [], []
    for d, note in events():
        i0 = idx_on_or_after(dates, d)
        if i0 is None or i0 < 252:
            print("  %s %-14s 資料不足" % (d, note))
            continue
        i = i0 + lag
        if i >= len(px):
            print("  %s %-14s 尚未有進場後資料" % (d, note))
            continue
        dd = dd_from_high(px, i0)
        r = [fwd(px, i, h) for h in HORIZONS]
        md = max_drawdown_after(px, i)
        rows.append(r)
        dds.append(dd)
        print("  %s %-14s %s %s %s" % (d, note[:12], pct(dd, 8), "".join(pct(x) for x in r), pct(md, 9)))

    def col(k):
        return [r[k] for r in rows if r[k] is not None]

    print("  %-25s %8s %s" % ("平均", "", "".join(pct(S.mean(col(k))) if col(k) else "      —"
                                                  for k in range(len(HORIZONS)))))
    print("  %-25s %8s %s" % ("中位數", "", "".join(pct(S.median(col(k))) if col(k) else "      —"
                                                   for k in range(len(HORIZONS)))))
    print("  %-25s %8s %s" % ("上漲比率", "", "".join(
        ("%6.0f%%" % (100 * sum(x > 0 for x in col(k)) / len(col(k)))) if col(k) else "      —"
        for k in range(len(HORIZONS)))))

    # 對照組
    first = 252
    allr = [[fwd(px, i, h) for i in range(first, len(px))] for h in HORIZONS]
    thr = S.median(dds) if dds else -0.2
    stress = [i for i in range(first, len(px)) if dd_from_high(px, i) <= thr]
    stressr = [[fwd(px, i, h) for i in stress] for h in HORIZONS]

    def line(lab, cols):
        out = []
        for c in cols:
            c = [x for x in c if x is not None]
            out.append(pct(S.mean(c)) if c else "      —")
        print("  %-25s %8s %s" % (lab, "", "".join(out)))

    print("  " + "-" * 78)
    line("對照：所有交易日 平均", allr)
    line("對照：同等跌深日(≤%.0f%%) 平均" % (thr * 100), stressr)
    print("  （同等跌深日共 %d 天；事件 %d 次）" % (len(stress), len(rows)))
    return rows


# ---------------- ② 可執行策略 ----------------
def xirr(cfs):
    """cfs: [(date, amount)]，投入為負、期末市值為正。二分法。"""
    d0 = cfs[0][0]

    def npv(r):
        return sum(a / (1 + r) ** ((d - d0).days / 365.0) for d, a in cfs)
    lo, hi = -0.9, 1.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def dd_triggers(dates, px, arm=-0.20, rearm=-0.10):
    """跌深觸發：距 252 日高點跌破 arm 的第一天（T+1 投入）；回升到 rearm 以上才重新上膛。"""
    out, armed = {}, True
    for i in range(252, len(px)):
        dd = dd_from_high(px, i)
        if armed and dd <= arm and i + 1 < len(px):
            out[i + 1] = dates[i]
            armed = False
        elif not armed and dd > rearm:
            armed = True
    return out


def nsf_triggers(dates, px):
    ev = {}
    for d, _ in events():
        i0 = idx_on_or_after(dates, d)
        if i0 is not None and i0 + 1 < len(px):
            ev[i0 + 1] = d                       # T+1 收盤投入子彈
    return ev


def dca(dates, px, start, ev):
    """ev=None → 純定額；否則每月留 RESERVE，在 ev 的交易日一次投入。"""
    with_nsf = ev is not None
    units = cash = invested = 0.0
    cfs, vals = [], []
    last_month = None
    deployed = []
    for i in range(start, len(px)):
        d, p = dates[i], px[i]
        if (d.year, d.month) != last_month:      # 每月第一個交易日
            last_month = (d.year, d.month)
            invested += BASE
            cfs.append((d, -BASE))
            buy = BASE * ((1 - RESERVE) if with_nsf else 1.0)
            units += buy / p
            cash += BASE - buy
        if with_nsf and i in ev and cash > 0:
            deployed.append((ev[i], cash))
            units += cash / p
            cash = 0.0
        vals.append(units * p + cash)
    final = units * px[-1] + cash
    cfs.append((dates[-1], final))
    peak, mdd = 0.0, 0.0
    for v in vals:
        peak = max(peak, v)
        if peak:
            mdd = min(mdd, v / peak - 1)
    return {"invested": invested, "final": final, "cash": cash, "xirr": xirr(cfs),
            "mdd": mdd, "deployed": deployed}


def strategy(name, dates, px, start_date):
    start = idx_on_or_after(dates, start_date)
    print("\n== ② 可執行策略：%s，%s 起每月 %.0f（國安加碼＝每月留 %.0f%% 當子彈）"
          % (name, dates[start], BASE, RESERVE * 100))
    a = dca(dates, px, start, None)
    runs = [("國安加碼", dca(dates, px, start, nsf_triggers(dates, px))),
            ("跌深20%加碼", dca(dates, px, start, dd_triggers(dates, px)))]
    for lab, r in [("純定額", a)] + runs:
        print("  %-10s 投入 %10.0f  期末 %11.0f  XIRR %s  最大回撤 %s  未投入現金 %9.0f"
              % (lab, r["invested"], r["final"], pct(r["xirr"]), pct(r["mdd"]), r["cash"]))
    for lab, r in runs:
        print("  %s − 純定額：期末 %+.0f（%+.1f%%）；觸發 %d 次：%s"
              % (lab, r["final"] - a["final"], (r["final"] / a["final"] - 1) * 100, len(r["deployed"]),
                 "、".join(str(d) for d, _ in r["deployed"])))


def main():
    print("國安基金事件 %d 次（config.NSF_EVENTS）" % len(events()))
    tw_d, tw_p = series("^TWII")
    e_d, e_p = series("0050.TW")
    event_study("加權指數 ^TWII", tw_d, tw_p, lag=1)
    event_study("加權指數 ^TWII", tw_d, tw_p, lag=0)
    event_study("0050 還原價", e_d, e_p, lag=1)
    strategy("加權指數 ^TWII（不含息）", tw_d, tw_p, dt.date(1999, 1, 1))
    strategy("0050 還原價", e_d, e_p, e_d[0])


if __name__ == "__main__":
    main()
