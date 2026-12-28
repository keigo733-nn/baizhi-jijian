# 解析技能檢定學科測試參考資料 PDF → 題目 JSON（含每題在 PDF 上的位置，給裁圖用）
import re, json, sys, os, warnings
warnings.filterwarnings('ignore')
import pymupdf as fitz
WIDE = '[一-鿿，。、；：？！「」『』（）《》〈〉【】]'      # 中文字和全形標點：換行時前後都是這些，中間不加空格
QRE = re.compile(r'^(\d{1,4})\s*[\.．]\s*[（(]\s*([1-9][\d\s]*)\s*[)）]\s*(.*)$')
HRE = re.compile(r'^(\d{5})\s+(.+?)\s+(甲級|乙級|丙級|單一級|單一|不分級)\s+工作項目\s*(\d+)\s*[：:]\s*(.+)$')
OPT = re.compile(r'[①②③④⑤⑥]')
PUA = re.compile(r'[-]')
NOFIG = re.compile(r'[下左右附]圖(所示|者|之|中|為|是|，|符號)|如圖(所示|，)')
FIGWORD = re.compile(r'如圖|下圖|附圖|如下圖|右圖|左圖|上圖|如表|下表|圖\s*[(（]?[一二三四1-9]')
TOP, BOT = 40, 30          # 頁首、頁尾留白（不算題目內容）
SUP = re.compile(r"[0-9A-Za-z+\-−=().,/'′″*°α-ωΑ-Ω~〜×%:#△]")
SMALL = {'┼': '+', '─': '−', '╴': '−', '—': '−', '–': '−', '－': '−', '¯': '−', '∘': '°', '。': '°', '’': "'", '²': '2', '³': '3'}
def small(c):
    """上下標裡的字：全形換成半形、各種橫線統一；不會放在上下標的字（中文、①②、逗號頓號）回傳空的，當一般的字"""
    c = SMALL.get(c, c)
    if '！' <= c <= '～' and c not in '，；？！': c = chr(ord(c) - 0xFEE0)
    return c if SUP.fullmatch(c) else ''
def pieces(spans, near=None):
    """一行字 → [x0, x1, 字]；小一號的字分成上標（次方）和下標，記成 ^{…} 和 _{…}，網頁再畫成真的上下標。
       看基線：比旁邊的正常字高就是上標，低就是下標（實測只有這兩群：高 2.8、低 4.8）。near＝(基線, 字級)：整行都是小字時，拿同一排的正常字來比"""
    real = [s for s in spans if s['text'].strip()]
    if not real: return []
    big = max(s['size'] for s in real); ref = next(s for s in real if s['size'] > big * .9); base = ref['chars'][-1]['origin'][1]; out = []
    if near and big < near[1] * .8: base, big = near
    for s in spans:
        if s['size'] >= big * .8:
            if s['size'] > big * .9 and s['text'].strip(): base = s['chars'][-1]['origin'][1]
            out += [[c['bbox'][0], c['bbox'][2], c['c']] for c in s['chars']]; continue
        g = None
        for c in s['chars']:
            if not c['c'].strip(): continue
            k = small(c['c']); m = '^{' if base > c['origin'][1] else '_{'
            if not k: g = None; out.append([c['bbox'][0], c['bbox'][2], c['c']])
            elif g and g[2].startswith(m): g[1] = c['bbox'][2]; g[2] = g[2][:-1] + k + '}'
            else: g = [c['bbox'][0], c['bbox'][2], m + k + '}']; out.append(g)
    return out
def tidy(t):
    t = t.replace('Ƃ', '')                                # 官方原檔裡看不見的控制碼（0x81），解析出來會變成這個字，有 3 題
    t = re.sub(r'\s+([\^_]\{)', r'\1', t)
    t = re.sub(r'(\^\{[^}]*)\}\s*\^\{', r'\1', t); return re.sub(r'(_\{[^}]*)\}\s*_\{', r'\1', t)
line_text = lambda spans: tidy(''.join(p[2] for p in pieces(spans))).strip()
plain = lambda t: re.sub(r'[\^_]\{([^}]*)\}', r'\1', t)      # 拿掉上下標記號，只留字
def lines_of(doc):
    """每頁的文字行與圖形，依閱讀順序排好：(頁, y0, x0, 種類, 文字, bbox)"""
    out = []
    for pn, page in enumerate(doc):
        H = page.rect.height; tx, pc = [], []
        ok = lambda r: r[1] > TOP and r[3] < H - BOT
        for b in page.get_text('rawdict')['blocks']:
            bb = b['bbox']
            if b['type'] == 1:
                w, h = bb[2] - bb[0], bb[3] - bb[1]           # TINY：夾在字裡的小圖（根號、分數、接點符號），也有很細的（線型的題目）
                if ok(bb) and w > .5 and h > .5 and max(w, h) > 2: pc.append(('IMG' if w > 15 and h > 8 else 'TINY', tuple(bb)))
                continue
            for l in b['lines']:
                for sp in l['spans']: sp['text'] = ''.join(c['c'] for c in sp['chars'])
                t = line_text(l['spans'])
                if t: tx.append((pn, l['bbox'][1], l['bbox'][0], 'T', t, tuple(l['bbox']) + (l['spans'], bool(re.search(r'\s$', l['spans'][-1]['text'])))))
        try: rects = page.cluster_drawings()          # 線條畫的圖（電路圖等）：把相鄰的線段合成一塊
        except Exception: rects = [d['rect'] for d in page.get_drawings()]
        for r in rects:
            if r.width > 30 and r.height > 18 and ok((r.x0, r.y0, r.x1, r.y1)): pc.append(('IMG', (r.x0, r.y0, r.x1, r.y1)))
        # 同一排的字、圖，上緣常差一點點（帶上下標的那段會高 2.2），要先對齊再由左排到右，不然會被排到前一題去。實測同一排最多差 2.8，不同排至少差 8
        row = []; tx.sort(key=lambda t: t[1])
        for t in tx:
            if not row or t[1] - row[-1] > 4: row.append(t[1])
            out.append((pn, row[-1]) + t[2:])
        for k, bb in pc:
            y = min(row, key=lambda v: abs(v - bb[1]), default=bb[1])
            out.append((pn, y if abs(bb[1] - y) < 4 else bb[1], bb[0], k, '', bb))
    out.sort(key=lambda x: x[:3])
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
# ---------- 題目後半句：原題寫成「題幹 ①甲 ②乙 ③丙 ④丁 後半句。」 ----------
CJK = '[\u4e00-\u9fff]'
GAP = re.compile(CJK + '[)）」]? (?=' + CJK + ')')
NUM = re.compile(r"^[約±+\-－]?[\d０-９.,，/／~～〜∼\-－–:：×xX*()（）]*\d[\d０-９.,/~～〜∼\-－–:：×]*\s?[A-Za-zμΩ°℃℉％%㎜㎝㎞㎏㎡㏄㎎㎖㏑/／²³·‧.\"'′″()（）0-9]*$")
LET = re.compile(r'^[A-Za-zΑ-ω]{1,4}\d?$')
CNUM = re.compile(r'^[一二三四五六七八九十百千萬半兩○零]+$')
PURE = re.compile(r'[約±+\-－−]?[\d０-９.,/／~～〜∼\-－–−:：×xX*()（）^{} ]*[\d０-９)）}]')
LAT = re.compile(r"[A-Za-z][A-Za-z0-9 .\-/_()&+']{0,30}")
RANGE = re.compile(r'以上|以下|以內|[~～〜∼]|\d\s?[-－–]\s?\d')
PIC = re.compile(r'⟦(\d+)⟧')
def kind(t):
    t = PIC.sub('', plain(t)).replace('−', '-').strip() or t.strip()
    return 'p' if re.fullmatch(r'(⟦\d+⟧\s?)+', t) else 'n' if NUM.match(t) else 'l' if LET.match(t) else 'c' if CNUM.match(t) else 'x'
def split_tail(o, force=False, stem=''):
    """黏在最後一個選項的後半句 → (選項, 後半句)；判斷不出來回傳 None。force：題幹是空的，一定有後半句"""
    if len(o) < 3: return None
    a, z = o[:-1], o[-1].strip(); m = GAP.search(z)
    if force:
        m = re.match(r'^(.+?)\s+(?=[，。、；]|' + CJK + ')[，。、；\\s]*(.+)$', z); return (m.group(1).strip(), m.group(2).strip()) if m else None
    c = re.match(r'^(.*?[^\s，；]) (，.{2,}|；(?:其|同時).{2,})$', z)
    if c and not any(re.search(r'\s[，；]', t) or c.group(2)[1:] in t for t in a): return c.group(1), c.group(2)      # 「甲 ②乙 ③丙 ④丁 ，因此……」
    c = all(PURE.fullmatch(t) for t in a) and not PURE.fullmatch(z) and re.fullmatch('(' + PURE.pattern + r')\s*([^\d\s].*)', z)
    if c:                                                    # 單位只寫在最後一個：「10 ②15 ③20 ④25 mm 以上」
        h, t = c.group(1), c.group(2); same = len({bool(RANGE.search(plain(x))) for x in a + [h]}) == 1
        num = len(t) < 10 and re.search(r'\d', re.sub(r'[\^_]\{[^}]*\}|⟦\d+⟧', '', t))
        if not all(x in stem for x in a + [h]) and not num and not re.match(r'[或與及和至到、,，)）]|(以上|以下)?皆', t) and (same or not re.search(r'以上|以下|以內|左右', t)) and not re.match(r'⟦\d+⟧$|[：:]|[/／](?!hr|min|s|秒|分|時|日)', t): return h, t
    c = all(LAT.fullmatch(t) for t in a) and re.fullmatch('(' + LAT.pattern + ') (' + CJK + '.*)', z)
    if c and not re.match(r'[或與及和至到各指碟]|轉換器|功率電晶體', c.group(2)) and not (len(c.group(1)) < 2 and c.group(2) == '型'): return c.group(1), c.group(2)      # 「E4303 ②E4311 ③E4313 ④E4916 電銲條」
    if m and not any(GAP.search(t) for t in a): h, t = z[:m.end() - 1].strip(), z[m.end():].strip()
    else:
        k = {kind(x) for x in a}
        for m in re.finditer(' (?=' + CJK + ')', z):          # 「10 ㎝ ②15 ㎝ ③20 ㎝ 以上之間隔」
            h, t = z[:m.start()].strip(), z[m.end():].strip()
            if len(h) <= 24 and kind(h) != 'x' and k == {kind(h)} and not re.match('[或與及和至到]', t): break
        else: return None
    if not h or not t: return None
    if re.fullmatch(r'(以上|以下|以內|左右|以外)', t) and any(RANGE.search(plain(x)) for x in a + [h]): return None   # 「130 以上」本身就是選項
    if len(h) > max(len(x) for x in a) * 2.2 + 6: return None                                                    # 最後一個選項本來就是一整句
    return h, t
def unquote(t):
    """官方有些題目是從 CSV 匯出的，引號沒還原：「"建築圖面中，""GL""係代表"」→「建築圖面中，"GL"係代表」"""
    return re.sub(r'^"|(?<!")"$', '', t).replace('""', '"') if '""' in t and t[0] == '"' else re.sub(r'""([^"]+)""', r'"\1"', t)
def options(raw):
    """題目整段文字 → (題幹, 選項, 編號順不順)。官方有些題目編號重複打（④④、整組打兩次），或題目裡本來就有「圖①」「以①、②、③表示」"""
    raw = re.sub(r'([（(]\s*圖\s*)([①②③④⑤⑥])(?=\s*[)）])', lambda m: m.group(1) + chr(ord(m.group(2)) - 0x2460 + 0xE100), raw)      # 「（圖①）」不是選項，先換掉
    raw = re.sub(r'([①②③④⑤⑥])\s*(?=\1)', '', raw); back = lambda t: re.sub('[\ue100-\ue105]', lambda m: chr(ord(m.group(0)) - 0xE100 + 0x2460), t)
    ms = list(OPT.finditer(raw)); seq = [m.group(0) for m in ms]; clean = lambda t: back(t).strip().rstrip('。').strip()
    if seq != list('①②③④⑤⑥'[:len(seq)]):
        for i in reversed([k for k, c in enumerate(seq) if c == '①']):                                        # 從最後一組完整的 ①②③④ 找起
            cut = [ms[i]]
            for m in ms[i + 1:]:
                if m.group(0) == '①②③④⑤⑥'[len(cut)]: cut.append(m)
                if len(cut) == 4: break
            if len(cut) < 4: continue
            o = [clean(raw[a.end():b]) for a, b in zip(cut, [m.start() for m in cut[1:]] + [len(raw)])]
            if all(re.search(r'\w|⟦', x) for x in o) and len(set(o)) == 4: return back(OPT.split(raw[:cut[0].start()])[0]).strip(), o, True
    parts = OPT.split(raw); return back(parts[0]).strip(), [clean(p) for p in parts[1:]], seq == list('①②③④⑤⑥'[:len(seq)])
def split_note(o):
    """最後一個選項的句號後面還有字：多半是整題的附註（「（sin2°＝0.0349）」「式中 Q＝流量」），要跟著題目走 → (選項, 附註)。選項本身就是兩句話的不算"""
    if len(o) < 2 or any(re.search(r'\s。\s*\S|。\s*[（(]', t) for t in o[:-1]): return None
    m = re.match(r'^(.*?\S)\s+。+\s*([^\s。].*)$', o[-1]) or re.match(r'^([^。]*[^\s。])\s*。+\s*([（(\[［〔【][^。]*[)）\]］〕】]\s*。?)$', o[-1])
    if not m and not any('註' in t for t in o[:-1]): m = re.match(r'^(.*?\S)\s*([（(\[［]\s*註.*)$', o[-1])
    if not m and not any('式中' in t for t in o[:-1]): m = re.match(r'^(.*?[^\s，])\s*，?\s*(式中.*)$', o[-1])
    if not m: return None
    n = re.sub(r'\s*。\s*$', '', m.group(2))
    if n == '.': return m.group(1), ''
    if re.match(r'[（(\[［〔【]', n): return m.group(1), n
    if not re.search(r'^以上|[=＝←＜（(⟦"”：]', n): return None
    return m.group(1), n if re.search(r'^以上|⟦|[;＜←]', n) else f'（{n}）'
BLANK = '＿＿＿'
DEL = re.compile(r'[(（]?\s*本題(已)?刪題\s*[)）]?|[(（]\s*刪題\s*[)）]')
HOLE = re.compile(r'「\s*」|“\s*”|"\s*"|『\s*』')       # 引號裡是空的：原本是一個符號圖
FORCE_WHOLE = {('081042A10', 5, 66)}                       # 「±」是用「＋」加底線畫的，直接看原題
def parse(path):
    doc = fitz.open(path)
    items, cur, item, meta, hdr, sp0 = [], None, None, {}, None, False
    def close():
        nonlocal item
        if item: items.append(item); item = None
    for pn, y, x, kd, t, bb in lines_of(doc):
        spans, tsp = (bb[4], bb[5]) if len(bb) > 4 else (None, False); bb = bb[:4]
        if kd in ('IMG', 'TINY'):
            if item:
                item['boxes'].append((pn,) + bb); item['pics'].append((pn,) + bb)
                if kd == 'IMG': item['img'] = True; item['figs'].append((pn,) + bb)
                else: item['tiny'] = True
            continue
        m = HRE.match(plain(t))
        if m:
            close(); cur = {'code': m.group(1), 'name': m.group(2), 'lv': m.group(3), 'wi': int(m.group(4)), 'wn': m.group(5).strip()}; hdr = (pn, y); continue
        if not item and re.match(r'^(檔案名稱|版次編號|公告日期|自 ?\d+ ?年)', t):
            k = t.split(':')[0].strip() if ':' in t else 'apply'
            meta[k] = t.split(':', 1)[-1].strip(); continue
        t = re.sub(r'\s*Page \d+ of \d+\s*', ' ', t).strip()
        if not t or re.fullmatch(r'第\s*\d+\s*頁(\s*[，,]?\s*共\s*\d+\s*頁)?|\d+\s*/\s*\d+', t): continue
        m = QRE.match(t)
        if hdr and not m and not item and pn == hdr[0] and y - hdr[1] < 40 and len(t) < 40:      # 工作項目名稱太長、換到下一行
            cur['wn'] += t.strip(); hdr = (pn, y); continue
        hdr = None
        if m and cur:
            close(); item = {'no': int(m.group(1)), 'ans': re.sub(r'\s', '', m.group(2)), 'raw': m.group(3), 'wi': cur['wi'], 'wn': cur['wn'], 'code': cur['code'],
                             'img': False, 'tiny': False, 'figs': [], 'pics': [], 'rows': [(pn, bb, spans)], 'boxes': [(pn,) + bb], 'mask': (pn,) + answer_box(spans, bb)}; sp0 = tsp; continue
        if item:
            item['boxes'].append((pn,) + bb); item['rows'].append((pn, bb, spans))
            glue = not sp0 and re.search(WIDE + '$', item['raw']) and re.match(WIDE, t)
            item['raw'] += ('' if glue else ' ') + t; sp0 = tsp
    close()
    out = []; bid = os.path.basename(path)[:-4]
    for it in items:
        sz = [max((s['size'] for s in r[2] if s['text'].strip()), default=0) for r in it['rows']]
        if min(sz) < max(sz) * .8: it['raw'] = text_of(rows_of(it), [], [])      # 上下標自己獨立成一行：順序會亂，改成照位置排
        raw = re.sub(r'\s+', ' ', it.pop('raw')).strip()
        raw = tidy(re.sub(r'[＜<]su([bp])[＞>](.*?)[＜<]/su[bp][＞>]', lambda m: ('_{' if m.group(1) == 'b' else '^{') + m.group(2) + '}', raw))      # 官方原檔直接打出 <sub> 的
        it['del'] = bool(DEL.search(raw))
        stem, opts, tidy_marks = options(re.sub(r'\s*[\ue000-\uf8ff]+$', '', raw))
        if opts: opts[-1] = re.sub(r'\s*。\s*$', '', re.sub(r'\s*出處\s*[：:].*$', '', opts[-1])).strip()      # 有一題把含答案的出處印在最後面
        stem = unquote(stem)
        it['fp'] = fingerprint(stem, opts, it['ans'])
        bad = []
        if len(opts) < 2: bad.append('opts')
        if not tidy_marks: bad.append('order')
        if any(int(c) > len(opts) for c in it['ans'] if c.isdigit()): bad.append('ans')
        if PUA.search(stem + '|'.join(opts)): bad.append('glyph')
        if NOFIG.search(stem) and not it['pics']: it['nofig'] = True                # 題目說有圖，但官方的檔案裡就是沒有
        if FIGWORD.search(stem) and it['pics'] and not it['img']: bad.append('fig?')
        if any(o == '' for o in opts): bad.append('emptyopt')
        if it['tiny']: bad.append('tiny')
        if len(set(opts)) < len(opts): bad.append('dup')
        if it['pics'] and HOLE.search(stem + '|'.join(opts)): bad.append('hole')
        if (bid, it['wi'], it['no']) in FORCE_WHOLE: bad.append('force')
        soft = {'emptyopt', 'dup', 'hole', 'tiny', 'fig?', 'nostem'}
        if it['pics'] and set(bad) <= soft:
            z = place(it)
            if z and (bad or z[2]): stem, opts, it['inl'], it['figs'] = z; it['img'] = bool(it['figs']); bad = []
        if not bad:
            r = split_note(opts)
            if r: opts[-1], note = r
            else: note = ''
            r = split_tail(opts, not stem, stem)
            if r and r[0] not in opts[:-1]: opts[-1], tail = r; stem = (stem + ' ' + BLANK + ' ' + tail).strip()
            elif not stem: bad.append('nostem')
            if note: stem += ' ' + note
        it.pop('rows'); it.pop('pics')                    # 用完就丟，省記憶體
        it.update(q=stem, o=opts, multi=len(it['ans']) > 1, nopt=4)
        if bad: it['bad'] = bad
        out.append(it)
    return meta, out
def rows_of(it):
    """看起來同一排的字併成一排（照位置，不照 PDF 裡的先後），去掉題號和答案"""
    rows = []; size = lambda sp: max((s['size'] for s in sp if s['text'].strip()), default=0); mx = max(size(r[2]) for r in it['rows'])
    for tiny in (False, True):                           # 先排正常的字，再把獨立成行的上下標放進去
        for pn, bb, spans in it['rows']:
            z = size(spans)
            if not z or (z < mx * .8) != tiny: continue
            cy = (bb[1] + bb[3]) / 2; r = next((r for r in rows if r['pn'] == pn and abs(r['cy'] - cy) < (8 if tiny else 5)), None)
            ps = pieces(spans, (r['base'], r['size']) if r and tiny else None)
            if r: r['ps'] += ps
            else: rows.append({'pn': pn, 'cy': cy, 'ps': ps, 'size': z, 'base': next(s for s in spans if s['size'] == z and s['text'].strip())['chars'][-1]['origin'][1]})
    rows[0]['ps'] = [p for p in rows[0]['ps'] if p[0] >= it['mask'][3] - 2.5]
    return rows
def text_of(rows, inl, figs):
    """把一排一排的字接起來；自己一排的圖，前一個選項是空的就放進選項，不然就是附圖"""
    raw = ''
    for r in sorted(rows, key=lambda r: (r['pn'], r['cy'], r.get('x', 0))):
        if 'lone' in r:
            if OPT.search(raw) and not OPT.split(raw)[-1].strip(): inl.append(r['lone'] + (None,)); raw += f' ⟦{len(inl) - 1}⟧'
            else: figs.append(r['lone'])
            continue
        t = ''; last = None
        for x0, x1, c in sorted([(p[0], p[1], p[2]) for p in r['ps']] + r.get('add', []), key=lambda p: (p[0] + p[1]) / 2):
            if last is not None and x0 - last > 5 and c.strip() and not t.endswith(' ') and not c.startswith('⟦') and not t.endswith('⟧'): t += ' '
            t += c; last = x1
        t = tidy(t).strip()
        raw += ('' if re.search(WIDE + '$|⟧$', raw) and re.match(WIDE + '|⟦', t) else ' ') + t
    return tidy(re.sub(r'\s+', ' ', raw).strip())
def place(it):
    """把圖放回題目、選項裡原本的位置：⟦0⟧、⟦1⟧…；只要有一張圖放不準，就回傳 None（改看整題截圖）。
       回傳 (題幹, 選項, 放進文字裡的圖 [頁, x0, y0, x1, y1, 底部比基線高幾個字級], 當成附圖的圖)"""
    rows = rows_of(it); inl, figs, lone = [], [], []
    for pc in it['pics']:
        pn, x0, y0, x1, y1 = pc; mid = (y0 + y1) / 2; near = 3 if y1 - y0 > 4 else 7      # 線型的題目：一條細線
        c = [r for r in rows if r['pn'] == pn and y0 - near <= r['cy'] <= y1 + near and not any(p[2].strip() and x0 + 1.5 < (p[0] + p[1]) / 2 < x1 - 1.5 for p in r['ps'])]
        if not c: lone.append(pc); continue
        if len(c) > 1:
            if y1 - y0 <= 22: c = [min(c, key=lambda r: abs(r['cy'] - mid))]
            else: return None                            # 一張大圖旁邊有好幾排字：不確定屬於哪一排
        inl.append(pc + (round((c[0]['base'] - y1) / c[0]['size'], 2),)); c[0].setdefault('add', []).append((x0, x1, f'⟦{len(inl) - 1}⟧'))
    rows += [{'pn': pc[0], 'cy': (pc[2] + pc[4]) / 2, 'ps': [], 'lone': pc, 'x': pc[1]} for pc in lone]
    raw = text_of(rows, inl, figs)
    stem, o, tidy_marks = options(raw)
    if len(o) < 2 or not tidy_marks: return None
    stem = unquote(stem)
    # 大圖排在題目最前、最後，或排在最後一個選項後面：是整題的附圖，不是文字裡的符號
    big = lambda n: inl[n][4] - inl[n][2] > 22
    def pull(t, pat):
        m = re.search(pat, t)
        if not m: return t
        ids = [int(n) for n in PIC.findall(m.group(0))]
        if not all(big(n) for n in ids): return t
        moved.extend(ids); return (t[:m.start()] + ' ' + t[m.end():]).strip()
    moved = []
    stem = pull(pull(stem, r'^(⟦\d+⟧\s*)+'), r'(\s*⟦\d+⟧)+$')
    o[-1] = pull(o[-1], r'\s*。\s*(⟦\d+⟧\s*)+$')
    r = split_note(o)
    if r and PIC.search(r[1]): o[-1] = r[0]; stem += ' ' + r[1]                      # 附註裡有圖：「(A)圖 (B)圖」
    if not any(PIC.search(x) for x in o[:-1]) and not re.fullmatch(r'(⟦\d+⟧\s*)+', o[-1]): o[-1] = pull(o[-1], r'(\s*⟦\d+⟧)+$')
    o[-1] = re.sub(r'\s*。\s*$', '', o[-1]).strip()
    if moved:
        figs += [inl[n][:5] for n in moved]; keep = [n for n in range(len(inl)) if n not in moved]
        new = {n: i for i, n in enumerate(keep)}; f = lambda t: PIC.sub(lambda m: f'⟦{new[int(m.group(1))]}⟧', t)
        stem = f(stem); o = [f(x) for x in o]; inl = [inl[n] for n in keep]; raw = stem + ''.join(o)
    stem = re.sub(r'^[\s，、。；]+', '', stem)              # 圖拿走之後，開頭只剩標點
    if any(not x for x in o) or any(int(c) > len(o) for c in it['ans'] if c.isdigit()): return None
    if len(set(o)) < len(o): return None
    if sorted(int(n) for n in PIC.findall(raw)) != list(range(len(inl))): return None
    if FIGWORD.search(stem) and not figs and not PIC.search(stem) and not all(PIC.search(x) for x in o): return None    # 題目說「如圖」，卻沒有圖
    return stem, o, inl, figs
def fingerprint(stem, opts, ans):
    """題目內容的指紋：題庫換版時，用它認出「同一題」，把考生的紀錄搬過去。只看字（標點、空白、全形半形、上下標不算），正確答案不一樣就算不同題"""
    import hashlib, unicodedata
    n = lambda t: re.sub(r'[\W_]', '', unicodedata.normalize('NFKC', plain(DEL.sub('', t)))).lower()
    if any(not o for o in opts): ans_ = ans                # 選項是圖：改記第幾個
    else: ans_ = ''
    right = ans_ + '/'.join(sorted(n(opts[int(c) - 1]) for c in ans if c.isdigit() and int(c) <= len(opts)))
    return hashlib.sha1((n(stem) + '|' + '|'.join(sorted(n(o) for o in opts)) + '#' + right).encode()).hexdigest()[:10]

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
        if whole:                                             # 整題：從題目文字開始裁（題號、答案那一欄不要），右邊拉到版面邊界
            mp, mx0, my0, mx1, my1 = it['mask']
            rest = [b[1] for b in it['boxes'][1:] if b[0] == pn and b[3] - b[1] > 6]
            x0 = min([mx1 + 1] + rest) if pn == mp else (min(rest) if rest else x0)
            x1 = max(x1, W - 60)
        pad = 4
        r = fitz.Rect(max(0, x0 - pad), max(TOP - 6, y0 - pad), min(W, x1 + pad), min(H - BOT + 6, y1 + pad))
        if r.width > 8 and r.height > 8: out.append((pn, r))
    return out
def crop(doc, it, whole, zoom=2.0):
    """裁出附圖或整題截圖；回傳 PIL 圖的清單（每頁一張）"""
    from PIL import Image, ImageDraw
    out = []
    for pn, r in regions(doc, it, whole):
        z = zoom if whole else max(zoom, min(4.0, 260 / max(1, r.width)))   # 小圖放大一點才看得清楚
        pix = doc[pn].get_pixmap(matrix=fitz.Matrix(z, z), clip=r, alpha=False)
        im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        if not whole:                                      # 附圖外圍的留白塗白，免得帶到旁邊半個字
            fb = [b for b in it['figs'] if b[0] == pn]; d = ImageDraw.Draw(im)
            fx0, fy0, fx1, fy1 = ((min(b[1] for b in fb) - r.x0 - .6) * z, (min(b[2] for b in fb) - r.y0 - .6) * z, (max(b[3] for b in fb) - r.x0 + .6) * z, (max(b[4] for b in fb) - r.y0 + .6) * z)
            for box in ((0, 0, im.width, fy0), (0, fy1, im.width, im.height), (0, 0, fx0, im.height), (fx1, 0, im.width, im.height)):
                if box[2] - box[0] >= 1 and box[3] - box[1] >= 1: d.rectangle(box, fill='white')
        mp, mx0, my0, mx1, my1 = it['mask']
        if whole and mp == pn:                             # 塗掉題號旁的答案
            ImageDraw.Draw(im).rectangle([(mx0 - r.x0) * z, (my0 - r.y0) * z, (mx1 - r.x0) * z, (my1 - r.y0) * z], fill='white')
        out.append(im)
    return out
def sprite(doc, it):
    """一題裡放在文字中的圖，拼成一張 webp；回傳 [總寬, 總高, (x, y, w, h, 原始寬度pt, 底部比基線高幾 % 字級), …]；999＝自己一排，沒有基線"""
    from PIL import Image, ImageChops
    import io
    ims = []
    for pn, x0, y0, x1, y1, va in it['inl']:
        z = 4 if y1 - y0 <= 22 else 2.6 if x1 - x0 <= 160 else 2
        r = fitz.Rect(x0 - .4, y0 - .4, x1 + .4, y1 + .4)
        pix = doc[pn].get_pixmap(matrix=fitz.Matrix(z, z), clip=r, alpha=False)
        im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        g = im.convert('L').histogram(); n = sum(g)
        if sum(g[80:200]) < n * .16:                       # 線條圖：把很淡的浮水印洗成白色（照片不動）
            m = ImageChops.darker(ImageChops.darker(*im.split()[:2]), im.split()[2]).point(lambda v: 255 if v > 205 else 0)
            im.paste((255, 255, 255), mask=m); g = im.convert('L').histogram(); k = 0; lo = 0
            while lo < 255 and k + g[lo] < 6: k += g[lo]; lo += 1
            if 90 < lo < 250: f = 215 / (255 - lo); im = im.point(lambda v: max(0, round(255 - (255 - v) * f)))      # 線條很淡的符號：加深
        ims.append((im, x1 - x0, 999 if va is None else round(va * 100)))
    W = max(i[0].width for i in ims); H = sum(i[0].height + 2 for i in ims) - 2; S = Image.new('RGB', (W, H), 'white'); y = 0; out = [W, H]
    for im, pt, va in ims: S.paste(im, (0, y)); out += [0, y, im.width, im.height, round(pt, 1), va]; y += im.height + 2
    a, b = io.BytesIO(), io.BytesIO(); S.convert('L').convert('RGB').save(a, 'WEBP', lossless=True, method=6) if not colored(S) else S.save(a, 'WEBP', lossless=True, method=6)
    S.save(b, 'WEBP', quality=78, method=6)
    return out, min(a.getvalue(), b.getvalue(), key=len)
def colored(im):
    from PIL import ImageChops
    r, g, b = im.split(); d = ImageChops.lighter(ImageChops.difference(r, g), ImageChops.difference(g, b)).histogram(); return sum(d[24:]) > 12
if __name__ == '__main__':
    meta, qs = parse(sys.argv[1])
    print(json.dumps(meta, ensure_ascii=False)); print(len(qs), 'img', sum(q['img'] for q in qs), 'bad', sum(1 for q in qs if q.get('bad')))
