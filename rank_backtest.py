# -*- coding: utf-8 -*-
r"""推薦排序回測：stock.recommend() 的排序規則，放回過去會不會贏 0050？

做法：股票池＝今天會通過題材篩選的 4 碼上市櫃股（stock._tags）。每 STEP 個交易日換一次，
用「進場前一日收盤為止」的資料挑 TOPN 檔，當日收盤進場、持有 HOLD 日，與 0050 同期比。
「現行」方案直接呼叫 stock._rank_feats / _rank_ok / RANK_FACTORS，測的就是線上那套程式碼。

⚠️ 誠實的限制（請連同結果一起看）：
  • 只用價格/量。法人買超、融資、風口熱度沒有歷史 → 不在回測內（線上照舊當硬篩選）。
  • 股票池用「今天還在的股票」→ 有倖存者偏差；未計交易成本（台股來回約 0.6%）。
  • 期間約 2 年、單一市場環境；持有期重疊，t 值只用不重疊樣本算。|t|<2 都當雜訊看。
  • 這是邏輯驗證，不是投資建議。

用法：
  py -X utf8 rank_backtest.py            # 現行 vs 舊版 vs 池等權，加因子 IC
  py -X utf8 rank_backtest.py --sens     # 加跑濾網參數敏感度
  py -X utf8 rank_backtest.py --refresh  # 重抓 Yahoo 歷史（預設快取 1 天）
  py -X utf8 rank_backtest.py --hold 250 # 改持有天數（長線看 120/250）
快取：data/cache_rank_universe.json（約 20MB，首次抓約 5 分鐘）。
"""
from __future__ import annotations

import datetime as dt
import io
import json
import math
import os
import statistics as S
import sys
import time

try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
except Exception:
    pass

import config as cfg
import sources as src
import stock

TOPN = getattr(cfg, "STOCK_TOP_N", 8)
HOLD = 20            # 持有交易日
STEP = 5             # 每幾個交易日換一次
MIN_PRICE = getattr(cfg, "STOCK_TOP_MIN_PRICE", 15)
MIN_ADVOL = 1_000_000  # 20 日均量 ≥ 1000 張（代替線上的融資餘額門檻）
WARMUP = 262         # 6-1 動能需要約 125 根，波動/均線另需緩衝
CACHE = os.path.join(cfg.DATA_DIR, "cache_rank_universe.json")
CACHE_MAX_AGE_H = 24


def log(m):
    print("[%s] %s" % (dt.datetime.now().strftime("%H:%M:%S"), m), flush=True)


# ---------------- 資料 ----------------
def _pool_codes():
    tse = src._cache_load("stockdayall") or {}
    otc = src._cache_load("tpexdayall") or {}
    if not tse and not otc:
        raise SystemExit("找不到 data/cache_stockdayall.json / cache_tpexdayall.json，先跑一次 main.py")
    industry = src.twse_industry() or {}
    out = []
    for codes, suf in ((tse, "TW"), (otc, "TWO")):
        for c in codes:
            if not (c.isdigit() and len(c) == 4) or c.startswith("00"):
                continue
            if stock._tags(c, industry.get(c, ""))[2]:
                out.append((c, suf))
    return out


def load_universe(refresh=False):
    fresh = (os.path.exists(CACHE)
             and time.time() - os.path.getmtime(CACHE) < CACHE_MAX_AGE_H * 3600)
    if fresh and not refresh:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    codes = _pool_codes()
    log("抓股票池 Yahoo 5 年歷史：%d 檔（約 %d 分鐘）" % (len(codes), len(codes) * 0.5 // 60 + 1))
    db = {}
    for i, (c, suf) in enumerate(codes):
        h = src.yahoo_history("%s.%s" % (c, suf), rng="5y")
        time.sleep(0.15)
        if h:
            db[c] = {"t": h["timestamps"], "p": h["adjclose"], "c": h["close"],
                     "v": h["volume"], "m": suf}
        if i and i % 100 == 0:
            log("  %d / %d" % (i, len(codes)))
    h = src.yahoo_history("0050.TW", rng="5y")
    if not h:
        raise SystemExit("抓不到 0050 歷史")
    db["0050.TW"] = {"t": h["timestamps"], "p": h["adjclose"], "c": h["close"],
                     "v": h["volume"], "m": "idx"}
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(db, f)
    return db


def align(rec, didx, n):
    """對齊到 0050 的交易日；停牌/缺值日沿用前一日價（量記 0）。"""
    p, c, v = [None] * n, [None] * n, [None] * n
    for t, a, b, x in zip(rec["t"], rec["p"], rec["c"], rec["v"]):
        i = didx.get(dt.date.fromtimestamp(t))
        if i is not None and a is not None and b is not None:
            p[i], c[i], v[i] = a, b, x or 0
    first = next((i for i, x in enumerate(p) if x is not None), n)
    for i in range(first + 1, n):
        if p[i] is None:
            p[i], c[i], v[i] = p[i - 1], c[i - 1], 0
    return p, c, v


# ---------------- 特徵 ----------------
def feats(p, c, v, t):
    """t＝進場日，只看到 t-1。排序特徵直接用線上的 stock._rank_feats。"""
    j = t - 1
    w = p[j - (WARMUP - 1):j + 1]
    if any(x is None for x in w) or c[j] is None:
        return None
    f = stock._rank_feats({"adjclose": w})
    if not f:
        return None
    vols = [x for x in v[j - 19:j + 1] if x is not None]
    f.update({
        "close": c[j], "advol": sum(vols) / max(len(vols), 1),
        "mom5": w[-1] / w[-6] - 1, "mom60": w[-1] / w[-61] - 1,
        "m12_1": w[-21] / w[-251] - 1,
    })
    return f


# ---------------- 排序方案：回傳 key（越大越好）或 None（剔除） ----------------
def live():
    """線上 stock.recommend() 的排序：stock._rank_ok 濾網＋stock.RANK_FACTORS 截面排名。"""
    return {"filter": stock._rank_ok, "factors": stock.RANK_FACTORS}


def live_rule(lo=None, hi=None, vmax=None):
    """2026-11-27~30 的前版：6-1 動能 ÷ 波動（--sens 的濾網敏感度也用它）。"""
    lo = getattr(cfg, "STOCK_TOP_MIN_MOM20", -0.20) if lo is None else lo
    hi = getattr(cfg, "STOCK_TOP_MAX_MOM20", 0.20) if hi is None else hi
    vmax = getattr(cfg, "STOCK_TOP_MAX_VOL", 0.80) if vmax is None else vmax

    def fn(f):
        if f["mom20"] > hi or f["mom20"] < lo or f["vol"] > vmax:
            return None
        return f["m6_1"] / max(f["vol"], 0.15)
    return fn


def old_rule(f):
    """2026-11 前的舊版：20 日動能為主，>+50% 歸零（題材加分/綜合分無歷史，略）。"""
    return f["mom20"] if f["mom20"] <= 0.5 else 0.0


def _sane(f):
    """共用濾網：近 20 日漲跌 ±20% 內、波動 ≤ 80%。"""
    return -0.20 <= f["mom20"] <= 0.20 and f["vol"] <= 0.80


def combo(factors, filt=_sane):
    """多因子截面排名平均：factors=[(特徵, +1 越大越好 / -1 越小越好)]。
    回傳 dict，由 run() 在每期池內排名後合成（不依賴單位尺度、不用調權重）。"""
    return {"filter": filt, "factors": factors}


def strategies(sens=False):
    out = {"現行(線上)": live(), "前版(6-1動能)": live_rule(), "舊版(20日動能)": old_rule,
           "  近52週高＋低波動": combo([("dd", +1), ("vol", -1)]),
           "  只看低波動": combo([("vol", -1)]),
           "  純12-1動能": lambda f: f["m12_1"],
           "  近52週高＋低波動＋12-1": combo([("dd", +1), ("vol", -1), ("m12_1", +1)])}
    if sens:
        for hi in (0.10, 0.20, 0.30, 9):
            for lo, vmax in ((-9, 9), (-0.20, 9), (-0.20, 0.80), (-0.10, 0.80)):
                out["RAM 漲≤%s 跌≥%s 波動≤%s" % (
                    "∞" if hi == 9 else "%.0f%%" % (hi * 100),
                    "∞" if lo == -9 else "%.0f%%" % (lo * 100),
                    "∞" if vmax == 9 else "%.0f%%" % (vmax * 100))] = live_rule(lo, hi, vmax)
        out["純 6-1 動能"] = lambda f: f["m6_1"]
        out["純 12-1 動能"] = lambda f: f["m12_1"]
    return out


# ---------------- 統計 ----------------
def _rank(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0] * len(xs)
    for k, i in enumerate(o):
        r[i] = k
    return r


def spearman(a, b):
    ra, rb, n = _rank(a), _rank(b), len(a)
    m = (n - 1) / 2
    den = sum((x - m) ** 2 for x in ra)
    return sum((x - m) * (y - m) for x, y in zip(ra, rb)) / den if den else 0.0


def tstat(xs):
    return S.mean(xs) / (S.stdev(xs) / math.sqrt(len(xs))) if len(xs) > 2 and S.stdev(xs) else 0.0


def summarize(rows, label):
    if len(rows) < 3:
        print("  %-28s 期數不足" % label)
        return
    ex = [r - b for _, r, b in rows]
    beta, alpha = S.linear_regression([b for *_, b in rows], [r for _, r, _ in rows])
    h = len(ex) // 2
    down = [r - b for _, r, b in rows if b < 0]
    print("  %-28s 期數%3d  超額 %+5.2f%%  alpha %+5.2f%%  勝0050 %3.0f%%  beta %.2f  t %+5.2f"
          "  前半 %+5.2f%%  後半 %+5.2f%%  0050跌時 %+5.2f%%"
          % (label, len(ex), S.mean(ex) * 100, alpha * 100, 100 * sum(x > 0 for x in ex) / len(ex), beta,
             tstat(ex[::max(HOLD // STEP, 1)]), S.mean(ex[:h]) * 100, S.mean(ex[h:]) * 100,
             S.mean(down) * 100 if down else float("nan")))


# ---------------- 主程式 ----------------
def run(db, sens=False):
    ref = db["0050.TW"]
    dates = [dt.date.fromtimestamp(t) for t in ref["t"]]
    didx = {d: i for i, d in enumerate(dates)}
    n = len(dates)
    bench = align(ref, didx, n)[0]
    stocks = {k: align(v, didx, n) for k, v in db.items() if v["m"] != "idx"}
    strats = strategies(sens)
    res = {k: [] for k in list(strats) + ["題材池等權"]}
    ic_keys = ("mom5", "mom20", "mom60", "m6_1", "m12_1", "vol", "dd")
    ic = {k: [] for k in ic_keys}

    def fwd(p, t):
        if t + HOLD >= n or p[t] is None or p[t + HOLD] is None or not p[t]:
            return None
        return p[t + HOLD] / p[t] - 1

    for t in range(WARMUP, n - HOLD, STEP):
        b = fwd(bench, t)
        if b is None:
            continue
        pool = []
        for p, c, v in stocks.values():
            f = feats(p, c, v, t)
            if not f or f["close"] < MIN_PRICE or f["advol"] < MIN_ADVOL:
                continue
            r = fwd(p, t)
            if r is not None:
                pool.append((f, r))
        if len(pool) < 30:
            continue
        res["題材池等權"].append((dates[t], S.mean(r for _, r in pool), b))
        for name, fn in strats.items():
            if isinstance(fn, dict):           # 多因子截面排名
                sub = [(f, r) for f, r in pool if fn["filter"](f)]
                if len(sub) < TOPN:
                    continue
                tot = [0.0] * len(sub)
                for key, sign in fn["factors"]:
                    for i, rk in enumerate(_rank([sign * f[key] for f, _ in sub])):
                        tot[i] += rk
                sc = sorted(zip(tot, (r for _, r in sub)), key=lambda x: -x[0])
            else:
                sc = sorted(((k, r) for k, r in ((fn(f), r) for f, r in pool) if k is not None),
                            key=lambda x: -x[0])
            if len(sc) >= TOPN:
                res[name].append((dates[t], S.mean(r for _, r in sc[:TOPN]), b))
        ys = [r - b for _, r in pool]
        for k in ic_keys:
            ic[k].append(spearman([f[k] for f, _ in pool], ys))

    span = res["題材池等權"]
    if not span:
        raise SystemExit("沒有可回測的期數（資料太短？）")
    print("回測期間 %s ~ %s｜股票 %d 檔｜每 %d 日換、持有 %d 日、取 %d 檔｜超額＝對 0050"
          % (span[0][0], span[-1][0], len(stocks), STEP, HOLD, TOPN))
    print("現行濾網：近20日漲跌 %+.0f%% ~ %+.0f%%、60日年化波動 ≤ %.0f%%"
          % (getattr(cfg, "STOCK_TOP_MIN_MOM20", -0.2) * 100,
             getattr(cfg, "STOCK_TOP_MAX_MOM20", 0.2) * 100,
             getattr(cfg, "STOCK_TOP_MAX_VOL", 0.8) * 100))
    cut = span[-1][0] - dt.timedelta(days=180)
    for title, keep in (("全期", lambda d: True), ("近 6 個月（%s 起）" % cut, lambda d: d >= cut)):
        print("\n== " + title)
        for k, rows in res.items():
            summarize([x for x in rows if keep(x[0])], k)
    print("\n== 因子 rank IC（對 %d 日超額，全池；正＝越大越好）" % HOLD)
    for k, v in ic.items():
        h = len(v) // 2
        print("  %-6s IC %+.3f  IC>0 比率 %3.0f%%  t %+5.2f   前半 IC %+.3f  後半 IC %+.3f"
              % (k, S.mean(v), 100 * sum(x > 0 for x in v) / len(v), tstat(v[::max(HOLD // STEP, 1)]),
                 S.mean(v[:h]), S.mean(v[h:])))


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--hold" in args:                     # 長線：例 --hold 250（持有一年）
        HOLD = int(args[args.index("--hold") + 1])
    run(load_universe(refresh="--refresh" in args), sens="--sens" in args)
