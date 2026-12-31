#!/usr/bin/env python3
"""海天線每日更新。抓得到就更新，抓不到就沿用舊值，並把來源名稱寫進頁面。
用法：python update.py          更新 db/ 與 data.js
      python update.py --check  檢查各來源是否過期，過期就以失敗結束，讓 GitHub 寄信通知
GFW_TOKEN 只從環境變數讀取，不會顯示，也不會寫進任何檔案。"""
import csv, datetime as dt, html, io, json, os, re, sys, time, zipfile
import contextlib
import fcntl
import math
import shutil
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
import h3, pandas as pd, requests

os.chdir(os.path.dirname(os.path.abspath(__file__)))
NOW = dt.datetime.now(ZoneInfo('Asia/Taipei')); TODAY = NOW.date(); DAY = dt.timedelta(1)
WEB = requests.Session(); WEB.headers['User-Agent'] = 'horizon-dashboard/1.0 (+https://github.com/GunDamnBoy/horizon)'
FAIL = []; N_SRC = 12
PREVIOUS_FAILURES = []
GPR = '美中新聞風險（AI-GPR，月資料）'
GPS = '飛機定位干擾（GPSJam）'

def read_json(path):
    with open(path, encoding='utf8') as f:
        return json.load(f)

# The CLI reads state only after taking the lock and restoring interrupted output.
STATE = read_json('db/state.json') if __name__ != '__main__' and Path('db/state.json').exists() else {}
START = '2022-11-16'

def get(url, tries=3, **k):
    for i in range(tries):
        try:
            r = WEB.request(k.pop('method', 'GET') if i == 0 else 'POST' if 'data' in k or 'json' in k else 'GET', url, timeout=90, **k)
            if r.status_code == 200 and r.content: return r
            e = f'HTTP {r.status_code}'
        except requests.RequestException as x: e = type(x).__name__
        if i < tries - 1: time.sleep(8 * (i + 1))
    raise RuntimeError(e)

# Merge related CSVs in memory so a bad last response cannot publish half a source.
PENDING = {}

def write_csv(path, text):
    with open(path, 'w', encoding='utf8', newline='') as f:
        if f.write(text) != len(text):
            raise OSError(f'{path} 寫入不完整')
    with open(path, encoding='utf8', newline='') as f:
        if f.read() != text:
            raise OSError(f'{path} 回讀不符')

def step(name):
    def wrap(f):
        previous = STATE.copy()  # source snapshots are replaced, never mutated
        try:
            result = f()
        except Exception as x:
            # requests 的例外（含回傳網頁時的 JSON 解析錯誤）也是 OSError 的子類別，屬於來源失敗。
            if isinstance(x, OSError) and not isinstance(x, requests.RequestException):
                raise
            STATE.clear()
            STATE.update(previous)
            FAIL.append(name)
            print(f'失敗  {name}：{type(x).__name__} {str(x)[:140]}（沿用舊值）', flush=True)
        else:
            for key, frame in PENDING.items():
                write_csv(f'db/{key}.csv', frame.to_csv(date_format='%Y-%m-%d'))
            print(f'成功  {name}：{result}', flush=True)
        finally:
            PENDING.clear()
        return f
    return wrap

def validate_dates(dates):
    dates = pd.DatetimeIndex(dates)
    if dates.hasnans or dates.empty:
        raise ValueError('日期缺失')
    if dates.max().date() > TODAY:
        raise ValueError(f'未來日期 {dates.max().date()}')

MANUAL = dict(disrupt=['start', 'end', 'type', 'detail', 'source'],
              jwc=['date', 'circular', 'taiwan', 'source'])

def scan_dates(repair=False):
    """Before computing any cursor, separate future rows from the active history."""
    issues, rejected = [], []
    for path in sorted(Path('db').glob('*.csv')):
        if path.stem in MANUAL:  # 人工公告可預先登錄，只在生效日納入判定。
            continue
        with path.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.reader(f))
        keep = []
        for row in rows:
            if path.stem == 'trends':
                if not row or not row[0].startswith('20'):
                    keep.append(row)
                    continue
            elif not keep:
                keep.append(row)
                continue
            key = row[0] + ('-01' if path.stem == 'fi' else '')
            if dt.date.fromisoformat(key) > TODAY:
                issues.append(f'{path.name} 未來日期 {key}')
                rejected.append(dict(file=path.name, row=row))
            else:
                keep.append(row)
        if repair and len(keep) != len(rows):
            with path.open('w', newline='', encoding='utf8') as f:
                csv.writer(f, lineterminator='\n').writerows(keep)
    for key, fields in (('hex', ['d']), ('sar', ['s', 'e']), ('pw', ['t']), ('pm', ['d'])):
        for field in fields:
            date = STATE[key][field][:10]
            if dt.date.fromisoformat(date) > TODAY:
                issues.append(f'{key} 未來日期 {date}')
                rejected.append(dict(file='state.json', key=key, value=STATE[key]))
                break
    if repair and rejected:
        # A future snapshot must be replaced by its source before publication.
        with open('db/quarantine.jsonl', 'a', encoding='utf8') as f:
            for obj in rejected:
                f.write(json.dumps(obj, ensure_ascii=False) + '\n')
        print('隔離：' + '、'.join(issues))
    return issues

# Input sanity bounds in native units. These do not define dashboard alerts.
# Compare batches as well as individual observations: a single zero is valid
# for counts, but an entire replacement window of zeros is not.
BOUNDS = {
    'records': {'aircraft_total': (0, 2000), 'ships_total': (0, 500)},
    'off': {'air': (0, 2000), 'plan': (0, 500), 'off': (0, 500)},
    'taiwan': {'n_total': (0, 1500)}, 'luzon': {'n_total': (0, 1000)},
    'twd': {'v': (10, 60)}, 'vix': {'v': (1, 200)},
    'hy': {'v': (0.1, 50)}, 'us10': {'v': (0.1, 25)},
    'pcr': {'vol': (1, 2000), 'oi': (1, 2000)},
    'gpr': {'gus': (0, 1000)}, 'gfw_daily': {'dark': (0, 10000), 'ais': (0, 10000)},
    'gps': {'hex': (60, 1000), 'good': (1, 10000000)},
    'gdelt': {'tot': (1001, 10000000)},
}

def validate_batch(name, new, old):
    validate_dates(new.index)
    if new.index.has_duplicates:
        raise ValueError(f'{name} 日期重複')
    for column, (lo, hi) in BOUNDS[name].items():
        values = pd.to_numeric(new[column], errors='raise').sort_index()
        if not values.between(lo, hi).fillna(False).all():
            raise ValueError(f'{name}.{column} 缺值或單位異常')
        if name in ('records', 'off', 'taiwan', 'luzon') and (values % 1 != 0).any():
            raise ValueError(f'{name}.{column} 不是整數')
        # An upstream rewrite can also erase an older block in a full history.
        erased = (values == 0) & (old[column].reindex(values.index) > 0)
        if erased.rolling(7).sum().eq(7).any():
            raise ValueError(f'{name}.{column} 歷史連續歸零')
        recent = values.tail(28)
        baseline = old[column].reindex(recent.index).dropna()
        if baseline.empty:
            baseline = old[column].tail(28)
        if len(recent) >= 2 and not recent.any() and baseline.any():
            raise ValueError(f'{name}.{column} 整批歸零')
        # 有重疊日期時只比同一天的新舊值，新增的日子可能是真的大幅變動。
        overlap = recent.reindex(baseline.index).dropna()
        compared = recent if overlap.empty else overlap
        if name in ('taiwan', 'luzon') and overlap.empty and (new.n_tanker + new.n_cargo == new[column]).all():
            compared = recent.iloc[:0]     # 全是新日子而且分項與總數相符，視為真實變動
        if len(compared) >= 7:
            ref = baseline.mean()
            if ref > 0 and not ref / 4 <= compared.mean() <= ref * 4:
                raise ValueError(f'{name}.{column} 批次偏離舊值')
        if name in ('twd', 'vix', 'hy', 'us10', 'taiwan', 'luzon'):
            ref = old[column].tail(28).median()
            factor = 1.5 if name == 'twd' else 5
            value = recent.iloc[-1]
            if name in ('taiwan', 'luzon') and value < ref:
                # 封鎖或颱風會讓通行量真的驟降。分項與總數相符就採用，不當成單位錯誤。
                row = new.loc[recent.index[-1]]
                if row.n_tanker + row.n_cargo == value and (value or not row[['n_container', 'capacity']].any()):
                    if value < ref / factor:
                        print(f'警示  {name} {recent.index[-1].date()} 通行 {value:.0f} 艘，遠低於近期中位數 {ref:.0f} 艘，已採用', flush=True)
                    continue
            if ref > 0 and not ref / factor <= value <= ref * factor:
                raise ValueError(f'{name}.{column} 最新值偏離舊值')

def load(n):
    if n in PENDING:
        return PENDING[n]
    return pd.read_csv(f'db/{n}.csv', parse_dates=['date']).set_index('date').sort_index()

def upsert(path, new):
    """Validate before merging. Flush only after the whole source succeeds."""
    name = Path(path).stem
    old = load(name)
    validate_batch(name, new, old)
    m = pd.concat([old, new])
    m = m[~m.index.duplicated(keep='last')].sort_index()
    m.index.name = 'date'
    PENDING[name] = m
    return m

# ───── 抓資料 ─────
def fetch():
    @step('共機與船艦（國防部整理檔）')
    def _():
        t = get('https://pla-tracker.skyfaring.net/data/records.csv').text
        n = pd.read_csv(io.StringIO(t), parse_dates=['date']); o = load('records')
        if not {'aircraft_total', 'ships_total', 'special_event'} <= set(n.columns):
            raise ValueError('共機與船艦欄位不符')
        if len(n) < len(o) or (len(o) and n.date.max() < o.index.max()):
            raise ValueError('筆數或日期倒退')
        validate_batch('records', n.set_index('date'), o)
        write_csv('db/records.csv', t)
        return n.date.max().date()

    @step('公務船（空軍司令部）')
    def _():
        t = get('https://air.mnd.gov.tw/EN/WebInfo/RSS.aspx').text; R = {}
        for i in re.findall(r'<item>(.*?)</item>', t, re.S):
            d = pd.to_datetime(re.search(r'<pubDate>([\d-]+)', i)[1])
            x = re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', html.unescape(i))))
            if 'PLA activities' not in x:
                continue
            if 'detected as of' not in x:
                raise ValueError(f'{d.date()} 公務船報告用語無法辨識')
            # 只讀「detected as of」之前的總數，後文的越線架次不能當成總架次。
            x = x.split('detected as of')[0]
            terms = ('sortie', 'PLAN ship', 'official ship')
            counts = [re.search(r'\b(\d+|no)\s+' + term + r's?\b', x, re.I) for term in terms]
            # 原文遇到 0 會直接省略該項。沒有省略以外的陌生說法，才把缺少的項目當成 0。
            rest = re.sub(r'\b(?:\d+|no)\s+(?:' + '|'.join(terms) + r')s?\b', ' | ', x, flags=re.I)
            unknown = re.search(r'\b\d+\s+(?:[A-Za-z]+\s+){0,3}(?:ship|vessel|boat|aircraft|sortie)s?\b', rest, re.I)
            if not any(counts) or unknown:
                raise ValueError(f'{d.date()} 公務船報告用語無法辨識')
            R[d] = [0 if m is None or m[1].lower() == 'no' else int(m[1]) for m in counts]
        assert len(R) >= 10, f'只讀到 {len(R)} 天'
        return upsert('db/off.csv', pd.DataFrame(R, index=['air', 'plan', 'off']).T.sort_index()).index.max().date()

    @step('匯率、利率、VIX、利差（FRED）')
    def _():
        for n, i in (('twd', 'DEXTAUS'), ('vix', 'VIXCLS'), ('hy', 'BAMLH0A0HYM2'), ('us10', 'DGS10')):
            x = pd.read_csv(io.StringIO(get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={i}&cosd=2022-10-01').text))
            if list(x.columns) not in (['observation_date', i], ['DATE', i], ['date', i]):
                raise ValueError(f'FRED 欄位不符 {i}')
            x.columns = ['date', 'v']
            x['date'] = pd.to_datetime(x.date, format='%Y-%m-%d')
            x['v'] = pd.to_numeric(x.v.replace('.', None))
            validate_dates(x.date)
            m = upsert(f'db/{n}.csv', x.dropna().set_index('date')); time.sleep(1)
        return m.index.max().date()

    @step('海峽通行船數（IMF PortWatch）')
    def _():
        C = ['date', 'n_container', 'n_tanker', 'n_cargo', 'n_total', 'capacity']; P = dict(taiwan='Taiwan Strait', luzon='Luzon Strait')
        def query(n, p):
            j = get('https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query',
                    params=dict(where=f"portname='{p}' AND date >= DATE '{load(n).index.max().date() - 45 * DAY}'", outFields=','.join(C), orderByFields='date', resultRecordCount=1000, f='json')).json()
            return pd.DataFrame([a['attributes'] for a in j['features']])[C]
        try: X = {n: query(n, p) for n, p in P.items()}
        except (KeyError, RuntimeError):            # 查詢額度全球共用，常塞車；改下載整份 CSV（約 9 MB）
            t = get('https://hub.arcgis.com/api/v3/datasets/3da2b9ca97684916b75c4013f95d18ab_0/downloads/data?format=csv&spatialRefId=4326&where=1%3D1').content
            a = pd.read_csv(io.BytesIO(t), encoding='utf-8-sig'); X = {n: a[a.portname == p][C] for n, p in P.items()}
        for n, x in X.items():
            x = x.copy(); x['date'] = pd.to_datetime(x.date, unit='ms') if pd.api.types.is_numeric_dtype(x.date) else pd.to_datetime(x.date.str[:10])
            assert len(x) >= 20, '筆數太少'
            m = upsert(f'db/{n}.csv', x.set_index('date'))
        return m.index.max().date()

    @step('台指選擇權（期交所）')
    def _():
        r = get('https://www.taifex.com.tw/cht/3/pcRatioDown', method='POST', data=dict(queryStartDate=f'{TODAY - 27 * DAY:%Y/%m/%d}', queryEndDate=f'{TODAY:%Y/%m/%d}', down_type='')).content.decode('big5', 'ignore')
        R = {pd.to_datetime(c[0]): [float(c[3]), float(c[6])] for c in (l.split(',') for l in r.splitlines()[1:]) if len(c) > 6 and c[0][:2] == '20'}
        assert R, '沒有資料'
        return upsert('db/pcr.csv', pd.DataFrame(R, index=['vol', 'oi']).T).index.max().date()

    @step('外資買賣超（證交所）')
    def _():
        o = pd.read_csv('db/fi.csv', index_col='m'); m1 = TODAY.replace(day=1)
        for m in ((m1 - DAY).replace(day=1), m1):
            b = get(f'https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=month&monthDate={m:%Y%m%d}&response=json').json(); time.sleep(3)
            t = get(f'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={m:%Y%m%d}&response=json').json(); time.sleep(3)
            if not b.get('data') or not t.get('data'):
                if m == m1 and TODAY.day < 12: continue   # 月初還沒有交易日
                raise RuntimeError(f'{m:%Y-%m} 沒有資料')
            f = lambda s: float(s.replace(',', ''))
            investors = [f(r[3]) for r in b['data'] if r[0].startswith('外資')]
            if not investors:
                raise ValueError('找不到外資資料列')
            o.loc[f'{m:%Y-%m}'] = [round(sum(investors) / 1e8, 2),
                                    round(sum(f(r[2]) for r in t['data']) / 1e8, 2)]
            net, turnover = o.loc[f'{m:%Y-%m}']
            if not math.isfinite(net) or not math.isfinite(turnover) or turnover <= 0 or abs(net) > turnover:
                raise ValueError('外資金額或成交值異常')
        write_csv('db/fi.csv', o.sort_index().to_csv())
        return o.index.max()

    @step(GPR)
    def _():
        o = load('gpr'); need = (TODAY.replace(day=1) - DAY).replace(day=1)
        if o.index.max().date() >= need or (TODAY.day % 3 and GPR not in PREVIOUS_FAILURES): return f'{o.index.max():%Y-%m}，今天不用抓'
        g = pd.read_csv(io.StringIO(get('https://www.matteoiacoviello.com/ai_gpr_files/ai_gpr_bilateral_monthly.csv').text), parse_dates=['Date']).set_index('Date')
        columns = [c for c in g.columns if c in ('USA|China', 'China|USA')]
        if not columns:
            raise ValueError('找不到美中欄位')
        x = g[columns].apply(pd.to_numeric).sum(axis=1, min_count=len(columns)).to_frame('gus')
        x.index.name = 'date'
        if GPR in PREVIOUS_FAILURES and x.index.max().date() < need:
            raise ValueError('尚未補回上月資料')
        return f"{upsert('db/gpr.csv', x['2022-12':]).index.max():%Y-%m}"

    @step(GPS)
    def _():
        man = [r[0] for r in list(csv.reader(io.StringIO(get('https://gpsjam.org/data/manifest.csv').text)))[1:]]
        validate_dates(man)
        last = str(load('gps').index.max().date())
        replace_map = STATE['hex']['d'] > str(TODAY)
        miss = sorted(d for d in man if d > last or (replace_map and d == last))[-30:]
        for d in miss:
            t = get(f'https://gpsjam.org/data/{d}-h3_4.csv').text; hx = red = g = b = 0; X = []
            rows = csv.DictReader(io.StringIO(t))
            if not {'hex', 'count_good_aircraft', 'count_bad_aircraft'} <= set(rows.fieldnames or ()):
                raise ValueError('GPSJam 欄位不符')
            for r in rows:
                la, lo = h3.cell_to_latlng(r['hex'])
                if not (21 <= la <= 27 and 117.5 <= lo <= 124.5): continue
                G, B = int(r['count_good_aircraft']), int(r['count_bad_aircraft'])
                if G + B < 3: continue
                x = max(B - 1, 0) / (G + B); hx += 1; red += x > .1; g += G; b += B
                X.append([round(x * 100, 1)] + [round(q, 3) for p in h3.cell_to_boundary(r['hex']) for q in (p[1], p[0])])
            if hx < 60: continue      # 涵蓋太少，不採用
            upsert('db/gps.csv', pd.DataFrame({'hex': hx, 'red': red, 'good': g, 'bad': b}, index=[pd.to_datetime(d)]))
            STATE['hex'] = dict(d=d, x=X); time.sleep(1)
        if miss and 'gps' not in PENDING and GPS in PREVIOUS_FAILURES:
            raise ValueError('定位資料尚未補回')
        return STATE['hex']['d']

    @step('中台新聞量（GDELT）')
    def _():
        o = load('gdelt'); a = o.index.max().date() + DAY; days = [a + i * DAY for i in range((TODAY - a).days)][-40:]
        def one(d):
            z = zipfile.ZipFile(io.BytesIO(get(f'http://data.gdeltproject.org/events/{d:%Y%m%d}.export.CSV.zip').content)); A, B = set(), set()
            for l in z.read(z.namelist()[0]).decode('utf8', 'ignore').split('\n'):
                f = l.split('\t')
                if len(f) < 58: continue
                A.add(f[57])
                if {f[7], f[17]} == {'CHN', 'TWN'}: B.add(f[57])
            return d, len(A), len(B)
        bad = 0
        for d in days:
            try: r = one(d)
            except Exception: bad += 1; continue
            if r[1] > 1000: upsert('db/gdelt.csv', pd.DataFrame({'tot': r[1], 'm': r[2]}, index=[pd.to_datetime(d)]))
        # 每日檔在次日（UTC）才發布。台北次日 20:00 以後還抓不到，才算來源失敗。
        due = (NOW - dt.timedelta(hours=44)).date()
        if bad == len(days) and any(d <= due for d in days): raise RuntimeError('新的日子都抓不到')
        return f"{load('gdelt').index.max().date()}{'，下一天尚未發布' if days and bad == len(days) else ''}"

    @step('即時發電（台電）')
    def _():
        B = 'https://service.taipower.com.tw/data/opendata/apply/file/'
        j = json.loads(get(B + 'd006001/001.json').content.decode('utf-8-sig')); f = {}
        nm = {'燃氣': '天然氣', '民營電廠-燃氣': '天然氣', '民營電廠-燃煤': '燃煤', '風力': '再生能源', '水力': '再生能源', '太陽能': '再生能源', '其它再生能源': '再生能源'}
        for r in j['aaData']:
            m = re.search(r'\(([\d.]+)%', r['淨發電量(MW)'])
            if '小計' in r['機組名稱'] and m: k = nm.get(r['機組類型'], r['機組類型']); f[k] = f.get(k, 0) + float(m[1])
        # 台電的分母已扣掉抽水與電池充電的用電，白天太陽能多時各類合計會超過 100%。這裡換算成占總發電量的比重。
        total = sum(f.values()); assert 95 < total < 125 and '天然氣' in f, f'占比合計 {total:.0f}%'
        f = {k: v / total * 100 for k, v in f.items()}
        r = json.loads(get(B + 'd006020/001.json').content.decode('utf-8-sig')); res = next(float(q['fore_peak_resv_rate']) for q in r['records'] if 'fore_peak_resv_rate' in q)
        validate_dates([j['DateTime'][:10]])
        STATE['pw'] = dict(t=j['DateTime'], mix={k: round(v, 1) for k, v in f.items() if abs(v) >= .05}, res=res); return j['DateTime']

    @step('預測市場（Polymarket）')
    def _():
        L = []
        for n, i in STATE['pmid']:
            j = get(f'https://gamma-api.polymarket.com/markets/{i}').json(); L.append([n, round(float(json.loads(j['outcomePrices'])[0]) * 100, 1), round(float(j['volumeNum'])), bool(j.get('closed'))]); time.sleep(1)
        if not L or not any(row[1] for row in L) or any(not 0 <= row[1] <= 100 or row[2] < 0 for row in L):
            raise ValueError('預測市場價格異常')
        STATE['pm'] = dict(d=str(TODAY), x=L); p = 'db/pm.csv'; new = not os.path.exists(p); had = '' if new else Path(p).read_text()
        rows = ''.join(f'{TODAY},{r[0]},{r[1]},{r[2]}\n' for r in L if f'{TODAY},{r[0]},' not in had)
        if rows:
            write_csv(p, ('date,market,price,volume\n' if new else had) + rows)
        return [r[1] for r in L]

    @step('衛星船隻偵測（Global Fishing Watch）')
    def _():
        tk = os.environ.get('GFW_TOKEN', '').strip(); assert tk, '還沒設定 GFW_TOKEN'
        e = TODAY - 4 * DAY; s = e - 60 * DAY; R = []
        box = [[118, 21], [124, 21], [124, 27], [118, 27], [118, 21]]
        for m in ('false', 'true'):
            j = get('https://gateway.api.globalfishingwatch.org/v3/4wings/report', tries=4, method='POST', headers={'Authorization': 'Bearer ' + tk}, json={'geojson': {'type': 'Polygon', 'coordinates': [box]}},
                    params={'spatial-resolution': 'LOW', 'temporal-resolution': 'DAILY', 'datasets[0]': 'public-global-sar-presence:latest', 'date-range': f'{s},{e}', 'format': 'JSON', 'filters[0]': f"matched='{m}'"}).json()
            R += [(z['date'], float(z['lat']), float(z['lon']), m, int(z['detections'])) for a in j['entries'] for v in a.values() for z in (v or [])]; time.sleep(3)
        d = pd.DataFrame(R, columns=['date', 'lat', 'lon', 'm', 'n']); d['date'] = pd.to_datetime(d.date.str[:10])
        d = d.pivot_table(index=['date', 'lat', 'lon'], columns='m', values='n', aggfunc='sum', fill_value=0).rename(columns={'false': 'dark', 'true': 'ais'}).reset_index()
        assert len(d) > 500 and {'dark', 'ais'} <= set(d.columns), '資料太少'
        upsert('db/gfw_daily.csv', gfw_daily(d)); STATE['sar'] = gfw_grid(d); return STATE['sar']['e']

def gfw_daily(d):
    """每日加總，不保存單點。bad=1 是衛星比對失敗的日子（整塊緯度帶都沒有對上回報）。"""
    g = d.groupby('date')[['dark', 'ais']].sum(); bad = set(g[g.ais == 0].index)
    for lo in (24.5, 25, 25.5, 26):
        n = d[(d.lat >= lo) & (d.lat < lo + .5)].groupby('date')[['dark', 'ais']].sum(); bad |= set(n[(n.dark >= 15) & (n.ais <= .06 * (n.dark + n.ais))].index)
    z = lambda a, b, o, r: d[d.lat.between(a, b) & d.lon.between(o, r)].groupby('date').dark.sum().reindex(g.index, fill_value=0)
    g['pm'], g['east'], g['bad'] = z(25, 26.3, 119.4, 120.6), z(22, 25.2, 121.6, 124), [int(i in bad) for i in g.index]
    return g.astype(int)

def gfw_grid(d):
    e = d.date.max(); w = d[d.date > e - pd.Timedelta(days=30)]; b = gfw_daily(w); w = w[~w.date.isin(b[b.bad == 1].index)]
    G = lambda k: [[round(float(o), 3), round(float(a), 3), int(v)] for (a, o), v in w.groupby(['lat', 'lon'])[k].sum().items() if v > 0]
    return dict(s=str((e - pd.Timedelta(days=29)).date()), e=str(e.date()), dark=G('dark'), ais=G('ais'))

# ───── 八條警戒線。判定與歷史統計使用同一批未捨入數值 ─────
LIMITS = dict(ts=200, air=20, ship=12, twd=33.2, hy=4)
LINE_NAMES = dict(event='共機與船艦同日升高', disrupt='航班取消或空域劃危險區',
                  ts='台灣海峽通行船數', jwc='倫敦戰爭險水域名單', air='共機日均架次',
                  ship='共艦與公務船日均', twd='美元兌台幣', hy='美國高收益債利差')

def event_days(records):
    return records.index[(records.aircraft_total >= 30) & (records.ships_total >= 16)]

def episodes(days, gap):
    """以相鄰達標日的距離分次，不把延長亮燈的天數算進去。"""
    return [f'{day:%Y-%m}' for i, day in enumerate(days)
            if not i or (day - days[i - 1]).days >= gap]

def traffic_week(traffic):
    return traffic.rolling('7D', min_periods=7).mean()

def manual_rows(name):
    with open(f'db/{name}.csv', encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        if rows.fieldnames != MANUAL[name]:
            raise ValueError(f'{name}.csv 欄位不符')
        for row in rows:
            if None in row or not all(row.values()) or not row['source'].startswith('https://'):
                raise ValueError(f'{name}.csv 第 {rows.line_num} 列格式錯誤')
            for key in (('start', 'end') if name == 'disrupt' else ('date',)):
                if dt.date.fromisoformat(row[key]).isoformat() != row[key]:
                    raise ValueError(f'{name}.csv 日期必須為 YYYY-MM-DD')
            if name == 'disrupt' and row['start'] > row['end']:
                raise ValueError('disrupt.csv 結束日早於開始日')
            if name == 'jwc' and row['taiwan'] not in ('0', '1'):
                raise ValueError('jwc.csv taiwan 必須為 0 或 1')
            yield row

def alert_rules(day, records, traffic, raw):
    """day 是台北判定日。各來源只取截至當日已知的資料。"""
    cutoff = day.isoformat()
    days = event_days(records.loc[:cutoff])
    last = days[-1].date() if len(days) else None
    event = last is not None and day <= last + 7 * DAY
    entries = [r for r in manual_rows('disrupt') if r['start'] <= cutoff]
    disruption = max(entries, key=lambda r: r['end'], default=None)
    active = disruption is not None and day <= dt.date.fromisoformat(disruption['end']) + 7 * DAY
    pending = event and not any(r['start'] <= last.isoformat() <= r['end'] for r in entries)
    jwc = None
    for row in manual_rows('jwc'):
        if row['date'] <= cutoff and (jwc is None or row['date'] >= jwc['date']):
            jwc = row
    listed = jwc is not None and jwc['taiwan'] == '1'

    lines = {k: dict(name=name) for k, name in LINE_NAMES.items()}
    lines['event'].update(on=event, episodes=len(episodes(days, 14)))
    lines['disrupt']['on'] = active
    lines['jwc']['on'] = listed
    history = {}
    for key, limit in LIMITS.items():
        values = raw[key].loc[:cutoff].dropna()
        hits = values < limit if key == 'ts' else values >= limit
        lines[key].update(on=bool(hits.iloc[-1]), value=float(values.iloc[-1]), limit=limit)
        hits = hits.loc['2022-12-01':]
        history[key] = episodes(hits.index[hits], 30)

    # 最新一週缺日，不沿用更早的七日平均來觸發直接升級。
    weekly = traffic_week(traffic.loc[:cutoff])
    week = None if weekly.empty or pd.isna(weekly.iloc[-1]) else float(weekly.iloc[-1])
    direct = ['jwc'] if listed else []
    if week is not None and week < 110:
        direct.append('ts')
    physical = active or lines['ts']['on'] or listed
    if direct or (event and physical):
        state = 'escalate'
    elif event or physical:
        state = 'watch'
    else:
        state = 'normal'
    return dict(state=state, lines=lines, lit=[v['name'] for v in lines.values() if v['on']],
                pending=pending, last=last.isoformat() if last else None, direct=direct,
                week=week, disruption=disruption, jwc=jwc), history

# ───── 計算 ─────
def build():
    S = {}; pc = lambda r: round(float((r <= r.iloc[-1]).mean()) * 100, 1)
    def add(n, x, w=1, d=2, line=110, since=START):
        x = x.dropna().astype(float); r = x.rolling(w).mean().dropna()[since:]
        S[n] = dict(v=round(float(r.iloc[-1]), d), d=str(x.index[-1].date()), p=pc(r), yr=round(float(r.asof(r.index[-1] - pd.Timedelta(days=364))), d), n=len(r), line=[round(float(q), d) for q in r.resample('W').last().dropna().iloc[-line:]]); return r
    R = load('records'); a, s = R.aircraft_total, R.ships_total; full = pd.date_range(R.index[0], R.index[-1])
    ra, rs = add('air', a, 28), add('ship', s, 28); X = {n: add(n, load(n).v) for n in ('twd', 'vix', 'hy', 'us10')}
    traffic = load('taiwan').n_total
    rt = add('ts', traffic, 28); add('ls', load('luzon').n_total, 28); add('pcr', load('pcr').oi)
    g = load('gps'); add('gps', g.bad / (g.good + g.bad) * 100, 7, 3, 60); nw = load('gdelt'); ns = nw.m / nw.tot * 1e4; rn = add('news', ns, 7, 3, 60)
    S['news']['up'] = bool(rn.iloc[-1] > rn.iloc[-29:-1].mean()); add('gus', load('gpr').gus, 1, 1)
    alerts, L = alert_rules(TODAY, R, traffic, dict(air=ra, ship=rs, ts=rt, **X))
    f = pd.read_csv('db/fi.csv', index_col='m'); r = f.net / f.tv * 100; c = r[r.index < f'{TODAY:%Y-%m}']; k = c.index[-1]
    now = f.net.get(f'{TODAY:%Y-%m}'); S['fi'] = dict(m=k, v=round(f.net[k]), rank=int((c < c[k]).sum() + 1 if f.net[k] < 0 else (c > c[k]).sum() + 1), n=len(c), now=None if now is None else round(float(now)))
    ev = R.special_event.fillna(''); Z = dict(N=['北部', '東北'], C=['中部', '西部'], SW=['西南', '南部'], SE=['東南'], E=['東部']); M = []
    F = pd.DataFrame({z: ev.apply(lambda x: any(q in x for q in v)) for z, v in Z.items()}).astype(int)
    for p, q in R.groupby(R.index.to_period('M')): M.append([str(p), int(q.aircraft_total.sum()), int(q.ships_total.sum()), len(q)] + [int(v) for v in F.loc[q.index].sum()])
    o = load('off'); w = a.iloc[-364:].sum(), a.iloc[-728:-364].sum(), s.iloc[-364:].sum(), s.iloc[-728:-364].sum()
    q = load('gfw_daily'); q = q[q.bad == 0]; sar = dict(STATE['sar']); W = q[sar['s']:sar['e']]; base = q['2026-05-01':]; P = lambda d: float(d.dark.sum() / (d.dark.sum() + d.ais.sum()) * 100)
    sar |= dict(days=len(W), f=int(W.dark.sum()), t=int(W.ais.sum()), pct=round(P(W), 1), base=round(P(base), 1), pm=round(float(W.pm.sum() / W.dark.sum() * 100)), east=round(float(W.east.sum() / W.dark.sum() * 100)), ed=round(float(W.east.mean()), 1), eb=round(float(base.east.mean()), 1), mon=[[str(m), round(P(d), 1)] for m, d in q.groupby(q.index.to_period('M')) if len(d) >= 4])
    with open('db/trends.csv', encoding='utf-8-sig') as f:
        tr = [r for r in csv.reader(f) if r and r[0][:2] == '20'][:-1]
    h = lambda x: .5 if x == '<1' else float(x)
    D = dict(meta=dict(built=f'{NOW:%Y-%m-%d %H:%M}', fail=FAIL), months=M[-50:], air=a.reindex(full).fillna(0).astype(int).tolist(), ship=s.reindex(full).fillna(0).astype(int).tolist(), d0=str(full[0].date()), d1=str(full[-1].date()),
             yr=[round((w[0] / w[1] - 1) * 100), round((w[2] / w[3] - 1) * 100)], off=dict(v=round(float(o.off.iloc[-28:].mean()), 1), d=str(o.index[-1].date())), s=S, lit=L, alerts=alerts,
             news=[round(float(v), 1) for v in ns.iloc[-366:]], newsd=str(ns.index[-366:][0].date()), hex=STATE['hex']['x'], gj=dict(d=STATE['hex']['d'], n=len(STATE['hex']['x']), red=sum(x[0] > 10 for x in STATE['hex']['x']), mx=int(g.red.max()), days=len(g)),
             pw=STATE['pw'], pm=STATE['pm']['x'], pmd=STATE['pm']['d'], sar=sar, gt=dict(d0=tr[0][0], d1=tr[-1][0], m=[h(r[1]) for r in tr], u=[h(r[2]) for r in tr], b=[h(r[3]) for r in tr]))
    t = json.dumps(D, ensure_ascii=False, separators=(',', ':'), allow_nan=False)   # 有缺值就停，不寫壞檔
    with open('db/state.json', 'w', encoding='utf8') as f:
        json.dump(STATE, f, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    with open('data.js', 'w', encoding='utf8') as f:
        f.write('window.DATA=' + t + ';\n')
    summary = index(D)
    if (read_json('db/state.json') != STATE or read_json('data/index.json') != summary
            or Path('data.js').read_text() != 'window.DATA=' + t + ';\n'
            or summary['asof'] != str(R.index.max().date())
            or summary['updated'] != D['meta']['built']):
        raise ValueError('輸出驗證失敗')
    return D['meta'], {k: (v['v'], v.get('p')) for k, v in S.items()}, L, D['yr']

def index(D):
    """給每日門面（daily-desk）讀的摘要；標題規則與 app.js 的首頁標題相同。"""
    A, B = D['yr']; S = D['s']; p = 'data/index.json'; old = read_json(p)['days'] if os.path.exists(p) else []
    h = ('飛機少了一半' if -55 <= A <= -45 else '飛機變少' if A <= -10 else '飛機變多' if A >= 10 else '飛機沒什麼變') + '，' + (('船卻更多' if A <= -10 else '船也更多') if B >= 10 else ('船也變少' if A <= -10 else '船卻變少') if B <= -10 else '船沒什麼變')
    alerts = D['alerts']
    O = dict(updated=D['meta']['built'], days=[dict(date=d) for d in sorted({D['meta']['built'][:10], *(x['date'] for x in old)}, reverse=True)[:60]], headline=h, asof=D['d1'], lit=alerts['lit'], lines=len(alerts['lines']), state=alerts['state'], stage=STATE.get('stage', 2), sources=N_SRC, sources_ok=N_SRC - len(D['meta']['fail']),
             air=[S['air']['v'], S['air']['yr']], ship=[S['ship']['v'], S['ship']['yr']], off=D['off']['v'], ts=[S['ts']['v'], S['ts']['yr']], ls=[S['ls']['v'], S['ls']['yr']], twd=[S['twd']['v'], LIMITS['twd']], hy=[S['hy']['v'], LIMITS['hy']], gps=D['gj']['red'], dark=[D['sar']['pct'], D['sar']['base']], truce='2027-07-10')
    if '--build' in sys.argv and old:
        O['days'] = old  # An offline rebuild is not a new fetch.
    os.makedirs('data', exist_ok=True)
    with open(p, 'w', encoding='utf8') as f:
        json.dump(O, f, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return O

LIMIT = dict(records=4, off=4, twd=16, hy=10, taiwan=21, pcr=14, gps=6, gdelt=6, gfw_daily=16)
def check():
    old = scan_dates() + [f'{n} 停在 {m}' for n, k in LIMIT.items() if (TODAY - (m := load(n).index.max().date())).days > k]
    for n, d, k in (('台電', STATE['pw']['t'][:10], 3), ('預測市場', STATE['pm']['d'], 4)):
        if (TODAY - dt.date.fromisoformat(d)).days > k: old.append(f'{n} 停在 {d}')
    print('過期：' + '、'.join(old) if old else '所有來源都在期限內'); sys.exit(bool(old))

# Keep the existing paths for GitHub Pages. One journal covers all three
# replacements. A process killed mid-publish leaves the old generation here.
OUTPUTS = ('db', 'data.js', 'data/index.json')
JOURNAL = Path('.horizon-rollback')

def restore(work, prefix=''):
    if not JOURNAL.exists():
        return
    missing = read_json(JOURNAL / 'missing.json')
    for name in reversed(OUTPUTS):
        saved = JOURNAL / name
        if saved.exists():
            if name == 'db' and Path(name).exists():
                os.rename(name, work / (prefix + 'discarded-db'))
            os.rename(saved, name)
        elif name in missing:
            Path(name).unlink(missing_ok=True)
    os.rename(JOURNAL, work / (prefix + 'restored'))

def publish(work):
    backup = work / 'previous'
    (backup / 'data').mkdir(parents=True)
    missing = [name for name in OUTPUTS if not Path(name).exists()]
    (backup / 'missing.json').write_text(json.dumps(missing))
    Path('data').mkdir(exist_ok=True)
    os.rename(backup, JOURNAL)
    try:
        for name in OUTPUTS:
            if name == 'db':
                os.rename(name, JOURNAL / name)
            elif name not in missing:
                # Leave files readable until their atomic replacement.
                os.link(name, JOURNAL / name)
            os.replace(work / name, name)
        os.rename(JOURNAL, backup)
    except BaseException:
        restore(work)
        raise

def main():
    global STATE
    # Serialize writers, including recovery, without creating a tracked lock.
    fd = os.open('.', os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if '--check' in sys.argv:
            if JOURNAL.exists():
                sys.exit('上次發布中斷，請重新更新')
            STATE = read_json('db/state.json')
            check()
        with tempfile.TemporaryDirectory(dir='.', prefix='.horizon-') as tmp:
            work = Path(tmp).resolve()
            restore(work, 'prior-')
            shutil.copytree('db', work / 'db')
            (work / 'data').mkdir()
            if Path('data/index.json').exists():
                shutil.copy2('data/index.json', work / 'data/index.json')
            if Path('data.js').exists():
                payload = Path('data.js').read_text().strip().removeprefix('window.DATA=').removesuffix(';')
                PREVIOUS_FAILURES[:] = json.loads(payload)['meta']['fail']
            with contextlib.chdir(work):
                STATE = read_json('db/state.json')
                scan_dates(repair=True)
                if '--build' in sys.argv:
                    FAIL[:] = PREVIOUS_FAILURES
                else:
                    fetch()
                issues = scan_dates()
                if issues:
                    raise ValueError('、'.join(issues))
                result = build()
            for name in MANUAL:
                path = Path(f'db/{name}.csv')
                if path.read_bytes() != (work / path).read_bytes():
                    raise ValueError(f'{path} 在更新期間變動，停止發布')
            publish(work)
            print('完成', *result)
    finally:
        os.close(fd)

if __name__ == '__main__':
    main()
