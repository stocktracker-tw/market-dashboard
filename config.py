# -*- coding: utf-8 -*-
"""集中設定：要抓的代碼、各指標權重、檔案路徑。"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
HISTORY_TW = os.path.join(DATA_DIR, "history_tw.csv")   # 台股籌碼每日累積
HISTORY_STOCK_VAL = os.path.join(DATA_DIR, "history_stock_val.csv")  # 個股估值每日累積（算相對估值用）
NEWS_ADJUST_FILE = os.path.join(DATA_DIR, "news_adjust.json")  # 消息面微調（由查證簡報寫入）
HISTORY_SCORE = os.path.join(DATA_DIR, "history_score.csv")  # 綜合分數每日累積
OUTPUT_HTML = os.path.join(OUTPUT_DIR, "dashboard.html")
RAW_CACHE = os.path.join(DATA_DIR, "raw_latest.json")   # 最近一次抓到的原始資料（除錯用）

# Yahoo Finance 代碼 → 內部 key。range=2y 足夠算 MA200 / RSI / 52週高 / 百分位。
YAHOO_SYMBOLS = {
    "^TWII": "twii",        # 台股加權指數
    "0050.TW": "t0050",     # 元大台灣50
    "^GSPC": "spx",         # S&P 500
    "^IXIC": "nasdaq",      # 那斯達克
    "^DJI": "dji",          # 道瓊
    "^SOX": "sox",          # 費城半導體
    "^VIX": "vix",          # 標普恐慌指數
    "^VIX3M": "vix3m",      # 3個月期 VIX（看期限結構）
    "^VXN": "vxn",          # 那斯達克波動率
    "^TNX": "us10y",        # 美國10年期公債殖利率
    "^IRX": "us3m",         # 美國13週(3M)國庫券殖利率
    "DX-Y.NYB": "dxy",      # 美元指數
    "GC=F": "gold",         # 黃金期貨
    "HG=F": "copper",       # 銅期貨
    "CL=F": "oil",          # 原油期貨
    "HYG": "hyg",           # 高收益債 ETF
    "IEF": "ief",           # 7-10年美債 ETF
    "TLT": "tlt",           # 20年+美債 ETF
    "TIP": "tip",           # 抗通膨債 ETF
    "TWD=X": "usdtwd",      # 美元兌台幣
}

PILLAR_NAMES = {
    "fear": "恐慌與情緒",
    "valuation": "估值水位",
    "macro": "通膨利率總經",
    "trend": "趨勢・技術面",
    "chips": "籌碼（法人vs散戶）",
}

# ======================================================================
# ★★★ 可調設定區：想調整訊號靈敏度／權重，改這裡就好 ★★★
# ======================================================================

# 1) 五大面向權重（總和不必=100，會自動正規化；缺資料的面向自動剔除）。
#    2026-07 改「順勢個性」配置：順勢重倉、籌碼重（散戶行為是反指標）、
#    輕總經與估值（不猜景氣、不抄底）。
#    ⚠ 誠實註記：截至改版當下，回測「支柱 IC」顯示總經是唯一明顯有預測力
#    的支柱（3月 IC≈+0.36）、趨勢趨近 0——這份權重是風格選擇而非證據選擇；
#    表現好壞由回測頁的體檢卡/IC 卡持續記錄，用數據回頭修。
#    （舊配置備查：fear22 / valuation20 / macro14 / trend24 / chips20）
PILLAR_WEIGHTS = {
    "fear": 16,        # 恐慌與情緒（人棄我取，但不主導）
    "valuation": 10,   # 估值（不為便宜而買）
    "macro": 12,       # 總經（看戲成分居多，留一點當煞車）
    "trend": 34,       # 趨勢動能 + 技術面（主菜：趨勢在就參與）
    "chips": 28,       # 籌碼：法人 vs 散戶（別當追高的那隻韭菜）
}

# 2) 各指標在「所屬面向內」的相對權重（key 對應 indicators.py 的指標 key）。
#    想讓某指標更有份量就調高、想忽略就設 0。
INDICATOR_WEIGHTS = {
    # 恐慌
    "vix": 1.0, "vix_term": 0.8, "fear_greed": 1.2,
    # 估值
    "tw_val": 1.0, "dd_spx": 0.8, "dd_twii": 0.8,
    # 總經
    "cpi": 1.0, "ust": 0.8, "dxy": 0.7, "copper_gold": 0.5, "ndc": 0.8,
    # 趨勢・技術面（由趨勢品質/技術指標主導；舊 trend_*/rel 已隨 bias 機制移除）
    "tq_twii": 1.6, "tq_spx": 1.0,                 # A・長期趨勢品質（主導）
    # 布林與 K 線設 0：回測頁指標成績單（2026-11，n=81 月）對未來 3 個月報酬的
    # Spearman IC 分別為 -0.17、-0.14，超出雜訊帶（±0.11）而且方向相反——
    # 逆勢解讀在台股這段期間指錯方向。保留計算與顯示，只是不進分數；
    # 之後成績單轉正再調回 0.5。
    "macd_twii": 0.6, "boll_twii": 0.0, "atr_twii": 0.4,   # C・技術面
    "candle_twii": 0.0,                            # B・K 線型態
    # 籌碼
    "inst": 1.0, "margin": 1.0, "diverg": 1.5, "volume": 0.5,
    "ptt": 0.6,                                    # 散戶情緒溫度計（PTT，逆勢）
}

# 3) 紅綠燈門檻：進場機會分數 >= GREEN 亮綠（偏多/加碼）、< RED 亮紅（偏空/保守）、中間黃燈。
LIGHT_GREEN_MIN = 58
LIGHT_RED_MAX = 42

# 4) 綜合分數 → 等級 / 建議 / 定額倍數。由高到低比對（分數 >= 門檻就採用）。
#    倍數＝相對你平常每月定額金額的建議比例，純示意可自行改。
# band 名改「市場溫度」語彙（網站定位＝觀察大盤，不再給扣款指令）；
# 倍數仍保留給 strategy_backtest 的主動策略模擬用，前台不顯示。
ACTION_BANDS = [
    (70, "遍地黃金區", "數據難得排這麼整齊——恐慌給的折扣，歷史上都是事後才看得懂的禮物。", 2.0),
    (58, "機會偏多區", "數據站在買方這邊。該貪的時候別慫，但貪也要分批，不是歐印。", 1.5),
    (45, "中性區",     "不上不下，最無聊但最不會出事的位置。沒事就把手機關掉。", 1.0),
    (35, "偏熱謹慎區", "市場開始擠了。手癢想追的，先想想上次追高的下場。", 0.5),
    (0,  "過熱危險區", "全場都樂觀的時候，剩下能買的人不多了。逞英雄沒獎品。", 0.25),
]

# 4a-1) 低分區（< 45）依「為什麼低」換說法：百分位校準後，低分可能是過熱，也可能是恐慌或轉弱。
#   判斷只看大盤狀態（scoring.low_band_reason）：
#     恐慌：VIX ≥ LOW_BAND_PANIC_VIX，或加權距一年高點 ≤ LOW_BAND_PANIC_DD，或近 20 日 ≤ LOW_BAND_PANIC_R20
#     過熱：加權距一年高點 ≥ LOW_BAND_HOT_DD 且 VIX < LOW_BAND_HOT_VIX（貼著高點又很平靜）
#     其餘：轉弱（沒恐慌也沒瘋，就是買盤變少）
#   定額倍數不變，只換名稱與說明。key＝(原 band 名稱, 原因)。
LOW_BAND_PANIC_VIX = 25
LOW_BAND_PANIC_DD = -0.12
LOW_BAND_PANIC_R20 = -0.08
LOW_BAND_HOT_DD = -0.03
LOW_BAND_HOT_VIX = 20
LOW_BAND_VARIANTS = {
    ("偏熱謹慎區", "panic"): ("恐慌觀望區", "市場在怕、數據還沒站穩。定額照扣，加碼等趨勢企穩再說——接刀沒有獎品。"),
    ("過熱危險區", "panic"): ("恐慌亂流區", "恐慌還在擴散、法人在賣。順勢的規矩是先站開：定額別停，但別加碼、別攤平。"),
    ("偏熱謹慎區", "weak"):  ("偏弱謹慎區", "沒恐慌也沒瘋，就是買盤變少了。不追、不加碼，照原本節奏走。"),
    ("過熱危險區", "weak"):  ("轉弱警戒區", "趨勢和籌碼一起轉弱，不是恐慌也不是過熱，是沒人想買。先保守，等籌碼回來。"),
    # ("…", "hot") 不在表裡 → 沿用 ACTION_BANDS 原本的「過熱」說法
}

# 4b) 綜合分數「對比」旋鈕：分數常被一堆窄區間指標拉回 50，導致「積極加碼/保守」
#     幾乎不會觸發、定額倍數老是卡在 1.0~1.5。此值 >1 會以 50 為中心把分數拉開：
#       composite = 50 + (composite-50) * COMPOSITE_CONTRAST  （夾在 0-100）
#     1.0＝完全不變（預設、安全）；想更敢喊就調 1.2~1.4，但務必用 forecast.py 回測，
#     確認沒有增加假訊號/反指標再上線。
COMPOSITE_CONTRAST = 1.0

# 4c) 顯示層「歷史百分位校準」：raw 分數 → 對照自己過去分佈的百分位。
#     今天比歷史上 85% 的日子樂觀就顯示 85 → 0-100 每一格都有意義、5 級 band
#     都會被用到，且自動適應市場環境（比 CONTRAST 硬拉誠實）。
#     history_score.csv 永遠存 raw，校準只在顯示層做（避免自我參照）。
#     歷史樣本不足 CALIBRATION_MIN_DAYS 時自動退回 raw 顯示。
#     門檻 80：現有歷史約 91 日（含回測補值）即可啟用；分佈樣本會隨每日累積更穩。
# 4d) 分數算法風格：
#   "trend"      ＝順勢結構（股癌式）：恐慌亂流＝先站開、深跌的刀＝別接（企穩才加回）、
#                  便宜與景氣燈號只當背景；高分要靠趨勢健康＋籌碼站隊＋散戶沒瘋。
#   "contrarian" ＝原逆勢抄底：恐慌/跌深/便宜＝加分。
# 切換後 raw 分數水位會重新校準（歷史百分位自動適應，過渡期分數會漂），
# 準不準由回測頁的體檢卡/IC 卡持續記錄——讓數據當裁判。
SCORING_STYLE = "trend"

COMPOSITE_CALIBRATION = True
CALIBRATION_MIN_DAYS = 80

# 5) 台股籌碼回補天數（首次執行往回抓幾個交易日，建立背離訊號視窗）。
BACKFILL_TRADING_DAYS = 20


# 6) 綜合分數歷史回測天數（backtest.py 會回算最近 N 個交易日的分數，讓走勢圖立刻有東西看）。
BACKTEST_DAYS = 60

# 7) 手機/區網瀏覽：serve.ps1 用的埠號，與儀表板自動重新整理秒數（meta refresh）。
SERVE_PORT = 8011
REFRESH_SECONDS = 1800

# 8) 在外面看：發佈到 GitHub Pages（PC 每天跑完自動上傳，手機隨時隨地可看）。
#    設定步驟見 README「在外面看（雲端發佈）」。權杖存在 data\github_token.txt（切勿外流/上傳）。
PUBLISH_ENABLED = True            # GitHub 設好後改成 True，main.py 跑完就會自動發佈
GITHUB_USER = "stocktracker-tw"  # 你的 GitHub 帳號（已改名，舊名 hjack19981006-prog 自動重導）
GITHUB_REPO = "market-dashboard"  # 網址 = stocktracker-tw.github.io/market-dashboard/
GITHUB_BRANCH = "main"
GITHUB_TOKEN_FILE = os.path.join(DATA_DIR, "github_token.txt")
# 用中性 bot 身分發 commit，避免把個人 email 寫進公開 repo 歷史
GIT_COMMIT_NAME = "Stock Tracker Bot"
GIT_COMMIT_EMAIL = "noreply@stocktracker.app"

# 9) AI 噴發 / 泡沫 情境（meltup.py）。
#    預設只在儀表板加一塊「噴發/泡沫」警示面板，不動你的進場分數。
#    MELTUP_AWARE=True 時：偵測到「噴發中（趨勢完好）」就把定額倍數設下限（不砍到底、
#    不錯過行情），改以「跌破 50 日線」作為減碼訊號——也就是『參與但設好停損』。
MELTUP_AWARE = True                # 預設開：偵測到「噴發中(趨勢完好)」就維持參與、以跌破50日線為減碼訊號
MELTUP_FLOOR = 1.0                 # 噴發期的定額倍數下限（MELTUP_AWARE=True 時生效）

# 消息面微調（B案）：由「已查證的簡報」輸出一個小幅、有上限、會隨時間衰退的分數微調。
#   只反映「價格尚未反映的新催化 / 敘事真偽惡化」，避免與已反映的量化指標重複計算。
#   簡報沒更新時會自動淡出到 0（不會殘留舊消息）。
NEWS_ADJUST_ENABLED = True
NEWS_ADJUST_CAP = 8                # 微調上限（±分）
NEWS_ADJUST_MAX_AGE_DAYS = 5       # 超過天數線性衰退到 0
BRIEFING_MAX_AGE_DAYS = 5

# 追蹤的 Podcast RSS（消息頁「最新一集」盒）。抓不到就用快取、再沒有就不顯示。
# 換節目改這行即可（SoundOn 的 feed 格式：feeds.soundon.fm/podcasts/<id>.xml）。
PODCAST_RSS = "https://feeds.soundon.fm/podcasts/954689a5-3096-43a4-a80b-7810b219cef3.xml"

# Threads 關鍵字聲量（碎念風口段引用）。需要含 threads_keyword_search 權限的
# access token，貼進 data/threads_token.txt 即自動啟用；沒有檔案就整段跳過。
# （到 developers.facebook.com 你的 Threads App → 權限加 threads_keyword_search
#  → 重新產生長效 token。與發文用的 THREADS_ACCESS_TOKEN 可以是同一顆。）
THREADS_TOKEN_FILE = os.path.join(DATA_DIR, "threads_token.txt")          # 每日 AI 簡報超過幾天沒更新就自動不顯示（避免舊簡報被當成今天的）

# 10) 個股版進場分數（stock.py）：四個面向的權重（缺資料自動重新分配）。
STOCK_WEIGHTS = {
    "env": 25,        # 大盤環境（用儀表板的綜合分數當背景）
    "trend": 25,      # 個股趨勢（均線/RSI/回檔；自選/推薦股完整版用）
    "chips": 30,      # 個股籌碼（法人買超 vs 散戶融資）
    "valuation": 20,  # 個股估值（PE/PB/殖利率；產業差異大，權重較低）
    "lite_tech": 12,  # 搜尋輕量技術分（今日K線/收盤位置/漲跌＋累積後短均線）
}
STOCK_INST_DAYS = 5                # 個股法人買賣超累計的交易日數
STOCK_KLINE_DAYS = 60              # 個股卡 K 線顯示的交易日數（含 5/20 均線）

# 自選股清單：每天排程會一起算好、做成儀表板的「個股」分頁。空 list = 不產生個股頁。
STOCK_WATCHLIST = ["2330", "0050", "2317", "2454", "2308"]
STOCK_VAL_MIN_HISTORY = 15         # 個股估值改用「自身歷史百分位」所需的最少累積天數

# 置頂「最推薦潛力股」：每天從全市場自動挑進場分數最高的中大型股，置頂在個股頁。
STOCK_TOP_N = 8                    # 推薦檔數
STOCK_TOP_MIN_PRICE = 15          # 篩選：股價下限（避開雞蛋水餃股）
STOCK_TOP_MIN_MARGIN = 2000       # 篩選：融資餘額下限（張，確保有流動性/信用交易）
STOCK_TOP_MAX_MOM20 = 0.20        # 排序濾網：近 20 日已漲超過此幅度不推（避開短期過熱後的反轉）
STOCK_TOP_MIN_MOM20 = -0.20       # 排序濾網：近 20 日已跌超過此幅度不推（避開崩跌中的前強勢股）
STOCK_TOP_MAX_VOL = 0.80          # 排序濾網：近 60 日年化波動上限（壓低 beta，大盤跌時少跌）

# 題材：推薦要「有題材」才入選（避開沒故事的價值陷阱）。
STOCK_TOP_REQUIRE_THEME = True
# 「有題材」的產業別（客觀、全市場；可自行增刪）。偏成長/電子/熱門循環。
HOT_INDUSTRIES = ["半導體", "電腦及週邊", "光電", "通信網路", "電子零組件", "其他電子",
                  "電機機械", "綠能環保", "數位雲端", "生技醫療", "資訊服務"]
# 細題材標籤（顯示用＋也算「有題材」）。為範例清單，請依當下熱點自行增修。
THEMES = {
    "AI伺服器": ["2317", "2382", "3231", "2376", "6669", "3711", "2356"],
    "散熱": ["3017", "3324", "6230"],
    "重電": ["1503", "1504", "1513", "1514", "1519"],
    "軍工航太": ["2634", "2645"],
    "PCB/載板": ["3037", "8046", "6269", "3189"],
    "記憶體": ["2408", "2344", "3260"],
    "網通/衛星": ["2345", "6285", "3163", "2419"],
    "機器人/自動化": ["2049", "1590"],
    "矽光子/CPO": ["4979", "3450", "6526"],
    "功率元件": ["2481", "5425", "8255", "3675", "6435"],
    "電源/BBU": ["2308", "6282", "3211", "3323", "6781"],
    "玻纖/CCL": ["2383", "6274", "6213", "1815"],
    "光通訊": ["4977", "6451", "3081"],
    "無人機": ["8033", "5371"],
    "高速傳輸": ["3665", "3533"],
}
# ※ 題材會輪動：這張表是「命名」用，熱不熱由 stock.theme_heat() 每天用
#   實際動能＋法人買超算出來，冷掉的題材自然不會被選股引用；但全新題材
#   要記得來這裡加一行，選股才叫得出它的名字。

# 11) 國安基金（國家金融安定基金）歷次「決議啟動護盤」日期，給 nsf_backtest.py 用。
#     以管理委員會決議／宣布日為準（實際買進日多半同日或次一交易日，官方不即時公布）。
#     各來源相差 1~4 天的：2004（5/16~5/20）、2008（9/18 或 9/19）、2015（8/25 或 8/26）。
#     有新的護盤就在最後加一行。
NSF_EVENTS = [
    ("2000-03-16", "首次政黨輪替"),
    ("2000-10-03", "網路泡沫＋油價"),
    ("2004-05-20", "319 槍擊案後"),
    ("2008-09-18", "金融海嘯"),
    ("2011-12-21", "歐債危機"),
    ("2015-08-25", "人民幣貶值股災"),
    ("2020-03-20", "新冠疫情"),
    ("2022-07-13", "升息＋俄烏"),
    ("2025-04-09", "美國對等關稅"),
    ("2026-11-06", "第 10 次（護盤中）"),
]
