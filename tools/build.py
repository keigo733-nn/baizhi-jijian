# 白紙技檢資料建置：raw/（PDF＋manifest.json）→ data/index.json、data/b/<題庫>.json、data/img/、data/fp/，以及每個職類的網頁 j/、sitemap.xml
# 用法：python3 tools/build.py raw data
# 直接在現有的 data/ 上更新：圖片畫面沒變就沿用舊檔（不會每一季整包重傳）；fp/（題目指紋）只增不刪，題庫換版時網頁靠它把考生的紀錄搬到新版
import json, os, sys, io, re, glob, hashlib, collections, zlib, multiprocessing
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import parse_jijian as P
RAW, OUT = sys.argv[1], sys.argv[2]
LV = {'1': '甲級', '2': '乙級', '3': '丙級', '4': '單一級', '0': '不分級'}
COMMON = {'90006', '90007', '90008', '90009'}
def dump(path, obj):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    t = json.dumps(obj, ensure_ascii=False, separators=(',', ':')); open(path, 'w', encoding='utf-8').write(t); return t
def put(path, im, data=None):
    """存圖；跟現有的檔案看起來一樣就不動它（不同版本的程式壓出來的檔案會差一點點，但畫面相同）"""
    from PIL import Image, ImageChops, ImageStat
    if os.path.exists(path):
        try:
            old = Image.open(path).convert('RGB')
            if old.size == im.size:
                d = ImageChops.difference(old, im)
                if max(ImageStat.Stat(d).mean) < 2.2 and sum(d.convert('L').histogram()[150:]) <= 12: return
        except Exception: pass
    if data is None: b = io.BytesIO(); im.save(b, 'WEBP', quality=62, method=6); data = b.getvalue()
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
def one(a):
    """解析一份題庫。有圖的題目：i＝圖放回題目、選項裡原本的位置（⟦0⟧…，拼成一張圖塊）；f＝題目的附圖；w＝整題截圖（圖的位置判斷不出來，選項不能打亂）"""
    f, use = a
    import pymupdf as fitz
    from PIL import Image
    path = os.path.join(RAW, f); meta, qs = P.parse(path); bid = f[:-4]; d = os.path.join(OUT, 'img', bid); doc = None; rows = []; keep = set()
    qs = [q for q in qs if not q['del']]                       # 官方標明「本題刪題」的不收
    fp = {}
    for q in qs: fp.setdefault(str(q['wi']), {})[str(q['no'])] = q['fp']
    dump(os.path.join(OUT, 'fp', bid + '.json'), fp)
    if not use: return f, meta, qs, []                          # 舊版題庫：只留指紋
    for q in qs:
        x = {}; base = f"{q['wi']}-{q['no']}"
        if q.get('bad') or q['img'] or q.get('inl'):
            doc = doc or fitz.open(path)
            try:
                if q.get('bad'):
                    ims = P.crop(doc, q, True)
                    if not ims or len(ims) > 3: continue        # 裁不出來或跨太多頁（多半是解析錯位）就跳過
                    x['w'] = [f'{base}w{k or ""}.webp' for k in range(len(ims))]; x['n'] = q['nopt'] or 4
                    for n, im in zip(x['w'], ims): put(os.path.join(d, n), im)
                else:
                    if q['img']:
                        ims = P.crop(doc, q, False)
                        if not ims or len(ims) > 3: continue
                        x['f'] = [f'{base}{"-" + str(k + 1) if k else ""}.webp' for k in range(len(ims))]
                        for n, im in zip(x['f'], ims): put(os.path.join(d, n), im)
                    if q.get('inl'):
                        x['i'], data = P.sprite(doc, q); n = base + 'i.webp'
                        put(os.path.join(d, n), Image.open(io.BytesIO(data)).convert('RGB'), data); keep.add(n)
            except Exception as e: print('圖片失敗', bid, base, repr(e)[:80]); continue
            keep |= set(x.get('w', []) + x.get('f', []))
        if 'i' in x: x.setdefault('f', [])                      # 還開著舊版網頁的人會讀 x.f，沒有這一欄會當掉
        rows.append([q['no'], q['wi'], q['ans'], q['q'] + ('（官方題庫沒有附這張圖）' if q.get('nofig') else ''), q['o']] + ([x] if x else []))
    for p in glob.glob(os.path.join(d, '*')):
        if os.path.basename(p) not in keep: os.remove(p)         # 用不到的舊圖
    return f, meta, qs, rows
def main():
    man = json.load(open(os.path.join(RAW, 'manifest.json'), encoding='utf-8')); F = man['files']
    have = [f for f in F if os.path.exists(os.path.join(RAW, f))]
    # 每個職類用哪幾份：同一份題庫有新舊兩版時，用「116/01/01 起報檢者適用」的新版
    picks = {}
    for j in man['jobs']:
        g = collections.OrderedDict()
        for f in j['files']:
            if f in have: g.setdefault((F[f]['pid'], F[f]['lv']), []).append(f[:-4])
        pick = []
        for bs in g.values():
            new = [b for b in bs if '起報檢者適用' in F[b + '.pdf'].get('remark', '')]
            pick.append(sorted(new)[-1] if new else sorted(bs)[-1])
        picks[j['pid'] + '-' + j['lv']] = pick
    used = {b for p in picks.values() for b in p}; prev = {}
    try: prev = json.load(open(os.path.join(OUT, 'index.json'), encoding='utf-8'))
    except Exception: pass
    banks = {}
    # 每處理 12 份換一個新的程序，記憶體才不會一直長大（不要用 ProcessPoolExecutor 的 max_tasks_per_child，在 Python 3.12 會整個卡住）
    with multiprocessing.get_context('fork').Pool(maxtasksperchild=12) as ex:
        for f, meta, qs, rows in ex.imap(one, [(f, f[:-4] in used) for f in have]):
            bid = f[:-4]; mf = F[f]
            if bid not in used: continue
            wis = {}
            for q in qs: wis.setdefault(q['wi'], q['wn'])
            t = dump(os.path.join(OUT, 'b', bid + '.json'), {'id': bid, 'pid': mf['pid'], 'name': mf['name'], 'lv': mf['lv'], 'ver': meta.get('版次編號', ''), 'date': meta.get('公告日期', '').replace(' ', ''),
                     'apply': meta.get('apply', '').replace(' ', ''), 'wi': wis, 'total': len(qs), 'q': rows})
            d = os.path.join(OUT, 'img', bid); ims = sorted(glob.glob(os.path.join(d, '*'))); sz = sum(map(os.path.getsize, ims))
            sig = t + ''.join(f'{os.path.basename(p)}{zlib.crc32(open(p, "rb").read())}' for p in ims)      # 圖片有換，版本也要跟著換，考生的瀏覽器才會抓新的
            banks[bid] = {'pid': mf['pid'], 'name': mf['name'], 'lv': mf['lv'], 'n': len(rows), 'total': len(qs), 'multi': sum(1 for r in rows if len(r[2]) > 1),
                          'apply': meta.get('apply', '').replace(' ', ''), 'v': hashlib.sha1(sig.encode()).hexdigest()[:8], 'im': len(ims), 'kb': round((sz + len(t.encode()) * .3) / 1024)}
    for sub in ('b', 'img'):                                    # 換版後用不到的題庫
        for p in glob.glob(os.path.join(OUT, sub, '*')):
            if os.path.basename(p).split('.')[0] not in used:
                if os.path.isdir(p): [os.remove(x) for x in glob.glob(p + '/*')]; os.rmdir(p)
                else: os.remove(p)
    jobs = []
    for j in man['jobs']:
        pick = picks[j['pid'] + '-' + j['lv']]
        own = [b for b in pick if banks[b]['pid'] not in COMMON]; com = [b for b in pick if banks[b]['pid'] in COMMON]
        main_b = next((b for b in own if banks[b]['pid'] == j['pid']), own[0] if own else None)
        if not main_b: continue
        jobs.append({'id': j['pid'] + '-' + j['lv'], 'pid': j['pid'], 'name': banks[main_b]['name'], 'lv': LV.get(j['lv'], j['lv']), 'own': own, 'com': com,
                     'n': sum(banks[b]['n'] for b in own), 'total': sum(banks[b]['total'] for b in own), 'multi': sum(banks[b]['multi'] for b in own)})
    jobs.sort(key=lambda x: (x['pid'], x['id']))
    hist = collections.defaultdict(list)                        # 有指紋的舊版題庫：{ 職類級別: [舊檔名…] }
    for p in sorted(glob.glob(os.path.join(OUT, 'fp', '*.json'))):
        b = os.path.basename(p)[:-5]
        if b not in used: hist[b[:6]].append(b)
    n = sum(b['n'] for b in banks.values())
    print('jobs', len(jobs), 'banks', len(banks), 'usable', n, 'of', sum(b['total'] for b in banks.values()))
    if len(jobs) < 200: sys.exit('職類太少，可能下載不完整，停止')
    pn = sum(b['n'] for i, b in prev.get('banks', {}).items() if 'v' in b)
    if pn and n < pn * .9: sys.exit(f'題數比上次少太多（{pn} → {n}），可能官方改了格式，停止')
    dump(os.path.join(OUT, 'index.json'), {'updated': man['fetched'], 'source': '勞動部勞動力發展署技能檢定中心「學科測試參考資料」', 'n': n, 'jobs': jobs,
         'banks': {b: {k: v for k, v in x.items() if k in ('pid', 'name', 'lv', 'n', 'total', 'apply', 'v', 'im', 'kb')} for b, x in banks.items()}, 'hist': hist})
    import pages; pages.main(OUT, os.path.dirname(os.path.abspath(OUT)))
if __name__ == '__main__': main()
