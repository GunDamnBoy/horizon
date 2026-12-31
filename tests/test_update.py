"""Offline CLI regressions. Each case starts from its own copy of the checkout."""
import builtins
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
# 測試資料固定在這個提交，不受每日更新影響。需要完整的 git 歷史。
BASE = '61166fd8f7af52105474b732506fe7bb9429fbbb'
DateTime = dt.datetime
FIXTURE = subprocess.run(['git', '-C', str(ROOT), 'archive', BASE, 'db', 'data', 'data.js'],
                         check=True, capture_output=True).stdout


def read(path):
    return Path(path).read_text(encoding='utf8')


def page():
    return json.loads(read('data.js').removeprefix('window.DATA=').removesuffix(';\n'))


def summary():
    return json.loads(read('data/index.json'))


def snapshot():
    paths = [*Path('db').rglob('*'), Path('data.js'), Path('data/index.json')]
    return {str(p): p.read_bytes() for p in paths if p.is_file()}


class Update(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(contextlib.chdir(temp.name))
        with tarfile.open(fileobj=io.BytesIO(FIXTURE)) as archive:
            archive.extractall('.', filter='data')
        shutil.copy2(ROOT / 'update.py', 'update.py')
        # 61166fd predates the manual feeds. Keep these fixtures independent of later notices.
        Path('db/disrupt.csv').write_text(
            'start,end,type,detail,source\n2025-12-30,2025-12-30,航班,航班取消,https://example.org/flight\n')
        Path('db/jwc.csv').write_text(
            'date,circular,taiwan,source\n2026-09-16,JWLA-035,0,https://example.org/list\n')
        self.today = dt.date.fromisoformat(summary()['asof'])
        self.responses = {}
        self.log = io.StringIO()

    def invoke(self, *args, hour=11):
        today = self.today

        class Clock(DateTime):
            @classmethod
            def now(cls, tz=None):
                return DateTime.combine(today, dt.time(hour), tzinfo=tz)

        def request(method, url, **kwargs):
            for key, body in self.responses.items():
                if key in url:
                    if callable(body):
                        body = body(kwargs)
                    response = requests.Response()
                    response.status_code = 200
                    response.encoding = 'utf8'
                    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
                    return response
            raise requests.ConnectionError('offline')

        with (patch.object(dt, 'datetime', Clock), patch.object(time, 'sleep'),
              patch.object(requests.Session, 'request', side_effect=request),
              patch.dict(os.environ, GFW_TOKEN='offline' if 'globalfishing' in self.responses else ''), patch('sys.argv', ['update.py', *args]),
              contextlib.redirect_stdout(self.log)):
            runpy.run_path('update.py', run_name='__main__')

    def check_code(self):
        with self.assertRaises(SystemExit) as result:
            self.invoke('--check')
        return int(result.exception.code)

    def test_h1_reject_future(self):
        old = read('db/records.csv')
        self.responses['records.csv'] = old + '2099-01-01,99,0,0,Mixed,40,,,北部\n'
        self.invoke()
        self.assertEqual(read('db/records.csv'), old)
        self.assertIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])
        self.assertEqual(summary()['asof'], str(self.today))

    def test_h1_repair(self):
        old = read('db/records.csv')
        with open('db/records.csv', 'a') as f:
            f.write('2099-01-01,99,0,0,Mixed,40,,,北部\n')
        self.responses['records.csv'] = old
        self.invoke()
        self.assertEqual(read('db/records.csv'), old)
        self.assertNotIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])
        self.assertIn('2099-01-01', read('db/quarantine.jsonl'))

    def test_h1_check(self):
        self.assertEqual(self.check_code(), 0)
        for name in ('records', 'twd', 'us10', 'gps', 'gpr', 'fi', 'pm'):
            with self.subTest(name=name):
                path = Path('db', name + '.csv')
                old = path.read_bytes()
                date = '2099-01' if name == 'fi' else '2099-01-01'
                with path.open('a') as f:
                    f.write(date + ',' + read(path).splitlines()[-1].split(',', 1)[1] + '\n')
                try:
                    self.assertEqual(self.check_code(), 1)
                finally:
                    path.write_bytes(old)

    def test_h1_state_and_manifest(self):
        state = json.loads(read('db/state.json'))
        state['hex']['d'] = '2099-01-01'
        Path('db/state.json').write_text(json.dumps(state))
        self.assertEqual(self.check_code(), 1)
        self.responses['manifest.csv'] = 'date\n2099-01-01\n'
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertIn('GPSJam', self.log.getvalue())

    def test_h2_partial_csv_write(self):
        before = snapshot()
        self.responses['records.csv'] = read('db/records.csv')
        original = builtins.open

        def interrupt(path, mode='r', *args, **kwargs):
            f = original(path, mode, *args, **kwargs)
            if str(path).endswith('records.csv') and mode == 'w':
                f.write(self.responses['records.csv'][:-100])
                f.close()
                raise OSError('partial CSV write')
            return f

        with patch('builtins.open', interrupt), self.assertRaisesRegex(OSError, 'partial CSV'):
            self.invoke()
        self.assertTrue(snapshot() == before, "previous snapshot changed")

    def test_h2_index_write(self):
        before = snapshot()
        original = builtins.open

        def interrupt(path, mode='r', *args, **kwargs):
            f = original(path, mode, *args, **kwargs)
            if str(path).endswith('index.json') and mode == 'w':
                f.close()
                raise OSError('disk full')
            return f

        with patch('builtins.open', interrupt), self.assertRaisesRegex(OSError, 'disk full'):
            self.invoke()
        self.assertTrue(snapshot() == before, "previous snapshot changed")

    def test_m3_invalid_output(self):
        before = snapshot()
        dump = json.dump

        def corrupt(value, f, **kwargs):
            if f.name.endswith('index.json'):
                value = dict(value, asof='2000-01-01')
            return dump(value, f, **kwargs)

        with patch.object(json, 'dump', corrupt), self.assertRaises(ValueError):
            self.invoke()
        self.assertTrue(snapshot() == before, "previous snapshot changed")

    def test_m3_publish_failure(self):
        before = snapshot()
        target = Path('data/index.json').resolve()
        replace = os.replace

        def interrupt(src, dst):
            if Path(dst).resolve() == target:
                raise OSError('publish interrupted')
            return replace(src, dst)

        self.today += dt.timedelta(days=1)
        self.responses['records.csv'] = read('db/records.csv') + f'{self.today},5,0,0,Mixed,8,,,北部\n'
        with patch.object(os, 'replace', interrupt), self.assertRaisesRegex(OSError, 'publish'):
            self.invoke()
        self.assertTrue(snapshot() == before, "previous snapshot changed")

    def test_m3_build_failure(self):
        before = snapshot()
        self.responses['records.csv'] = read('db/records.csv').replace('北部', '東部')
        original = json.dumps

        def fail(obj, **kwargs):
            if isinstance(obj, dict) and 'months' in obj:
                raise ValueError('build interrupted')
            return original(obj, **kwargs)

        with patch.object(json, 'dumps', fail), self.assertRaisesRegex(ValueError, 'build'):
            self.invoke()
        self.assertTrue(snapshot() == before, "previous snapshot changed")

    def test_m3_rebuild_preserves_payload(self):
        # Migrate the six-line archive, checking all unrelated fields before byte comparison.
        legacy, old_index = page(), summary()
        self.invoke('--build')
        current, new_index = page(), summary()
        legacy['meta']['built'] = current['meta']['built']
        for key in legacy:
            self.assertEqual(legacy[key], current[key])
        self.assertEqual(set(new_index), set(old_index) | {'state'})
        for key in old_index.keys() - {'updated', 'lit', 'lines'}:
            self.assertEqual(old_index[key], new_index[key])
        original = snapshot()
        self.today += dt.timedelta(days=1)
        self.invoke('--build')
        for name, key in [('data.js', 'built'), ('data/index.json', 'updated')]:
            stamp = (page()['meta'] if key == 'built' else summary())[key]
            old = original[name]
            old_stamp = json.loads(original['data/index.json'])['updated']
            self.assertEqual(Path(name).read_bytes().replace(stamp.encode(), old_stamp.encode()), old)
        self.assertEqual({k: v for k, v in snapshot().items() if k.startswith('db/')},
                         {k: v for k, v in original.items() if k.startswith('db/')})

    def records(self, data):
        self.responses['records.csv'] = data.to_csv(index=False)

    def ports(self, taiwan, luzon):
        def reply(params):
            frame = taiwan if 'Taiwan' in params['params']['where'] else luzon
            return {'features': [{'attributes': row} for row in frame.to_dict('records')]}
        self.responses['services9'] = reply

    def fred(self, **values):
        for code, default in dict(DEXTAUS=33, VIXCLS=15, BAMLH0A0HYM2=3.5, DGS10=5).items():
            value = values.get(code, default)
            self.responses['id=' + code] = f'observation_date,{code}\n{self.today},{value}\n'

    def test_h3_records_zero_batch(self):
        old = read('db/records.csv')
        data = pd.read_csv('db/records.csv')
        data.loc[data.index[-28:], 'aircraft_total'] = 0
        self.records(data)
        self.invoke()
        self.assertEqual(old, read('db/records.csv'))
        self.assertIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])

    def test_h3_records_spike(self):
        data = pd.read_csv('db/records.csv')
        data.loc[data.index[-1], 'ships_total'] = 800
        self.records(data)
        self.invoke()
        self.assertNotEqual(page()['ship'][-1], 800)
        self.assertIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])

    def test_h3_same_day_degradation(self):
        tw, lu = (pd.read_csv(f'db/{n}.csv').tail(46) for n in ('taiwan', 'luzon'))
        self.ports(tw, lu)
        self.fred()
        self.invoke()
        self.assertNotIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])
        self.assertNotIn('匯率、利率、VIX、利差（FRED）', page()['meta']['fail'])
        old = snapshot()
        self.ports(tw.assign(n_total=0), lu)
        self.fred(DEXTAUS=0)
        self.invoke(hour=13)
        for file in ('db/twd.csv', 'db/taiwan.csv'):
            self.assertTrue(snapshot()[file] == old[file], file)
        self.assertIn('匯率、利率、VIX、利差（FRED）', page()['meta']['fail'])
        self.assertIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])
        self.assertEqual(summary()['days'][0]['date'], str(self.today))
        self.assertEqual(len({r['date'] for r in summary()['days']}), len(summary()['days']))

    def test_h3_units_and_scale(self):
        old = snapshot()
        for values in ({'BAMLH0A0HYM2': 350}, {'BAMLH0A0HYM2': 0.035}, {'DEXTAUS': 60}):
            with self.subTest(values=values):
                self.fred(**values)
                self.invoke()
                self.assertIn('匯率、利率、VIX、利差（FRED）', page()['meta']['fail'])
                for series in ('twd', 'vix', 'hy', 'us10'):
                    key = f'db/{series}.csv'
                    self.assertTrue(snapshot()[key] == old[key], key)

    def test_h3_port_deviation(self):
        tw, lu = (pd.read_csv(f'db/{n}.csv').tail(46) for n in ('taiwan', 'luzon'))
        self.ports(tw.assign(n_total=40), lu)
        self.invoke()
        self.assertEqual(pd.read_csv('db/taiwan.csv').n_total.iloc[-1], tw.n_total.iloc[-1])
        self.assertIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])

    def test_h3_real_extremes_and_single_zero(self):
        r = pd.read_csv('db/records.csv')
        tw = pd.read_csv('db/taiwan.csv')
        i = r.index[r.date == '2024-10-15'][0]
        j = r.index[r.date == '2025-04-03'][0]
        k = tw.index[tw.date == '2025-10-21'][0]
        # Make sure actual incoming rows, not the previous snapshot, supply the extremes.
        r.assign(aircraft_total=r.aircraft_total.mask(r.index == i, 10),
                 ships_total=r.ships_total.mask(r.index == j, 8)).to_csv('db/records.csv', index=False)
        tw.assign(n_total=tw.n_total.mask(tw.index == k, 220)).to_csv('db/taiwan.csv', index=False)
        r.loc[r.index[-1], 'aircraft_total'] = 0
        self.records(r)
        self.ports(tw.iloc[k-25:k+20], pd.read_csv('db/luzon.csv').tail(46))
        self.invoke()
        self.assertEqual(page()['air'][-1], 0)
        r = pd.read_csv('db/records.csv')
        self.assertEqual(r.aircraft_total[i], 153)
        self.assertEqual(r.ships_total[j], 31)
        self.assertEqual(pd.read_csv('db/taiwan.csv').n_total[k], 77)

    def test_h3_other_zero_batches(self):
        old = snapshot()
        self.responses['pcRatioDown'] = 'header\n' + ''.join(
            f'{self.today - dt.timedelta(days=i)},,,0,,,0\n' for i in range(10))
        self.responses['gamma-api'] = {'outcomePrices': '[0,1]', 'volumeNum': 0}
        self.responses['BFI82U'] = {'data': [['外資', '', '', '0']]}
        self.responses['FMTQIK'] = {'data': [['day', '', '0']]}
        self.invoke()
        for series in ('pcr', 'pm', 'fi'):
            name = f'db/{series}.csv'
            with self.subTest(series=series):
                self.assertTrue(snapshot()[name] == old[name])
        self.assertIn('預測市場（Polymarket）', page()['meta']['fail'])
        self.assertEqual(page()['pm'], json.loads(old['db/state.json'])['pm']['x'])

    def rss(self, text):
        self.responses['air.mnd'] = ''.join(
            f'<item><pubDate>{self.today - dt.timedelta(days=i)}</pubDate>'
            f'PLA activities: 5 sorties of PLA aircraft, 6 PLAN ships and {text} operating around Taiwan '
            'were detected as of 6 a.m. (UTC+8) today.</item>'
            for i in range(15))

    def test_h4_rss_unknown_phrase(self):
        before = snapshot()['db/off.csv']
        self.rss('2 official ships')
        self.responses['air.mnd'] = self.responses['air.mnd'].replace('2 official ships', '2 government ships', 1)
        self.invoke()
        self.assertIn('公務船（空軍司令部）', page()['meta']['fail'])
        self.assertEqual(snapshot()['db/off.csv'], before)

    def test_h4_explicit_zero(self):
        self.rss('2 official ships')
        self.responses['air.mnd'] = self.responses['air.mnd'].replace('2 official ships', '0 official ships', 1)
        self.invoke()
        self.assertNotIn('公務船（空軍司令部）', page()['meta']['fail'])
        self.assertEqual(pd.read_csv('db/off.csv').off.iloc[-1], 0)

    def test_h4_gpr(self):
        before = snapshot()['db/gpr.csv']
        self.today = (self.today.replace(day=1) + dt.timedelta(days=32)).replace(day=3)
        self.responses['ai_gpr'] = f'Date,US|China\n{self.today.replace(day=1)},20\n'
        self.invoke()
        self.assertIn('美中新聞風險（AI-GPR，月資料）', page()['meta']['fail'])
        self.assertEqual(snapshot()['db/gpr.csv'], before)

    def test_h4_investors(self):
        before = snapshot()['db/fi.csv']
        self.responses['BFI82U'] = {'data': [['境外投資人', '', '', '5000000000']]}
        self.responses['FMTQIK'] = {'data': [['day', '', '100000000000']]}
        self.invoke()
        self.assertIn('外資買賣超（證交所）', page()['meta']['fail'])
        self.assertEqual(snapshot()['db/fi.csv'], before)

    def test_h4_fred(self):
        self.fred()
        self.responses['id=DGS10'] = f'observation_date,unknown\n{self.today},4.5\n'
        old = snapshot()['db/us10.csv']
        self.invoke()
        self.assertIn('匯率、利率、VIX、利差（FRED）', page()['meta']['fail'])
        self.assertEqual(snapshot()['db/us10.csv'], old)

    def gate(self, event='schedule', bot=True):
        # Run only the local decision block. No Actions, network, real Git or secrets.
        import textwrap
        workflow = read(ROOT / '.github/workflows/update.yml')
        block = workflow.split('- id: c\n        run: |\n')[1].split('\n      - ')[0]
        self.assertNotIn('push', block)
        script = ('date() { echo ' + str(self.today) + '; }\n'
                  'git() { ' + ('echo abc123' if bot else 'true') + '; }\n' +
                  textwrap.dedent(block).replace('${{ github.event_name }}', event))
        subprocess.run(['bash', '-e', '-c', script], check=True,
                       env={'PATH': os.environ['PATH'], 'GITHUB_OUTPUT': 'result',
                            'GITHUB_STEP_SUMMARY': 'summary'})
        return read('result').splitlines()[-1]

    def test_h6_retry_delayed(self):
        self.today += dt.timedelta(days=1)
        self.assertEqual(self.gate(), 'go=yes')

    def test_h6_retry_failed(self):
        self.invoke()
        self.assertTrue(page()['meta']['fail'])
        self.assertEqual(summary()['asof'], str(self.today))
        self.assertEqual(self.gate(), 'go=yes')

    def test_h6_complete_and_manual(self):
        self.assertEqual(self.gate(bot=False), 'go=no')
        self.assertEqual(self.gate('workflow_dispatch'), 'go=yes')

    def test_h6_rebuild_does_not_clear_failure(self):
        self.invoke()
        failures = page()['meta']['fail']
        self.assertTrue(failures)
        self.invoke('--build')
        self.assertEqual(page()['meta']['fail'], failures)
        self.assertEqual(self.gate(), 'go=yes')

    def test_h6_gpr_retry(self):
        self.today = (self.today.replace(day=1) + dt.timedelta(days=32)).replace(day=3)
        name = '美中新聞風險（AI-GPR，月資料）'
        self.invoke()
        self.assertIn(name, page()['meta']['fail'])
        self.today += dt.timedelta(days=1)
        self.invoke()
        self.assertIn(name, page()['meta']['fail'])
        previous = (self.today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
        self.responses['ai_gpr'] = f'Date,USA|China\n{previous},23\n'
        self.invoke(hour=13)
        self.assertNotIn(name, page()['meta']['fail'])
        self.assertEqual(page()['s']['gus']['d'], str(previous))

    def test_h2_short_writer(self):
        before = snapshot()
        content = read('db/records.csv')
        self.responses['records.csv'] = content
        original = builtins.open

        def interrupt(path, mode='r', *args, **kwargs):
            f = original(path, mode, *args, **kwargs)
            if str(path).endswith('records.csv') and mode == 'w':
                write = f.write
                f.write = lambda text: write(text[:text.rindex('\n', 0, -1) + 1])
            return f

        with patch('builtins.open', interrupt), self.assertRaises(OSError):
            self.invoke()
        self.assertTrue(snapshot() == before, 'previous snapshot changed')

    def test_m3_process_exit_then_recover(self):
        import sys
        before = snapshot()
        # Terminate a child after db and data.js switch, before the index can switch.
        child = """
import os, runpy, sys
replace = os.replace
def stop(src, dst):
    if str(dst) == 'data/index.json':
        os._exit(83)
    replace(src, dst)
os.replace = stop
sys.argv = ['update.py', '--build']
runpy.run_path('update.py', run_name='__main__')
"""
        result = subprocess.run([sys.executable, '-B', '-c', child],
                                env={**os.environ, 'GFW_TOKEN': ''}, capture_output=True)
        self.assertEqual(result.returncode, 83, result.stderr)
        with self.assertRaises(SystemExit) as code:
            self.invoke('--check')
        self.assertTrue(code.exception.code)
        # Stop the next run after recovery but before it can write new output.
        with patch('shutil.copytree', side_effect=OSError('stop after restore')), self.assertRaises(OSError):
            self.invoke('--build')
        self.assertTrue(snapshot() == before, 'journal did not restore previous snapshot')

    def test_h6_gpr_still_old(self):
        self.today = (self.today.replace(day=1) + dt.timedelta(days=32)).replace(day=3)
        self.invoke()
        self.responses['ai_gpr'] = 'Date,China|USA\n2024-03-01,21\n'
        self.invoke(hour=13)
        self.assertIn('美中新聞風險（AI-GPR，月資料）', page()['meta']['fail'])

    def test_h3_single_day_port_zero(self):
        tw, lu = (pd.read_csv(f'db/{n}.csv').tail(46) for n in ('taiwan', 'luzon'))
        lu.loc[lu.index[-1], lu.columns[1:]] = 0
        self.ports(tw, lu)
        self.invoke()
        self.assertNotIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])
        self.assertEqual(pd.read_csv('db/luzon.csv').n_total.iloc[-1], 0)

    def test_h1_gps_polluted_state_restored(self):
        import h3
        date = read('db/gps.csv').splitlines()[-1].split(',')[0]
        state = json.loads(read('db/state.json'))
        state['hex']['d'] = '2099-01-01'
        Path('db/state.json').write_text(json.dumps(state))
        self.responses['manifest.csv'] = f'date\n{date}\n'
        cells = sorted(h3.grid_disk(h3.latlng_to_cell(24, 121, 4), 6))[:65]
        self.responses['h3_4.csv'] = ('hex,count_good_aircraft,count_bad_aircraft\n' +
                                      ''.join(f'{cell},20,1\n' for cell in cells))
        self.invoke()
        self.assertEqual(page()['gj']['d'], date)
        self.assertEqual(self.check_code(), 0)

    def test_year_boundary(self):
        self.today = dt.date(self.today.year + 1, 1, 1)
        dec = f'{self.today.year - 1}1201'
        jan = f'{self.today.year}0101'
        self.responses.update({
            'monthDate=' + dec: {'data': [['外資', '', '', '10000000000']]},
            'date=' + dec: {'data': [['day', '', '100000000000']]},
            'monthDate=' + jan: {'data': []}, 'date=' + jan: {'data': []},
        })
        self.invoke()
        fi = page()['s']['fi']
        self.assertNotIn('外資買賣超（證交所）', page()['meta']['fail'])
        self.assertEqual((fi['m'], fi['v'], fi['now']), (f'{self.today.year - 1}-12', 100, None))
        self.assertEqual(summary()['days'][0]['date'], str(self.today))

    def test_complete_retry(self):
        self.records(pd.read_csv('db/records.csv'))
        self.rss('2 official ships')
        self.fred()
        self.ports(pd.read_csv('db/taiwan.csv').tail(46), pd.read_csv('db/luzon.csv').tail(46))
        self.responses['pcRatioDown'] = f'header\n{self.today},,,110,,,99\n'
        self.responses['BFI82U'] = {'data': [['外資', '', '', '5000000000']]}
        self.responses['FMTQIK'] = {'data': [['day', '', '100000000000']]}
        self.responses['manifest.csv'] = 'date\n' + page()['gj']['d'] + '\n'
        self.responses['d006001'] = {
            'DateTime': f'{self.today}T10:00:00',
            'aaData': [{'機組名稱': '小計', '機組類型': kind, '淨發電量(MW)': '1 (50%)'}
                       for kind in ('燃氣', '燃煤')]}
        self.responses['d006020'] = {'records': [{'fore_peak_resv_rate': 12}]}
        self.responses['gamma-api'] = {'outcomePrices': '[0.15,0.85]', 'volumeNum': 123456}
        self.responses['globalfishing'] = lambda request: {'entries': [{'samples': [
            {'date': str(self.today - dt.timedelta(days=day)), 'lat': 24, 'lon': 121.7 + i / 10,
             'detections': 18 if 'true' in request['params']['filters[0]'] else 7}
            for day in range(4, 64) for i in range(10)]}]}
        correct = self.responses.pop('id=DGS10')
        self.invoke()
        self.assertEqual(summary()['sources_ok'], 11, self.log.getvalue())
        self.assertEqual(self.gate(), 'go=yes')
        self.responses['id=DGS10'] = correct
        self.invoke(hour=13)
        self.assertEqual(page()['meta']['fail'], [], self.log.getvalue())
        self.assertEqual(summary()['sources_ok'], 12)
        self.assertEqual(self.gate(), 'go=no')
        self.assertEqual(self.check_code(), 0)
        for file in Path('db').glob('*.csv'):
            if file.stem == 'trends':
                continue
            key = {'disrupt': ['start', 'end', 'type', 'detail'], 'pm': ['date', 'market'], 'fi': ['m']}.get(file.stem, ['date'])
            self.assertFalse(pd.read_csv(file).duplicated(key).any(), file)

    def test_source_html_is_source_failure(self):
        self.records(pd.read_csv('db/records.csv'))
        for key, name in (('BFI82U', '外資買賣超（證交所）'), ('gamma-api', '預測市場（Polymarket）'),
                          ('services9', '海峽通行船數（IMF PortWatch）')):
            with self.subTest(name=name):
                self.responses[key] = '<html>maintenance</html>'
                self.invoke()
                self.assertIn(name, page()['meta']['fail'])
                self.assertNotIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])
                del self.responses[key]

    def test_h4_rss_omits_zero(self):
        texts = ['7 sorties of PLA aircraft and 6 PLAN ships', '6 PLAN ships', '5 PLAN ships and 3 official ships',
                 '23 sorties of PLA aircraft, 6 PLAN ships and 5 official ships']
        expected = [[7, 6, 0], [0, 6, 0], [0, 5, 3], [23, 6, 5]]
        self.responses['air.mnd'] = ''.join(
            f'<item><title>PLA activities</title><pubDate>{self.today - dt.timedelta(days=i)}</pubDate>{texts[i % 4]} '
            'operating around Taiwan were detected as of 6 a.m. (UTC+8) today. '
            '17 out of 23 sorties crossed the median line.</item>' for i in range(12))
        self.invoke()
        self.assertNotIn('公務船（空軍司令部）', page()['meta']['fail'])
        rows = pd.read_csv('db/off.csv').tail(4)[['air', 'plan', 'off']].values.tolist()
        self.assertEqual(rows[::-1], expected)

    def test_h3_real_blockade_is_published(self):
        tw, lu = (pd.read_csv(f'db/{n}.csv').tail(46) for n in ('taiwan', 'luzon'))
        last = dt.date.fromisoformat(tw.date.iloc[-1])
        drop = pd.concat([tw.tail(1)] * 10, ignore_index=True)
        drop['date'] = [str(last + dt.timedelta(days=i + 1)) for i in range(10)]
        for column in ('n_container', 'n_tanker', 'n_cargo', 'capacity'):
            drop[column] = (drop[column] * .06).astype(int)
        drop['n_total'] = drop.n_tanker + drop.n_cargo
        self.today = last + dt.timedelta(days=12)
        self.ports(pd.concat([tw, drop]).tail(46), lu)
        self.invoke()
        self.assertNotIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])
        self.assertLess(page()['s']['ts']['v'], 200)
        self.assertIn('台灣海峽通行船數', summary()['lit'])

    def test_h3_real_drop_without_overlap(self):
        tw, lu = (pd.read_csv(f'db/{n}.csv') for n in ('taiwan', 'luzon'))
        tw.iloc[:-60].to_csv('db/taiwan.csv', index=False)
        drop = tw.tail(46).copy()
        for column in ('n_container', 'n_tanker', 'n_cargo', 'capacity'):
            drop[column] = (drop[column] * .06).astype(int)
        drop['n_total'] = drop.n_tanker + drop.n_cargo
        self.ports(drop, lu.tail(46))
        self.invoke()
        self.assertNotIn('海峽通行船數（IMF PortWatch）', page()['meta']['fail'])
        self.assertLess(page()['s']['ts']['v'], 200)

    def test_gdelt_not_due_is_not_failure(self):
        name = '中台新聞量（GDELT）'
        last = pd.read_csv('db/gdelt.csv').date.iloc[-1]
        self.today = dt.date.fromisoformat(last) + dt.timedelta(days=2)
        self.invoke(hour=10)
        self.assertNotIn(name, page()['meta']['fail'])
        self.invoke(hour=21)
        self.assertIn(name, page()['meta']['fail'])

    def test_h3_large_deployment_is_accepted(self):
        r = pd.read_csv('db/records.csv')
        self.today += dt.timedelta(days=1)
        new = r.tail(1).assign(date=str(self.today), aircraft_total=600, ships_total=150)
        self.records(pd.concat([r, new]))
        self.invoke()
        self.assertEqual((page()['air'][-1], page()['ship'][-1]), (600, 150))

    def test_alert_event_days_and_episodes(self):
        u = runpy.run_path('update.py')
        days = u['event_days'](u['load']('records'))
        self.assertEqual(days.strftime('%Y-%m-%d').tolist(), [
            '2024-05-24', '2024-05-25', '2024-10-15', '2024-12-10', '2024-12-11',
            '2024-12-12', '2025-04-02', '2025-04-03', '2025-09-13', '2025-12-30', '2025-12-31'])
        self.assertEqual(len(u['episodes'](days, 14)), 6)
        self.assertEqual(len(u['episodes'](pd.to_datetime(['2025-01-01', '2025-01-14', '2025-01-28']), 14)), 2)

    def alerts_at(self, date, traffic=None):
        u = runpy.run_path('update.py')
        records = u['load']('records')
        if traffic is None:
            traffic = u['load']('taiwan').n_total
        raw = dict(air=records.aircraft_total.rolling(28).mean(),
                   ship=records.ships_total.rolling(28).mean(),
                   ts=traffic.rolling(28).mean(), twd=u['load']('twd').v, hy=u['load']('hy').v)
        return u['alert_rules'](dt.date.fromisoformat(date), records, traffic, raw)[0]

    def test_alert_history(self):
        for date, event, disruption, sea, state, pending in [
            ('2025-04-03', True, False, False, 'watch', True),
            ('2025-04-10', True, False, False, 'watch', True),
            ('2025-04-11', False, False, False, 'normal', False),
            ('2025-11-12', False, False, True, 'watch', False),
            ('2025-12-30', True, True, False, 'escalate', False),
            ('2025-12-31', True, True, False, 'escalate', True),
            ('2026-01-06', True, True, False, 'escalate', True),
            ('2026-01-07', True, False, False, 'watch', True),
            ('2026-01-08', False, False, False, 'normal', False),
        ]:
            with self.subTest(date=date):
                result = self.alerts_at(date)
                self.assertEqual([result['lines'][k]['on'] for k in ('event', 'disrupt', 'ts')],
                                 [event, disruption, sea])
                self.assertEqual((result['state'], result['pending']), (state, pending))

    def test_alert_traffic_direct(self):
        u = runpy.run_path('update.py')
        traffic = u['load']('taiwan').n_total
        self.assertEqual(str(traffic.index.min().date()), '2019-01-01')
        self.assertEqual(int((u['traffic_week'](traffic) < 110).sum()), 0)
        # A halved last week can still leave the 28-day line off.
        week = pd.Series([250] * 21 + [210] * 7, index=pd.date_range(end='2026-10-01', periods=28))
        self.assertEqual(self.alerts_at('2026-10-01', week)['state'], 'normal')
        week.iloc[-7:] //= 2
        result = self.alerts_at('2026-10-01', week)
        self.assertFalse(result['lines']['ts']['on'])
        self.assertEqual((result['week'], result['state']), (105, 'escalate'))
        week.iloc[-7:] = 110
        self.assertEqual(self.alerts_at('2026-10-01', week)['state'], 'normal')

    def test_alert_manual_inputs(self):
        for name, row in [('jwc', '2026-10-01,TEST,1,https://example.org/list'),
                          ('disrupt', '2099-01-01,2099-01-02,空域,測試,https://example.org/area')]:
            path = Path(f'db/{name}.csv')
            header, rest = read(path).split('\n', 1)
            path.write_text(header + '\n' + row + '\n' + rest)
        self.assertEqual(self.alerts_at('2026-09-30')['jwc']['date'], '2026-09-16')
        before = snapshot()
        self.invoke()
        for file in ('db/jwc.csv', 'db/disrupt.csv'):
            self.assertEqual(Path(file).read_bytes(), before[file])
        alerts = page()['alerts']
        self.assertTrue(alerts['lines']['jwc']['on'])
        self.assertFalse(alerts['lines']['disrupt']['on'])
        self.assertEqual(alerts['jwc']['date'], '2026-10-01')
        self.assertEqual(summary()['state'], 'escalate')
        self.assertEqual(summary()['lit'], alerts['lit'])
        self.assertEqual(summary()['lines'], 8)

    def test_alert_bad_manual_data_aborts_publish(self):
        path = Path('db/jwc.csv')
        path.write_text(read(path).replace(',0,', ',unknown,'))
        before = snapshot()
        with self.assertRaises(ValueError):
            self.invoke('--build')
        self.assertTrue(snapshot() == before)

    def test_alert_incomplete_week_does_not_repeat_old_override(self):
        traffic = pd.Series([250] * 28 + [105] * 7 + [250] * 3,
                            index=pd.date_range(end='2026-10-01', periods=38))
        result = self.alerts_at('2026-10-01', traffic.drop('2026-09-29'))
        self.assertIsNone(result['week'])
        self.assertEqual(result['direct'], [])

    def test_alert_same_day_and_airspace_only(self):
        u = runpy.run_path('update.py')
        dates = pd.date_range('2026-09-29', periods=3)
        records = pd.DataFrame({'aircraft_total': [30, 29, 30], 'ships_total': [15, 16, 16]}, index=dates)
        self.assertEqual(u['event_days'](records).tolist(), [dates[-1]])
        with open('db/disrupt.csv', 'a') as f:
            f.write('2026-10-01,2026-10-03,空域,測試,https://example.org/airspace\n')
        for date, state in [('2026-09-30', 'normal'), ('2026-10-01', 'watch'),
                            ('2026-10-10', 'watch'), ('2026-10-11', 'normal')]:
            self.assertEqual(self.alerts_at(date)['state'], state, date)

    def test_alert_display(self):
        self.invoke('--build')
        cases = []
        for date in ('2025-04-03', '2025-12-30', '2025-12-31', '2026-10-01'):
            result = self.alerts_at(date)
            cases.append([page()['yr'], {}, summary()['headline'], len(result['lit']), result])
        path = Path('db/jwc.csv')
        path.write_text(read(path).replace(',0,', ',1,'))
        self.invoke('--build')
        result = page()['alerts']
        self.assertEqual(result['direct'], ['jwc'])
        self.assertEqual(summary()['state'], 'escalate')
        cases.append([page()['yr'], {}, summary()['headline'], len(result['lit']), result])
        subprocess.run(['node', ROOT / 'tests/rules.cjs'], text=True,
                       input=json.dumps(cases), check=True)

    def test_alert_unrounded_fred(self):
        self.fred(DEXTAUS=33.199, BAMLH0A0HYM2=3.999)
        self.invoke()
        self.assertEqual([summary()[k][0] for k in ('twd', 'hy')], [33.2, 4])
        for k in ('twd', 'hy'):
            self.assertFalse(page()['alerts']['lines'][k]['on'])
        self.assertEqual(summary()['state'], 'normal')

    def test_145_rules(self):
        import itertools
        u = runpy.run_path('update.py')
        self.invoke('--build')
        index = u['index']
        records = u['load']('records')
        traffic = u['load']('taiwan').n_total
        data = page()
        cases = []
        lines = dict(air=20, ship=12, ts=200, twd=33.2, hy=4)
        inactive = dict(air=14, ship=8, ts=220, twd=32, hy=3)

        def compare(a=0, b=0, **changes):
            data['yr'] = [a, b]
            values = {**inactive, **changes}
            for key, value in values.items():
                data['s'][key]['v'] = value
            raw = {k: pd.Series([v], index=[pd.Timestamp(self.today)]) for k, v in values.items()}
            alerts, history = u['alert_rules'](self.today, records, traffic, raw)
            data.update(alerts=alerts, lit=history)
            index(data)
            result = summary()
            expected = {key for key, t in lines.items()
                        if (values[key] < t if key == 'ts' else values[key] >= t)}
            self.assertEqual({k for k, v in alerts['lines'].items() if v['on']}, expected)
            self.assertEqual(result['state'], 'watch' if 'ts' in expected else 'normal')
            self.assertEqual(len(result['lit']), len(expected))
            cases.append([[a, b], values, result['headline'], len(expected), alerts])

        for a, b in itertools.product(
                [-56, -55, -54, -50, -46, -45, -44, -11, -10, -9, 0, 9, 10, 11],
                [-11, -10, -9, 0, 9, 10, 11]):
            compare(a, b)
        for key, line in lines.items():
            for delta in (-.01, 0, .01):
                compare(**{key: round(line + delta, 2)})
        for bits in itertools.product((0, 1), repeat=5):
            compare(**{key: (199 if key == 'ts' else lines[key])
                       for key, bit in zip(lines, bits) if bit})
        self.assertEqual(len(cases), 145)
        subprocess.run(['node', ROOT / 'tests/rules.cjs'], text=True,
                       input=json.dumps(cases), check=True)

    def test_h3_extremes_as_latest(self):
        r = pd.read_csv('db/records.csv')
        for date, key, expected in [('2024-10-15', 'air', 153), ('2025-04-03', 'ship', 31)]:
            with self.subTest(date=date):
                r[r.date < date].to_csv('db/records.csv', index=False)
                self.records(r[r.date <= date])
                self.invoke()
                self.assertEqual(page()[key][-1], expected)
        tw = pd.read_csv('db/taiwan.csv')
        tw[tw.date < '2025-10-21'].to_csv('db/taiwan.csv', index=False)
        self.ports(tw[tw.date <= '2025-10-21'].tail(46), pd.read_csv('db/luzon.csv').tail(46))
        self.invoke()
        self.assertEqual(pd.read_csv('db/taiwan.csv').n_total.iloc[-1], 77)

    def test_h4_missing_gps_columns(self):
        self.responses['manifest.csv'] = f'date\n{self.today}\n'
        self.responses['h3_4.csv'] = 'hex,renamed,count_bad_aircraft\n'
        self.invoke()
        self.assertIn('飛機定位干擾（GPSJam）', page()['meta']['fail'])

    def test_h6_gps_not_recovered_by_rejected_file(self):
        self.responses['manifest.csv'] = f'date\n{self.today}\n'
        self.invoke()
        self.responses['h3_4.csv'] = 'hex,count_good_aircraft,count_bad_aircraft\n'
        self.invoke(hour=13)
        self.assertIn('飛機定位干擾（GPSJam）', page()['meta']['fail'])

    def test_h1_future_fred(self):
        self.fred()
        old = snapshot()['db/twd.csv']
        self.responses['id=DEXTAUS'] += '2099-01-01,34\n'
        self.invoke()
        self.assertEqual(snapshot()['db/twd.csv'], old)
        self.assertIn('匯率、利率、VIX、利差（FRED）', page()['meta']['fail'])
        with open('db/twd.csv', 'a') as f:
            f.write('2099-01-01,34\n')
        self.fred()
        self.invoke(hour=13)
        self.assertEqual(summary()['twd'][0], 33)
        self.assertEqual(self.check_code(), 0)

    def test_h3_historical_unit_shift(self):
        r = pd.read_csv('db/records.csv')
        r.loc[r.date.str.startswith('2025-05'), 'ships_total'] = 0
        self.records(r)
        self.invoke()
        self.assertIn('共機與船艦（國防部整理檔）', page()['meta']['fail'])

    def test_m3_second_failure_after_recovery(self):
        before = snapshot()
        # Simulate a stopped writer that already installed its new database.
        journal = Path('.horizon-rollback')
        journal.mkdir()
        (journal / 'missing.json').write_text('[]')
        Path('db').rename(journal / 'db')
        shutil.copytree(journal / 'db', 'db')
        Path('db/partial').touch()
        target = Path('data/index.json').resolve()
        original = os.replace

        def interrupt(src, dst):
            if Path(dst).resolve() == target:
                raise OSError('second publish interrupted')
            return original(src, dst)

        with patch.object(os, 'replace', interrupt), self.assertRaises(OSError):
            self.invoke('--build')
        self.assertTrue(snapshot() == before)
        self.assertFalse(journal.exists())
