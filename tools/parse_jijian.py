# 解析技能檢定學科測試參考資料 PDF → 題目 JSON
import re, json, sys, os, warnings
warnings.filterwarnings('ignore')
import fitz
QRE = re.compile(r'^(\d{1,4})\s*[\.．]\s*[（(]\s*([1-9][\d\s]*)\s*[)）]\s*(.*)$')
HRE = re.compile(r'^(\d{5})\s+(.+?)\s+(甲級|乙級|丙級|單一級|單一|不分級)\s+工作項目\s*(\d+)\s*[：:]\s*(.+)$')
OPT = re.compile(r'[①②③④⑤⑥]')
PUA = re.compile(r'[-]')
def lines_of(doc):
    out = []
    for pn, page in enumerate(doc):
        H = page.rect.height
        d = page.get_text('dict')
        for b in d['blocks']:
            y0 = b['bbox'][1]; x0 = b['bbox'][0]
            if b['type'] == 1:
                w = b['bbox'][2] - b['bbox'][0]; h = b['bbox'][3] - b['bbox'][1]
                if w > 15 and h > 8 and y0 > 40 and b['bbox'][3] < H - 30: out.append((pn, y0, x0, 'IMG', ''))
                continue
            for l in b['lines']:
                t = ''.join(s['text'] for s in l['spans']).strip()
                if t: out.append((pn, l['bbox'][1], l['bbox'][0], 'T', t))
        for dr in page.get_drawings():   # 用線條畫的圖（電路圖等）
            r = dr['rect']
            if r.width > 40 and r.height > 25 and r.y0 > 40 and r.y1 < H - 30: out.append((pn, r.y0, r.x0, 'IMG', ''))
    out.sort(key=lambda x: (x[0], round(x[1] / 3), x[2]))
    return out
def parse(path):
    doc = fitz.open(path)
    items, cur, item, meta = [], None, None, {}
    def close():
        nonlocal item
        if item: items.append(item); item = None
    for pn, y, x, kind, t in lines_of(doc):
        if kind == 'IMG':
            if item: item['img'] = True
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
            close(); item = {'no': int(m.group(1)), 'ans': re.sub(r'\s', '', m.group(2)), 'raw': m.group(3), 'wi': cur['wi'], 'wn': cur['wn'], 'code': cur['code'], 'img': False}; continue
        if item: item['raw'] += ('' if re.search(r'[一-鿿，、；：「（]$', item['raw']) and re.match(r'^[一-鿿，。、；：」）]', t) else ' ') + t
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
        if any(int(c) > len(opts) for c in it['ans'] if c.isdigit()): bad.append('ans')
        if PUA.search(raw): bad.append('glyph')
        if re.search(r'如圖|下圖|附圖|如下圖|右圖|左圖|上圖|如表|下表|圖\s*[(（]?[一二三四1-9]', stem) and not it['img']: bad.append('fig?')
        if any(o == '' for o in opts): bad.append('emptyopt')
        it.update(q=stem, o=opts, multi=len(it['ans']) > 1)
        if bad: it['bad'] = bad
        out.append(it)
    return meta, out
if __name__ == '__main__':
    meta, qs = parse(sys.argv[1])
    print(json.dumps(meta, ensure_ascii=False)); print(len(qs), 'img', sum(q['img'] for q in qs), 'bad', sum(1 for q in qs if q.get('bad')))
    for q in qs[:3] + [q for q in qs if q.get('bad') or q['img']][:6]: print(json.dumps(q, ensure_ascii=False)[:400])
