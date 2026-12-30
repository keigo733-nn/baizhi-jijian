# 每個職類級別一頁靜態網頁（給 Google 找得到、老師可以直接貼連結）：j/<職類代號-級別>/index.html、j/<職類>/w<工作項目>/（報檢人次多的職類，整份題目與答案）、j/common/（共同科目的題目與答案）、j/index.html（總覽）、sitemap.xml
# 由 build.py 在題庫整理完後呼叫；配色和節日主題直接從 index.html 抓，兩邊才會一樣
import json, os, re, html, glob, shutil
PAGES_DATE = '2026-12-30'   # 這支程式改了頁面上的字，就把日期換成當天；網站地圖取它和題庫日期比較新的那個
SITE = 'https://keigo733-nn.github.io/baizhi-jijian/'
e = html.escape
def pretty(n):
    a, _, b = n.partition('─'); return f'{a}（{b}）' if b else n
def rich(t):
    t = e(t); t = re.sub(r'\^\{([^}]*)\}', r'<sup>\1</sup>', t); t = re.sub(r'_\{([^}]*)\}', r'<sub>\1</sub>', t)
    return t.replace('＿＿＿', '<span class="gap"></span>')
SHARE = {'90010': '食品安全衛生及營養', '90011': '資訊相關職類', '90012': '美容美髮安全衛生', '90001': '機工相關職類'}
PDF = 'https://owinform.wdasec.gov.tw/owInform/DLowFile/'      # 技檢中心放題庫 PDF 的地方，檔名＝題庫編號
# 報檢人次多的職類（考照通、升級吧 2 個網站引用的技檢中心 114、115 年統計），這幾個多做「題目與答案」頁，每個工作項目一頁
HOT = ['15100-4', '22200-2', '07602-3', '07700-3', '11800-3', '14900-3', '06100-4', '10000-3', '02800-3', '20600-3', '12600-2']
COMMON = [('90006', '職業安全衛生'), ('90007', '工作倫理與職業道德'), ('90008', '環境保護'), ('90009', '節能減碳'), ('90010', '食品安全衛生及營養'), ('90011', '資訊相關職類'), ('90012', '美容美髮安全衛生')]
# 全國檢定日程（116 年；出處：技能檢定報名網站「重要日程表」 https://skill.tcte.edu.tw/notice.php ，2026/12/30 核對）。每年簡章出來要換
YEAR, TERMS = 116, [('第 1 梯次', '1/4～1/13', '3/14（日）'), ('第 2 梯次', '4/26～5/6', '7/4（日）'), ('第 3 梯次', '8/27～9/7', '11/7（日）')]
def bid(b): return b[-3:]                                      # 151004A15 → A15（官方的版次）
def applyof(t):
    m = re.match(r'自0*(\d+)年0*(\d+)月0*(\d+)日起報檢者適用', t or ''); return f'{m[1]} 年 {m[2]} 月 {m[3]} 日起報檢適用' if m else (t or '')
def crumbs(L):
    """給搜尋引擎看的「你在哪一頁」：[(名稱, 網址)]"""
    return '<script type="application/ld+json">' + json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i, 'name': n, 'item': u} for i, (n, u) in enumerate(L, 1)]}, ensure_ascii=False) + '</script>'
def qa(D, b, w, banks, up):
    """一個工作項目的全部題目和答案；符號畫在題目中間的題目（i）和整題截圖的（w）放不進來，回傳有幾題"""
    out, skip = [], 0
    for q in D['q']:
        if q[1] != w: continue
        x = q[5] if len(q) > 5 else {}
        if x.get('i') or x.get('w') or '⟦' in q[3] + ''.join(q[4]): skip += 1; continue
        pic = ''.join(f'<img loading="lazy" src="{up}data/img/{b}/{f}?v={banks[b]["v"]}" alt="第 {q[0]} 題附圖">' for f in x.get('f', []))
        ops = ''.join(f'<li{" class=a" if str(i) in q[2] else ""}>{rich(o)}</li>' for i, o in enumerate(q[4], 1))
        out.append(f'<div class="q" id="q{q[0]}"><p>{q[0]}. {rich(q[3])}</p>{pic}<ol>{ops}</ol><small class="an">答案：{"、".join(q[2])}</small></div>')
    return ''.join(out), len(out), skip
def how(j, banks):
    """這一級怎麼考（跟網站模擬考的規則一致）"""
    hi = j['lv'] in ('甲級', '乙級') and j['multi'] > 0
    L = ['單選 60 題（每題 1 分）＋複選 20 題（每題 2 分，全對才給分）' if hi else '單選 80 題，每題 1.25 分', '考試時間 100 分鐘，60 分及格',
         '其中 16 題是共同科目：職業安全衛生、工作倫理與職業道德、環境保護、節能減碳，每科 4 題（所有職類都一樣）']
    for b in j['own']:
        p = banks[b]['pid']
        if p in SHARE and p != j['pid']: L.append(f"另外有 {(9 if hi else 12) if p == '90011' else 16} 題是「{SHARE[p]}」共用題")
    return L
def samples(own, data, k=8):
    """每個工作項目挑一題純文字的單選題當範例（固定挑法，題庫沒變就不會變）"""
    out = []; B = data[own[0]]; by = {}
    for q in B['q']:
        t = q[3] + ''.join(q[4])
        if len(q) == 5 and len(q[2]) == 1 and len(q[4]) == 4 and 10 <= len(q[3]) <= 90 and max(map(len, q[4])) <= 34 and '＿' not in t and '下列敘述' not in t: by.setdefault(q[1], []).append(q)
    r = 0
    while len(out) < k and any(by.values()):
        for w in sorted(by):
            if by[w] and len(out) < k: out.append((B['wi'].get(str(w), ''), by[w].pop(len(by[w]) // 3)))
        r += 1
        if r > 9: break
    return out
def head(title, desc, url, depth):
    up = '../' * depth
    return f'''<!DOCTYPE html>
<html lang="zh-Hant-TW"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{url}">
<meta property="og:site_name" content="白紙系列"><meta property="og:type" content="website"><meta property="og:locale" content="zh_TW"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}icon-512.png">
<meta name="theme-color" content="#2F6FA8"><link rel="icon" href="{up}icon-192.png"><link rel="apple-touch-icon" href="{up}icon-192.png"><link rel="stylesheet" href="{up}j/page.css"><script src="{up}j/page.js"></script></head><body>
<header class="top"><div class="in"><a class="brand" href="https://keigo733-nn.github.io/" target="_blank" rel="noopener" title="到白紙系列首頁（開新分頁）"><img src="{up}icon-192.png" width="28" height="28" alt="">白紙技檢 <small>by Yellow</small></a><nav class="nv"><a class="all" href="{up}">首頁</a><a class="all" href="{up}j/">全部職類</a></nav></div></header><main class="wrap">'''
FOOT = '''<p class="foot">題目與答案整理自勞動部勞動力發展署技能檢定中心公告的「學科測試參考資料」。技檢中心說明：學科參考資料僅供參考，不得做為測試試題或答案之依據。<br>白紙技檢是「<a href="https://keigo733-nn.github.io/">白紙系列</a>」的一員，免費、不用註冊。by <a href="https://www.youtube.com/@YellowDebug" rel="noopener">Yellow思考路徑</a></p></main>
<script>window.goatcounter={path:"白紙技檢・職類頁"}</script><script data-goatcounter="https://keigo733.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script></body></html>
'''
FOOT2 = FOOT.replace('白紙技檢・職類頁', '白紙技檢・題目與答案')
def main(OUT, ROOT):
    I = json.load(open(os.path.join(OUT, 'index.json'), encoding='utf-8')); banks = I['banks']; J = os.path.join(ROOT, 'j')
    data = {}
    def B(b):
        if b not in data: data[b] = json.load(open(os.path.join(OUT, 'b', b + '.json'), encoding='utf-8'))
        return data[b]
    src = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    skins = '\n'.join(re.findall(r'^:root\[data-skin="\w+"\]\{[^\n]*\}$', src, re.M)); base = re.search(r':root\{.*?\n\}', src, re.S).group(0)
    js = re.search(r'<script>\s*(/\* 白紙系列節日主題.*?)</script>', src, re.S).group(1)
    w = lambda p, t: (os.makedirs(os.path.dirname(p), exist_ok=True), open(p, 'w', encoding='utf-8').write(t))
    w(os.path.join(J, 'page.js'), js)
    w(os.path.join(J, 'page.css'), base + '\n' + skins + '''
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg-img,none) no-repeat,var(--paper);color:var(--ink);font:16px/1.75 var(--sans)}
a{color:var(--blue)}.wrap{max-width:760px;margin:0 auto;padding:0 16px 40px}
header.top{border-bottom:1px solid var(--line)}header.top .in{max-width:760px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px}
.brand{font:800 1.15rem var(--serif);text-decoration:none;color:var(--ink);display:flex;align-items:center;gap:8px}.brand img{border-radius:7px}.brand small{font:500 .72rem var(--sans);color:var(--sub)}
.nv{display:flex;gap:16px;white-space:nowrap}.all{padding:8px 0}h1{font:800 1.6rem/1.4 var(--serif);margin:22px 0 6px}h2{font:700 1.1rem/1.4 var(--sans);margin:0 0 8px}
.lead{margin:0 0 14px;color:var(--sub)}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:14px 0}
.go{display:block;text-align:center;background:var(--blue);color:var(--on-accent);font-weight:700;font-size:1.1rem;text-decoration:none;border-radius:999px;padding:14px;margin:12px 0 6px}
.note{color:var(--sub);font-size:.88rem;margin:4px 0 0}ul.p{margin:0;padding-left:1.2em}ul.w{list-style:none;margin:0;padding:0}ul.w li{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid var(--line)}ul.w li:first-child{border-top:0}ul.w span:last-child{color:var(--sub);white-space:nowrap}
.q{border-top:1px solid var(--line);padding:12px 0}.q:first-of-type{border-top:0}.q p{margin:0 0 6px;font-weight:600}.q small{color:var(--sub)}.q ol{margin:0 0 6px;padding-left:1.6em}.q summary{color:var(--blue);cursor:pointer;padding:4px 0}
.lv{display:flex;flex-wrap:wrap;gap:8px}.lv a{border:1px solid var(--blue);border-radius:999px;padding:6px 14px;text-decoration:none;font-weight:600;background:var(--card)}
.gap{display:inline-block;width:3.2em;border-bottom:1.5px solid var(--sub);margin:0 .25em}sup,sub{font-size:.72em;line-height:0}.foot{color:var(--sub);font-size:.84rem;margin-top:26px}
.q img{display:block;max-width:100%;background:#fff;border-radius:6px;margin:0 0 8px}.q li.a{font-weight:700;color:var(--ok)}.hide{display:flex;align-items:center;gap:8px;padding:6px 0;cursor:pointer}.hide input{width:20px;height:20px}
body:has(#cv:checked) .q li.a{font-weight:400;color:inherit}body:has(#cv:checked) .an{visibility:hidden}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px 8px 8px 0;border-top:1px solid var(--line);vertical-align:top}tr:first-child th{border-top:0}th{font-weight:600;color:var(--sub);font-size:.88rem}
.faq h3{font:700 1rem/1.5 var(--sans);margin:14px 0 2px}.faq p{margin:0}
''')
    own_day = set(re.findall(r"'([\d-]+)'", re.search(r'const OWN_DAY = \[(.*?)\]', src).group(1)))   # 學科不在全國統一考試日的職類
    alias = re.findall(r"([^\s,{:]+): '([^']+)'", re.search(r'const ALIAS = Object\.entries\(\{(.*?)\n\}\)', src, re.S).group(1))
    cbank = {p: next(b for b in banks if banks[b]['pid'] == p) for p, _ in COMMON}
    ids = set(); by = {}; extra = []
    for j in I['jobs']: by.setdefault(j['pid'], []).append(j)
    for j in I['jobs']:
        n, lv = pretty(j['name']), j['lv']; ids.add(j['id']); url = f"{SITE}j/{j['id']}/"
        cn = sum(banks[b]['n'] for b in j['com'])
        rows = []
        for b in j['own']:
            D = B(b); c = {}; mine = banks[b]['pid'] == j['pid']
            for q in D['q']: c[q[1]] = c.get(q[1], 0) + 1
            pre = '' if mine else '共用・'
            rows += [(pre + D['wi'].get(str(k), ''), c[k], f'w{k}/' if mine and j['id'] in HOT else f'../common/{banks[b]["pid"]}/' if banks[b]['pid'] in cbank else '') for k in sorted(c)]
        ks = [k for k, _ in alias if k in j['name']]; aka = [a for k, v in alias if k in ks and not any(k != x and k in x for x in ks) for a in v.split()]
        main = next((b for b in j['own'] if banks[b]['pid'] == j['pid']), j['own'][0])
        pdfs = ''.join(f'<li><span><a href="{PDF}{b}.pdf" rel="noopener">{e(pretty(banks[b]["name"]).replace("（共用工作項目）", ""))}</a></span><span>{bid(b)}・{re.sub(r" 年 (.*) 月 (.*) 日起報檢適用", r"/\1/\2 起適用", applyof(banks[b]["apply"]))}</span></li>' for b in j['own'] + j['com'])
        day = f'這個職類的學科和術科同一天考，日期由辦理單位另外通知，不在全國統一的學科考試日。報名日期和其他職類一樣。' if j['id'] in own_day else ''
        when = f'<table><tr><th>{YEAR} 年</th><th>報名</th><th>學科考試</th></tr>' + ''.join(f'<tr><td>{a}</td><td>{s}</td><td>{"另外通知" if day else t}</td></tr>' for a, s, t in TERMS) + '</table>'
        hi = j['lv'] in ('甲級', '乙級') and j['multi'] > 0; nm = f'{n}{lv}'
        faq = [(f'{nm}學科題庫有幾題？', f'專業科目 {j["n"]:,} 題，加上每個職類都要考的共同科目 {cn} 題，總共 {j["n"] + cn:,} 題。官方標明刪除的題目沒有算進來。'),
               (f'{nm}學科考幾題，幾分及格？', '單選 60 題、複選 20 題，' if hi else '單選 80 題，' ), 
               (f'這是 {YEAR} 年最新版的題庫嗎？', f'是。專業科目用的是 {bid(main)} 版（{applyof(banks[main]["apply"])}），到 {I["updated"].replace("-", "/")} 為止是技檢中心公告的最新版。每季會再核對一次，有換版就跟著更新。'),
               (f'{nm}什麼時候報名？', f'{YEAR} 年全國檢定有三個梯次，最近的報名和考試日期在上面的表。不是每個職類每一梯都辦，報名前先到<a href="https://skill.tcte.edu.tw/skill_query.php" rel="noopener">技能檢定報名網站</a>查。部分職類也可以報「即測即評及發證」，場次由各辦理單位安排。')]
        faq[1] = (faq[1][0], faq[1][1] + '考 100 分鐘，滿分 100 分，60 分及格。其中 16 題出自共同科目。')
        S = ''.join(f'<div class="q"><small>{e(wn)}</small><p>{i}. {rich(q[3])}</p><ol>{"".join("<li>" + rich(o) + "</li>" for o in q[4])}</ol><details><summary>看答案</summary>（{e(q[2])}）{rich(q[4][int(q[2]) - 1])}</details></div>' for i, (wn, q) in enumerate(samples([b for b in j['own'] if banks[b]['pid'] == j['pid']] or j['own'], {b: B(b) for b in j['own']}), 1))
        sib = ''.join(f'<a href="../{x["id"]}/">{e(pretty(x["name"]))}{e(x["lv"])}</a>' for x in by[j['pid']] if x['id'] != j['id'])
        w(os.path.join(J, j['id'], 'index.html'), head(f'{n}{lv}學科題庫線上測驗（{j["n"]} 題）・免費刷題｜白紙技檢',
            f'{n}{lv}技術士技能檢定學科題庫 {j["n"]} 題，加共同科目 {cn} 題，線上刷題、模擬考都免費，不用註冊。選項每次重新排列，做錯的自動收進錯題本，模擬考 60 分及格。', url, 2) + f'''
<h1>{e(n)}{e(lv)} 學科題庫線上測驗</h1><p class="lead">專業科目 {j["n"]} 題＋共同科目 {cn} 題，照技能檢定中心公告的題庫整理，打開就能刷題。{f"<br>職類代號 {j['pid']}" + (f"。相關的說法：{e('、'.join(aka))}" if aka else "")}</p>
<a class="go" href="../../?j={j["id"]}">▶ 開始練習{e(n)}{e(lv)}</a><p class="note">免費、不用註冊。選項每次重新排列，做錯的自動收進錯題本。</p>
<div class="card"><h2>{e(lv)}學科怎麼考</h2><ul class="p">{"".join(f"<li>{e(t)}</li>" for t in how(j, banks))}</ul></div>
<div class="card"><h2>{YEAR} 年報名和考試日期</h2>{when}<p class="note">{day}不是每個職類每一梯都辦，以<a href="https://skill.tcte.edu.tw/notice.php" rel="noopener">技能檢定報名網站</a>的公告為準。</p></div>
<div class="card"><h2>題庫有哪些工作項目</h2><ul class="w">{"".join(f"<li><span>" + (f'<a href="{u}">{e(a)}</a>' if u else e(a)) + f"</span><span>{c} 題</span></li>" for a, c, u in rows)}</ul>{'<p class="note">點工作項目，可以看那一項的全部題目和答案。</p>' if any(u for _, _, u in rows) else ''}</div>
<div class="card"><h2>共同科目（每個職類都考）</h2><div class="lv">{"".join(f'<a href="../common/{p}/">{t}</a>' for p, t in COMMON[:4])}</div></div>
{f'<div class="card"><h2>題目長這樣</h2>{S}<a class="go" href="../../?j={j["id"]}">▶ 把 {j["n"] + cn:,} 題都練到對</a></div>' if S else ''}
<div class="card"><h2>官方題庫 PDF 和版本</h2><ul class="w">{pdfs}</ul><p class="note">連到技能檢定中心的原始檔案，要列印可以從這裡下載。</p></div>
<div class="card faq"><h2>常見問題</h2>{"".join(f"<h3>{e(a)}</h3><p>{b}</p>" for a, b in faq)}</div>
{f'<div class="card"><h2>同一職類的其他級別</h2><div class="lv">{sib}</div></div>' if sib else ''}
''' + crumbs([('白紙技檢', SITE), ('全部職類', SITE + 'j/'), (nm, url)]) + FOOT)
        if j['id'] not in HOT: continue
        D = B(main); ws = sorted({q[1] for q in D['q']})
        for i, k in enumerate(ws):                             # 題目與答案：每個工作項目一頁
            wn = D['wi'].get(str(k), ''); body, cnt, skip = qa(D, main, k, banks, '../../../'); u2 = f'{url}w{k}/'; extra.append(u2)
            nav = ''.join(f'<a href="../w{x}/"{" aria-current=page" if x == k else ""}>{e(D["wi"].get(str(x), ""))}</a>' for x in ws)
            w(os.path.join(J, j['id'], f'w{k}', 'index.html'), head(f'{nm}題庫與答案：{wn}（{cnt} 題）｜白紙技檢', f'{nm}學科題庫「{wn}」{"全部 " if not skip else ""}{cnt} 題，題目、選項和官方答案都在這一頁，可以遮住答案自己考，免費、不用註冊。{applyof(banks[main]["apply"])}。', u2, 3)
              + f'''<h1>{e(nm)}題庫與答案：{e(wn)}</h1><p class="lead">{cnt} 題，題號和官方題庫一樣（{bid(main)} 版，{applyof(banks[main]["apply"])}）。{f"另外 {skip} 題有畫在文字中間的符號，要到練習裡看。" if skip else ""}</p>
<a class="go" href="../../../?j={j["id"]}#practice?scope={main}%23{k}">▶ 只練這一項</a><p class="note">練習時選項會重新排列，做錯的會再考你。</p><label class="hide"><input type="checkbox" id="cv">遮住答案，自己考自己</label>
<div class="card">{body}</div><div class="card"><h2>{e(nm)}的其他工作項目</h2><div class="lv">{nav}</div><p class="note"><a href="../">{e(nm)}怎麼考、什麼時候報名</a></p></div>''' + crumbs([('白紙技檢', SITE), (nm, url), (wn, u2)]) + FOOT2)
    for p, t in COMMON:                                        # 共同科目、共用科目：一科一頁
        b = cbank[p]; D = B(b); ws = sorted({q[1] for q in D['q']}); u2 = f'{SITE}j/common/{p}/'; extra.append(u2); every = p in ('90006', '90007', '90008', '90009'); L = []; cnt = skip = 0
        for k in ws: h, c1, s1 = qa(D, b, k, banks, '../../../'); L.append((D['wi'].get(str(k), ''), h.replace('id="q', f'id="q{k}-'))); cnt += c1; skip += s1
        js_ = [x for x in I['jobs'] if b in x['own']]
        who = '每個職類、每個級別都要考，固定出 4 題。' if every else f'{len(js_)} 個職類級別共用這一份：' + '、'.join(f'<a href="../../{x["id"]}/">{e(pretty(x["name"]))}{x["lv"]}</a>' for x in js_) + '。'
        w(os.path.join(J, 'common', p, 'index.html'), head(f'{"技能檢定共同科目" if every else "技能檢定共用科目"}題庫與答案：{t}（{cnt} 題）｜白紙技檢', f'技能檢定{"共同" if every else "共用"}科目「{t}」（{p}）{"全部 " if not skip else ""}{cnt} 題的題目、選項和官方答案，可以遮住答案自己考，免費、不用註冊。{applyof(banks[b]["apply"])}。', u2, 3)
          + f'''<h1>{t}：技能檢定{"共同" if every else "共用"}科目題庫與答案</h1><p class="lead">{cnt} 題，{bid(b)} 版，{applyof(banks[b]["apply"])}。{who}{f"另外 {skip} 題有畫在文字中間的符號，要到練習裡看。" if skip else ""}</p>
<a class="go" href="../../../">▶ 選職類開始練，共同科目會一起練到</a><label class="hide"><input type="checkbox" id="cv">遮住答案，自己考自己</label>
''' + ''.join(f'<div class="card">{f"<h2>{e(a)}</h2>" if len(L) > 1 else ""}{h}</div>' for a, h in L) + f'''<div class="card"><h2>其他共同科目和共用科目</h2><div class="lv">{"".join(f'<a href="../{x}/">{y}</a>' for x, y in COMMON if x != p)}</div><p class="note"><a href="{PDF}{b}.pdf" rel="noopener">這一科的官方 PDF</a>・<a href="../../">全部職類</a></p></div>''' + crumbs([('白紙技檢', SITE), ('全部職類', SITE + 'j/'), (t, u2)]) + FOOT2)
    L = ''.join(f'<div class="card"><h2>{e(pretty(g[0]["name"]) if len({x["name"] for x in g}) == 1 else g[0]["name"].split("─")[0])}</h2><div class="lv">' + ''.join(f'<a href="{x["id"]}/">{e(x["lv"]) if len({y["name"] for y in g}) == 1 else e(pretty(x["name"])) + e(x["lv"])}・{x["n"]} 題</a>' for x in g) + '</div></div>' for g in by.values())
    J_ = {j['id']: j for j in I['jobs']}; hot = ''.join(f'<a href="{i}/">{e(pretty(J_[i]["name"]))}{e(J_[i]["lv"])}</a>' for i in HOT if i in J_); com = ''.join(f'<a href="common/{p}/">{t}</a>' for p, t in COMMON)
    w(os.path.join(J, 'index.html'), head(f'技能檢定學科題庫總覽｜{len(I["jobs"])} 個職類級別線上測驗、免費刷題｜白紙技檢', f'全國技術士技能檢定甲級、乙級、丙級、單一級學科題庫，{len(I["jobs"])} 個職類級別、{I["n"]:,} 題，線上測驗、刷題都免費，不用註冊。', SITE + 'j/', 1)
      + f'<h1>技能檢定全部職類的學科題庫</h1><p class="lead">{len(I["jobs"])} 個職類級別，{I["n"]:,} 題。點一個級別，看怎麼考、什麼時候報名、題目長怎樣，再開始練。</p><div class="card"><h2>熱門職類</h2><div class="lv">{hot}</div></div><div class="card"><h2>共同科目題庫與答案</h2><div class="lv">{com}</div></div>{L}' + FOOT)
    for d in glob.glob(os.path.join(J, '*-*')):
        if os.path.basename(d) not in ids: shutil.rmtree(d)
    for d in glob.glob(os.path.join(J, '*', 'w*')) + glob.glob(os.path.join(J, 'common', '*')):      # 題庫換版後沒有了的工作項目
        if SITE + os.path.relpath(d, ROOT).replace(os.sep, '/') + '/' not in extra: shutil.rmtree(d)
    u = [SITE, SITE + 'j/'] + [f'{SITE}j/{i}/' for i in sorted(ids)] + sorted(extra)
    w(os.path.join(ROOT, 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(f'<url><loc>{x}</loc><lastmod>{max(I["updated"], PAGES_DATE)}</lastmod></url>' for x in u) + '\n</urlset>\n')
    print('pages', len(ids) + 1 + len(extra))
if __name__ == '__main__':
    import sys; main(sys.argv[1], os.path.dirname(os.path.abspath(sys.argv[1])))
