# 白紙技檢資料建置：raw/（PDF＋manifest.json）→ data/index.json、data/b/<題庫>.json
# 用法：python3 tools/build.py raw data
import json, os, sys, glob, collections, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse_jijian as P
RAW, OUT = sys.argv[1], sys.argv[2]
LV = {'1': '甲級', '2': '乙級', '3': '丙級', '4': '單一級', '0': '不分級'}
COMMON = {'90006', '90007', '90008', '90009'}
def one(f):
    """解析一份題庫；有圖的題目裁成圖片：
       f = 題目附圖（選項是文字，照樣打亂）；w = 整題截圖（選項是圖片、或文字讀不出來，選項不打亂）"""
    import fitz
    path = os.path.join(RAW, f); meta, qs = P.parse(path)
    bid = f[:-4]; d = os.path.join(OUT, 'img', bid); doc = None; rows = []
    for q in qs:
        x = 0
        if q.get('bad') or q['img']:
            if doc is None: os.makedirs(d, exist_ok=True); doc = fitz.open(path)
            whole = bool(q.get('bad'))
            try: names = P.crop(doc, q, whole, os.path.join(d, f"{q['wi']}-{q['no']}"))
            except Exception: names = []
            if not names or len(names) > 3: continue          # 裁不出來或跨太多頁（多半是解析錯位）就跳過
            x = {'w': names, 'n': q['nopt'] or 4} if whole else {'f': names}
        rows.append([q['no'], q['wi'], q['ans'], q['q'], q['o']] + ([x] if x else []))
    return f, meta, qs, rows
def main():
    man = json.load(open(os.path.join(RAW, 'manifest.json'), encoding='utf-8'))
    F = man['files']
    os.makedirs(os.path.join(OUT, 'b'), exist_ok=True)
    banks = {}
    with cf.ProcessPoolExecutor() as ex:
        for f, meta, qs, rows in ex.map(one, [f for f in F if os.path.exists(os.path.join(RAW, f))]):
            mf = F[f]
            wis = {}
            for q in qs: wis.setdefault(q['wi'], q['wn'])
            bid = f[:-4]
            json.dump({'id': bid, 'pid': mf['pid'], 'name': mf['name'], 'lv': mf['lv'], 'ver': meta.get('版次編號', ''), 'date': meta.get('公告日期', '').replace(' ', ''),
                       'apply': meta.get('apply', '').replace(' ', ''), 'wi': wis, 'total': len(qs), 'q': rows},
                      open(os.path.join(OUT, 'b', bid + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            banks[bid] = {'pid': mf['pid'], 'name': mf['name'], 'lv': mf['lv'], 'remark': mf.get('remark', ''), 'n': len(rows), 'total': len(qs),
                          'multi': sum(1 for r in rows if len(r[2]) > 1), 'pics': sum(1 for r in rows if len(r) > 5), 'apply': meta.get('apply', '').replace(' ', '')}
    jobs = []
    for j in man['jobs']:
        g = collections.OrderedDict()   # 同一份題庫有新舊兩版時，用「116/01/01 起報檢者適用」的新版
        for f in j['files']:
            b = f[:-4]
            if b in banks: g.setdefault((banks[b]['pid'], banks[b]['lv']), []).append(b)
        pick = []
        for bs in g.values():
            new = [b for b in bs if '起報檢者適用' in banks[b]['remark']]
            pick.append(sorted(new)[-1] if new else sorted(bs)[-1])
        own = [b for b in pick if banks[b]['pid'] not in COMMON]; com = [b for b in pick if banks[b]['pid'] in COMMON]
        main_b = next((b for b in own if banks[b]['pid'] == j['pid']), own[0] if own else None)
        if not main_b: continue
        jobs.append({'id': j['pid'] + '-' + j['lv'], 'pid': j['pid'], 'name': banks[main_b]['name'], 'lv': LV.get(j['lv'], j['lv']), 'own': own, 'com': com,
                     'n': sum(banks[b]['n'] for b in own), 'total': sum(banks[b]['total'] for b in own), 'multi': sum(banks[b]['multi'] for b in own)})
    jobs.sort(key=lambda x: (x['pid'], x['id']))
    json.dump({'updated': man['fetched'], 'source': '勞動部勞動力發展署技能檢定中心「學科測試參考資料」', 'jobs': jobs,
               'banks': {b: {k: v for k, v in x.items() if k in ('pid', 'name', 'lv', 'n', 'total', 'apply')} for b, x in banks.items()}},
              open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('jobs', len(jobs), 'banks', len(banks), 'usable', sum(b['n'] for b in banks.values()), 'of', sum(b['total'] for b in banks.values()), 'with pictures', sum(b['pics'] for b in banks.values()))
    if len(jobs) < 200: sys.exit('職類太少，可能下載不完整，停止')
if __name__ == '__main__': main()
