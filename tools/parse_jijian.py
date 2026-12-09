# 解析技能檢定學科測試參考資料 PDF → 題目 JSON（含每題在 PDF 上的位置，給裁圖用）
import re, json, sys, os, warnings
warnings.filterwarnings('ignore')
import fitz
QRE = re.compile(r'^(\d{1,4})\s*[\.．]\s*[（(]\s*([1-9][\d\s]*)\s*[)）]\s*(.*)$')
HRE = re.compile(r'^(\d{5})\s+(.+?)\s+(甲級|乙級|丙級|單一級|單一|不分級)\s+工作項目\s*(\d+)\s*[：:]\s*(.+)$')
OPT = re.compile(r'[①②③④⑤⑥]')
PUA = re.compile(r'[-]')
FIGWORD = re.compile(r'如圖|下圖|附圖|如下圖|右圖|左圖|上圖|如表|下表|圖\s*[(（]?[一二三四1-9]')
TOP, BOT = 40, 30          # 頁首、頁尾留白（不算題目內容）
def lines_of(doc):
    """每頁的文字行與圖形，依閱讀順序排好：(頁, y0, x0, 種類, 文字, bbox)"""
    out = []
    for pn, page in enumerate(doc):
        H = page.rect.height
        ok = lambda r: r[1] > TOP and r[3] < H - BOT
        d = page.get_text('rawdict')
        for b in d['blocks']:
            bb = b['bbox']
            if b['type'] == 1:
                if bb[2] - bb[0] > 15 and bb[3] - bb[1] > 8 and ok(bb): out.append((pn, bb[1], bb[0], 'IMG', '', tuple(bb)))
                continue
            for l in b['lines']:
                for sp in l['spans']: sp['text'] = ''.join(c['c'] for c in sp['chars'])
                t = ''.join(s['text'] for s in l['spans']).strip()
                if t: out.append((pn, l['bbox'][1], l['bbox'][0], 'T', t, tuple(l['bbox']) + (l['spans'],)))
        try: rects = page.cluster_drawings()          # 線條畫的圖（電路圖等）：把相鄰的線段合成一塊
        except Exception: rects = [d['rect'] for d in page.get_drawings()]
        for r in rects:
            if r.width > 30 and r.height > 18 and ok((r.x0, r.y0, r.x1, r.y1)): out.append((pn, r.y0, r.x0, 'IMG', '', (r.x0, r.y0, r.x1, r.y1)))
    out.sort(key=lambda x: (x[0], round(x[1] / 3), x[2]))
    return out
ANS_RE = re.compile(r'^\s*\d{1,4}\s*[\.．]\s*[（(]\s*[1-9][\d\s]*[)）]')
def answer_box(spans, bb):
    """題號＋答案「13. (2)」在頁面上的範圍，整題截圖時要塗白，免得答案露出來"""
    x1 = bb[0] + 50
    if spans:
        acc = ''
        for sp in spans:
            t = sp['text']; start = len(acc); acc += t
            m = ANS_RE.match(acc)
            if m:
                k = m.end() - start                       # 答案的右括號是這個 span 的第 k 個字
                ch = sp.get('chars') or []
                x1 = (ch[k - 1]['bbox'][2] if 0 < k <= len(ch) else sp['bbox'][2]) + 1
                break
    return (bb[0] - 2, bb[1] - 1, x1, bb[3] + 1)
def parse(path):
    doc = fitz.open(path)
    items, cur, item, meta = [], None, None, {}
    def close():
        nonlocal item
        if item: items.append(item); item = None
    for pn, y, x, kind, t, bb in lines_of(doc):
        spans = bb[4] if len(bb) > 4 else None; bb = bb[:4]
        if kind == 'IMG':
            if item: item['img'] = True; item['figs'].append((pn,) + bb); item['boxes'].append((pn,) + bb)
            continue
        m = HRE.match(t)
        if m:
            close(); cur = {'code': m.group(1), 'name': m.group(2), 'lv': m.group(3), 'wi': int(m.group(4)), 'wn': m.group(5).strip()}; continue
        if re.match(r'^(檔案名稱|版次編號|公告日期|自 ?\d+ ?年)', t):
            k = t.split(':')[0].strip() if ':' in t else 'apply'
            meta[k] = t.split(':', 1)[-1].strip(); continue
        t = re.sub(r'\s*Page \d+ of \d+\s*', ' ', t).strip()
        if not t or re.fullmatch(r'第\s*\d+\s*頁(\s*[，,]?\s*共\s*\d+\s*頁)?|\d+\s*/\s*\d+', t): continue
        m = QRE.match(t)
        if m and cur:
            close(); item = {'no': int(m.group(1)), 'ans': re.sub(r'\s', '', m.group(2)), 'raw': m.group(3), 'wi': cur['wi'], 'wn': cur['wn'], 'code': cur['code'],
                             'img': False, 'figs': [], 'boxes': [(pn,) + bb], 'mask': (pn,) + answer_box(spans, bb)}; continue
        if item:
            item['boxes'].append((pn,) + bb)
            item['raw'] += ('' if re.search(r'[一-鿿，、；：「（]$', item['raw']) and re.match(r'^[一-鿿，。、；：」）]', t) else ' ') + t
    close()
    out = []
    for it in items:
        raw = re.sub(r'\s+', ' ', it.pop('raw')).strip()
        parts = OPT.split(raw); marks = OPT.findall(raw)
        stem = parts[0].strip(); opts = [p.strip().rstrip('。').strip() for p in parts[1:]]
        if opts: opts[-1] = re.sub(r'\s*。\s*$', '', opts[-1]).strip()
        bad = []
        if len(opts) < 2: bad.append('opts')
        if marks and marks != list('①②③④⑤⑥'[:len(marks)]): bad.append('order')
        if any(int(c) > max(len(opts), 4) for c in it['ans'] if c.isdigit()): bad.append('ans')
        if PUA.search(raw): bad.append('glyph')
        if FIGWORD.search(stem) and not it['img']: bad.append('fig?')
        if any(o == '' for o in opts): bad.append('emptyopt')
        it.update(q=stem, o=opts, multi=len(it['ans']) > 1, nopt=max(len(marks), 4 if not marks else 0))
        if bad: it['bad'] = bad
        out.append(it)
    return meta, out

# ---------- 裁圖 ----------
def regions(doc, it, whole):
    """要裁的範圍（每頁一塊）：whole=整題（題目＋選項）；否則只裁圖的部分"""
    src = it['boxes'] if whole else it['figs']
    per = {}
    for pn, x0, y0, x1, y1 in src:
        r = per.get(pn)
        per[pn] = (min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)) if r else (x0, y0, x1, y1)
    out = []
    for pn in sorted(per):
        page = doc[pn]; W, H = page.rect.width, page.rect.height
        x0, y0, x1, y1 = per[pn]
        if whole: x0, x1 = min(x0, 40), max(x1, W - 40)      # 整題：左右拉到版面邊界，題號、選項都包進來
        pad = 4
        r = fitz.Rect(max(0, x0 - pad), max(TOP - 6, y0 - pad), min(W, x1 + pad), min(H - BOT + 6, y1 + pad))
        if r.width > 8 and r.height > 8: out.append((pn, r))
    return out
def crop(doc, it, whole, base, zoom=2.0):
    """裁成 webp；回傳檔名清單"""
    from PIL import Image
    import io
    names = []
    for k, (pn, r) in enumerate(regions(doc, it, whole)):
        z = zoom if whole else max(zoom, min(4.0, 260 / max(1, r.width)))   # 小圖放大一點才看得清楚
        pix = doc[pn].get_pixmap(matrix=fitz.Matrix(z, z), clip=r, alpha=False)
        im = Image.open(io.BytesIO(pix.tobytes('png')))
        mp, mx0, my0, mx1, my1 = it['mask']
        if whole and mp == pn:                             # 塗掉題號旁的答案
            from PIL import ImageDraw
            ImageDraw.Draw(im).rectangle([(mx0 - r.x0) * z, (my0 - r.y0) * z, (mx1 - r.x0) * z, (my1 - r.y0) * z], fill='white')
        name = f'{base}{"-" + str(k + 1) if k else ""}.webp'
        im.save(name, 'WEBP', quality=62, method=6)
        names.append(os.path.basename(name))
    return names

if __name__ == '__main__':
    meta, qs = parse(sys.argv[1])
    print(json.dumps(meta, ensure_ascii=False)); print(len(qs), 'img', sum(q['img'] for q in qs), 'bad', sum(1 for q in qs if q.get('bad')))
