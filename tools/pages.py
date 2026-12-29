# 每個職類級別一頁靜態網頁（給 Google 找得到、老師可以直接貼連結）：j/<職類代號-級別>/index.html、j/index.html（總覽）、sitemap.xml
# 由 build.py 在題庫整理完後呼叫；配色和節日主題直接從 index.html 抓，兩邊才會一樣
import json, os, re, html, glob, shutil
PAGES_DATE = '2026-12-29'   # 這支程式改了頁面上的字，就把日期換成當天；網站地圖取它和題庫日期比較新的那個
SITE = 'https://keigo733-nn.github.io/baizhi-jijian/'
e = html.escape
def pretty(n):
    a, _, b = n.partition('─'); return f'{a}（{b}）' if b else n
def rich(t):
    t = e(t); t = re.sub(r'\^\{([^}]*)\}', r'<sup>\1</sup>', t); t = re.sub(r'_\{([^}]*)\}', r'<sub>\1</sub>', t)
    return t.replace('＿＿＿', '<span class="gap"></span>')
SHARE = {'90010': '食品安全衛生及營養', '90011': '資訊相關職類', '90012': '美容美髮安全衛生', '90001': '機工相關職類'}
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
''')
    ids = set(); by = {}
    for j in I['jobs']: by.setdefault(j['pid'], []).append(j)
    for j in I['jobs']:
        n, lv = pretty(j['name']), j['lv']; ids.add(j['id']); url = f"{SITE}j/{j['id']}/"
        cn = sum(banks[b]['n'] for b in j['com'])
        rows = []
        for b in j['own']:
            D = B(b); c = {}
            for q in D['q']: c[q[1]] = c.get(q[1], 0) + 1
            pre = '' if banks[b]['pid'] == j['pid'] else '共用・'
            rows += [(pre + D['wi'].get(str(k), ''), c[k]) for k in sorted(c)]
        S = ''.join(f'<div class="q"><small>{e(wn)}</small><p>{i}. {rich(q[3])}</p><ol>{"".join("<li>" + rich(o) + "</li>" for o in q[4])}</ol><details><summary>看答案</summary>（{e(q[2])}）{rich(q[4][int(q[2]) - 1])}</details></div>' for i, (wn, q) in enumerate(samples([b for b in j['own'] if banks[b]['pid'] == j['pid']] or j['own'], {b: B(b) for b in j['own']}), 1))
        sib = ''.join(f'<a href="../{x["id"]}/">{e(pretty(x["name"]))}{e(x["lv"])}</a>' for x in by[j['pid']] if x['id'] != j['id'])
        w(os.path.join(J, j['id'], 'index.html'), head(f'{n}{lv}學科題庫線上測驗（{j["n"]} 題）・免費刷題｜白紙技檢',
            f'{n}{lv}技術士技能檢定學科題庫 {j["n"]} 題，加共同科目 {cn} 題，線上刷題、模擬考都免費，不用註冊。選項每次重新排列，做錯的自動收進錯題本，模擬考 60 分及格。', url, 2) + f'''
<h1>{e(n)}{e(lv)} 學科題庫線上測驗</h1><p class="lead">專業科目 {j["n"]} 題＋共同科目 {cn} 題，照技能檢定中心公告的題庫整理，打開就能刷題。</p>
<a class="go" href="../../?j={j["id"]}">▶ 開始練習{e(n)}{e(lv)}</a><p class="note">免費、不用註冊。選項每次重新排列，做錯的自動收進錯題本。</p>
<div class="card"><h2>{e(lv)}學科怎麼考</h2><ul class="p">{"".join(f"<li>{e(t)}</li>" for t in how(j, banks))}</ul></div>
<div class="card"><h2>題庫有哪些工作項目</h2><ul class="w">{"".join(f"<li><span>{e(a)}</span><span>{c} 題</span></li>" for a, c in rows)}</ul></div>
{f'<div class="card"><h2>題目長這樣</h2>{S}<a class="go" href="../../?j={j["id"]}">▶ 把 {j["n"] + cn:,} 題都練到對</a></div>' if S else ''}
{f'<div class="card"><h2>同一職類的其他級別</h2><div class="lv">{sib}</div></div>' if sib else ''}
''' + FOOT)
    L = ''.join(f'<div class="card"><h2>{e(pretty(g[0]["name"]) if len({x["name"] for x in g}) == 1 else g[0]["name"].split("─")[0])}</h2><div class="lv">' + ''.join(f'<a href="{x["id"]}/">{e(x["lv"]) if len({y["name"] for y in g}) == 1 else e(pretty(x["name"])) + e(x["lv"])}・{x["n"]} 題</a>' for x in g) + '</div></div>' for g in by.values())
    w(os.path.join(J, 'index.html'), head(f'技能檢定學科題庫總覽｜{len(I["jobs"])} 個職類級別線上測驗、免費刷題｜白紙技檢', f'全國技術士技能檢定甲級、乙級、丙級、單一級學科題庫，{len(I["jobs"])} 個職類級別、{I["n"]:,} 題，線上測驗、刷題都免費，不用註冊。', SITE + 'j/', 1)
      + f'<h1>技能檢定全部職類的學科題庫</h1><p class="lead">{len(I["jobs"])} 個職類級別，{I["n"]:,} 題。點一個級別，看怎麼考、題目長怎樣，再開始練。</p>{L}' + FOOT)
    for d in glob.glob(os.path.join(J, '*-*')):
        if os.path.basename(d) not in ids: shutil.rmtree(d)
    u = [SITE, SITE + 'j/'] + [f'{SITE}j/{i}/' for i in sorted(ids)]
    w(os.path.join(ROOT, 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(f'<url><loc>{x}</loc><lastmod>{max(I["updated"], PAGES_DATE)}</lastmod></url>' for x in u) + '\n</urlset>\n')
    print('pages', len(ids) + 1)
if __name__ == '__main__':
    import sys; main(sys.argv[1], os.path.dirname(os.path.abspath(sys.argv[1])))
