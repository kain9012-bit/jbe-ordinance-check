#!/usr/bin/env python3
"""자치법규 정합성 월간 점검 도구. 표준 라이브러리만 쓴다. 순서는 MONTHLY.md 참고.

  python3 check.py ordlist  W        교육청 누리집 목록 받기(국내 PC에서) -> W/ordlist.json
  python3 check.py ords     W        목록을 기준표와 비교 -> 새 것·바뀐 것·없어진 것
  python3 check.py plan     W        법령 현행 확인용 search_law_bulk 인자 -> W/plan/*.json
  python3 check.py changed  W        W/r_bulk 의 응답을 기준표와 비교 -> 바뀐 법령, 조문 조회 인자
  python3 check.py compare  W        W/r_now, W/r_up 의 조문을 기준표와 비교 -> 후보
  python3 check.py extract  W        W/r_ord 의 자치법규 본문에서 인용 추출 -> W/new_cites.json
  python3 check.py accept   W DATE   판정을 마친 뒤 기준표를 새 상태로 바꿈
W 는 이번 달 작업 폴더. 법제처 자료는 모두 법령 MCP 응답을 파일로 저장해 넣는다.
"""
import difflib, glob, html, json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
P_BASE, P_ART = os.path.join(HERE, 'baseline.json'), os.path.join(HERE, 'articles.json')
LIST_URL = 'https://www.jbe.go.kr/law/index.jbe?menuCd=DOM_000000901001000000'
KNDS = {'30001': '조례', '30002': '규칙', '30003': '훈령'}

load = lambda p: json.load(open(p, encoding='utf-8'))


def save(p, d):
    os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=0)


NAME = lambda s: re.sub(r'[\s·・ㆍ]', '', s)


# ── 조문 다루기 ─────────────────────────────────────────────
def circ(s):
    """<16> 처럼 온 항 번호를 ⑯ 으로 맞춘다."""
    return re.sub(r'<\s*(\d{1,2})\s*>', lambda m: chr(0x245F + int(m[1])) if 0 < int(m[1]) < 21 else m[0], s)


def norm(s):
    s = re.sub(r'<[^<>]*>|\[[^\[\]]*\d{4}\.[^\[\]]*\]', '', circ(s))
    return re.sub(r'[\s*\\ㆍ·・‧]', '', s)


def paras(body):
    b = re.sub(r'^\s*제\d+조(의\d+)?\s*(\([^)]*\))?\s*', '', circ(body).strip())
    p = re.split(r'(?:(?<=\n)|^)\s*([①-⑳])', b)
    if len(p) < 3:
        return {'0': b}
    return {str(ord(p[i]) - 0x245F): p[i + 1] for i in range(1, len(p), 2)}


def items(t):
    i = re.split(r'(?:(?<=\n)|^)\s*(\d+(?:의\d+)?)\.\s', t)
    return {i[k]: i[k + 1] for k in range(1, len(i), 2)}


def seg(art, h, ho):
    """조문에서 인용한 항·호만 꺼낸다. 없으면 None."""
    if not art:
        return None
    if not h and not ho:
        return art[0] + '\n' + art[1]
    p = paras(art[1])
    t = p.get(h) if h else p.get('0', art[1])
    if t is None and h == '1':
        t = p.get('0')
    return items(t).get(ho) if t is not None and ho else t


sim = lambda a, b: difflib.SequenceMatcher(None, norm(a)[:500], norm(b)[:500], autojunk=False).ratio()
dead = lambda t: norm(t).startswith('삭제') or norm(t) == ''


def read_articles(d):
    """get_batch_articles 응답들 -> {(법령명, 조): [제목, 본문]}"""
    out = {}
    for f in sorted(glob.glob(os.path.join(d, '*'))):
        t = open(f, encoding='utf-8').read()
        if len(t) >= 49500:
            print(f'!! {os.path.basename(f)} 응답이 잘렸을 수 있음({len(t)}자). 나눠서 다시 받을 것')
        for b in re.split(r'\n---\n', t):
            ls = b.strip('\n').split('\n')
            body = re.sub(r'\[(주의|ERROR)\].*', '', '\n'.join(ls[1:]), flags=re.S)
            hs = list(re.finditer(r'^제(\d+)조(?:의(\d+))?(?: (?!제\d+조)(.*))?$', body, re.M))
            for j, m in enumerate(hs):
                a = m[1] + ('의' + m[2] if m[2] else '')
                end = hs[j + 1].start() if j + 1 < len(hs) else len(body)
                out[(NAME(ls[0]), a)] = [(m[3] or '').strip(), body[m.end():end].strip()]
    return out


# ── 자치법규 목록 ───────────────────────────────────────────
def ordlist(w):
    out = {}
    for knd, kind in KNDS.items():
        page = 1
        while page < 80:
            data = urllib.parse.urlencode({'knd': knd, 'display': '10', 'thisPage': page}).encode()
            t = urllib.request.urlopen(urllib.request.Request(LIST_URL, data=data), timeout=40).read().decode('utf-8', 'replace')
            rows = re.findall(r'<td class="subject mo_tit"><a href="[^"]*MST=(\d+)[^"]*"[^>]*>(.*?)</a></td>\s*<td>.*?</td>\s*<td>(\d{8})</td>', t, re.S)
            rows = [(m, re.sub(r'\s+', ' ', html.unescape(n)).strip(), d) for m, n, d in rows]
            new = [r for r in rows if r[1] not in out]
            for mst, name, date in new:
                out[name] = {'kind': kind, 'mst': mst, 'date': date}
            if len(rows) < 10 or not new:
                break
            page += 1
            time.sleep(0.3)
        print(kind, sum(1 for v in out.values() if v['kind'] == kind))
    save(os.path.join(w, 'ordlist.json'), out)


def ords(w):
    old, new = load(P_BASE)['ordinances'], load(os.path.join(w, 'ordlist.json'))
    if len(new) < len(old) * 0.9:
        sys.exit(f'목록이 {len(new)}건뿐임(기준표 {len(old)}건). 덜 받은 것이니 다시 받을 것')
    add = [n for n in new if n not in old]
    chg = [n for n in new if n in old and new[n]['mst'] != old[n].get('mst')]
    rm = [n for n in old if n not in new]
    for t, l in (('새로 생김', add), ('개정됨', chg), ('목록에서 없어짐(폐지·제명 변경)', rm)):
        print(f'[{t}] {len(l)}건')
        for n in l:
            print('  ', n, new.get(n, {}).get('mst', ''), new.get(n, {}).get('date', ''))
    save(os.path.join(w, 'ords.json'), {'add': add, 'chg': chg, 'rm': rm})
    print('새로 생긴 것·개정된 것은 get_ordinance(id=MST, full=true) 응답을 저장해 r_ord 에 <MST>.txt 로 넣는다')


# ── 법령 ────────────────────────────────────────────────────
def plan(w):
    names = [v['name'] for v in load(P_BASE)['laws'].values()]
    for i in range(0, len(names), 28):
        save(os.path.join(w, 'plan', f'bulk_{i // 28 + 1:02d}.json'), {'queries': names[i:i + 28]})
    print(f'법령 {len(names)}개, search_law_bulk {-(-len(names) // 28)}번')


def pack(rows, prefix, w):
    """rows: [(mst, 조, 예상 글자 수)] -> 20법령·100조·4만 자 안으로 묶는다."""
    packs, cur, n, s = [], {}, 0, 0
    for m, a, l in rows:
        if cur and (s + l > 40000 or n >= 95 or (m not in cur and len(cur) >= 20)):
            packs.append(cur)
            cur, n, s = {}, 0, 0
        cur.setdefault(m, []).append(a)
        n += 1
        s += l + 60
    if cur:
        packs.append(cur)
    for i, c in enumerate(packs, 1):
        save(os.path.join(w, 'plan', f'{prefix}_{i:02d}.json'), {'laws': [{'mst': m, 'articles': v} for m, v in c.items()]})
    return len(packs)


def changed(w):
    base, arts = load(P_BASE), load(P_ART)
    got, up, fail = {}, {}, []
    for f in sorted(glob.glob(os.path.join(w, 'r_bulk', '*'))):
        t = open(f, encoding='utf-8').read()
        for b in re.split(r'\n(?=\d+\. )', t):
            m = re.match(r'(?:.*\n)*?\d+\. (.+?) \[현행\]\n\s+ID (\d+) \| MST (\d+) \| 시행 ([\d-]+)', b)
            if m:
                got[m[2]] = {'name': m[1], 'mst': m[3], 'ef': m[4]}
                up[m[2]] = re.findall(r'시행예정 ([\d-]+) \(MST (\d+)', b)
        fail += re.findall(r'⚠️[^\n]*', t)
    miss = [f"{v['name']}({k})" for k, v in base['laws'].items() if k not in got]
    print(f'확인 {len(got)} / 기준표 {len(base["laws"])}')
    if miss:
        print('!! 확인 못 한 법령(다시 조회. 폐지·제명 변경일 수 있음):', ', '.join(miss))
    use = {}
    for c in base['cites']:
        for a, _, _ in c.get('refs', []):
            use.setdefault(c['id'], set()).add(a)
    now, fut, ren = [], [], []
    for i, v in got.items():
        o = base['laws'].get(i)
        if not o:
            continue
        if NAME(o['name']) != NAME(v['name']):
            ren.append((o['name'], v['name'], sorted({c['ord'] for c in base['cites'] if c.get('id') == i})))
        for a in sorted(use.get(i, [])):
            size = len((arts.get(f'{i}|{a}') or ['', ''])[1])
            if o['mst'] != v['mst'] or o['ef'] != v['ef']:
                now.append((v['mst'], a, size))
        known = base['upcoming'].get(i, [None, ''])
        for ef, mst in up[i]:
            if mst != known[0] and mst != v['mst'] and ef > known[1]:
                fut += [(mst, a, len((arts.get(f'{i}|{a}') or ['', ''])[1])) for a in sorted(use.get(i, []))]
    for o, n, l in ren:
        print(f'[제명 변경] {o} -> {n} | 인용 자치법규: {", ".join(l)}')
    chg = [v['name'] for i, v in got.items() if i in base['laws'] and (v['mst'], v['ef']) != (base['laws'][i]['mst'], base['laws'][i]['ef'])]
    print(f'현행 판본이 바뀐 법령 {len(chg)}: ' + ', '.join(chg))
    print(f'조문 조회: 현행 {pack(now, "now", w)}번({len(now)}조), 새 시행예정 {pack(fut, "up", w)}번({len(fut)}조)')
    save(os.path.join(w, 'got.json'), {'laws': got, 'up': up, 'want': [[m, a] for m, a, _ in now], 'missing': miss})


NOT_GOT = '응답에 조문이 없음'


def judge(c, a, h, ho, old, new):
    """인용한 자리(조·항·호)가 기준표와 달라졌으면 까닭을 돌려준다."""
    o = seg(old, h, ho)
    if new is None:
        return None if old is None else NOT_GOT
    n = seg(new, h, ho)
    if n is None:
        return '항·호가 없어짐'
    if dead(n) and not (o and dead(o)):
        return '삭제됨'
    if o is None or norm(o) == norm(n):
        return None
    s = sim(o, n)
    if h or ho:
        for hh, t in paras(new[1]).items():
            for k, x in (items(t).items() if ho else [(None, t)]):
                if (hh, k) != (h or '0', ho) and sim(o, x) > max(s + 0.15, 0.5):
                    return f"종전 내용이 {'제' + hh + '항' if hh != '0' else ''}{'제' + k + '호' if k else ''}{'' if k else '으'}로 이동"
    if not h and not ho and norm(old[0]) != norm(new[0]):
        return f'조문 제목이 바뀜: {old[0]} -> {new[0]}'
    return f'내용이 바뀜(비슷한 정도 {s:.2f})'


def compare(w):
    base, arts, got = load(P_BASE), load(P_ART), load(os.path.join(w, 'got.json'))
    out = []
    for kind, d in (('현행', 'r_now'), ('시행예정', 'r_up')):
        new = read_articles(os.path.join(w, d))
        laws = {k[0] for k in new}
        for c in base['cites']:
            if 'id' not in c or c['id'] not in base['laws']:
                continue
            nm = NAME(got['laws'].get(c['id'], base['laws'][c['id']])['name'])
            if nm not in laws:
                continue
            for a, h, ho in c.get('refs', []):
                r = judge(c, a, h, ho, arts.get(f"{c['id']}|{a}"), new.get((nm, a)))
                if r:
                    x = new.get((nm, a))
                    out.append(dict(kind=kind, ord=c['ord'], loc=c['loc'], law=c['law'], a=a, h=h, ho=ho, why=r, ctx=c['ctx'],
                                    old=(seg(arts.get(f"{c['id']}|{a}"), h, ho) or '')[:300], new=(seg(x, h, ho) or '')[:300]))
    save(os.path.join(w, 'candidates.json'), out)
    lost = sorted({(x['law'], x['a']) for x in out if x['why'] == NOT_GOT})
    if lost:
        print(f'!! 응답에 없는 조문 {len(lost)}개. 하나씩 get_law_text 로 다시 조회해, 있으면 응답을 r_now 에 더 넣고 compare 를 다시 돌린다.')
        print('   다시 조회해도 없을 때만 "조문 삭제"로 본다:', ', '.join(f'{l} {a}' for l, a in lost[:40]))
    strong = [x for x in out if not x['why'].startswith('내용이 바뀜') and x['why'] != NOT_GOT]
    print(f'후보 {len(out)}건. 이 중 이동·삭제·제목 변경 {len(strong)}건')
    for x in out:
        if x['why'] == NOT_GOT:
            continue
        cit = f"제{x['a'].replace('의', '조의') if '의' in x['a'] else x['a'] + '조'}{'제' + x['h'] + '항' if x['h'] else ''}{'제' + x['ho'] + '호' if x['ho'] else ''}"
        print(f"- [{x['kind']}] {x['ord']} {x['loc']} | {x['law']} {cit} | {x['why']}\n    글: {x['ctx'][:140]}")


# ── 새 자치법규에서 인용 뽑기 ───────────────────────────────
ART = r'제\s*(\d+)\s*조(?:\s*의\s*(\d+))?'


def tail_refs(rest):
    """법령명 뒤에 이어지는 조·항·호를 모두 읽는다."""
    m = re.match(r'(?:\s|,|ㆍ|·|및|또는|부터|까지|과|와|내지|\([^)]*\)|제\s*\d+\s*(?:조(?:\s*의\s*\d+)?|항|호(?:\s*의\s*\d+)?)|[가-하]목)*', rest)
    out, a, h = [], None, None
    for t in re.finditer(r'제\s*(\d+)\s*(조|항|호)(?:\s*의\s*(\d+))?', re.sub(r'\([^)]*\)', '', m[0])):
        no = t[1] + ('의' + t[3] if t[3] else '')
        if t[2] == '조':
            a, h = no, None
            out.append([a, None, None])
        elif a and t[2] == '항':
            h = t[1]
            if out[-1] == [a, None, None]:
                out.pop()
            out.append([a, h, None])
        elif a:
            if out[-1] == [a, h, None]:
                out.pop()
            out.append([a, h, no])
    return out


def cites_of(name, text):
    body = text.split('\n---\n', 1)[-1]
    parts = re.split(r'\n(?=제\s*\d+\s*조(?:\s*의\s*\d+)?\s*\()', '\n' + body)
    ab, last, out = {}, None, []
    pat = re.compile(r'「([^」]+)」|(같은\s*(?:법\s*시행령|법\s*시행규칙|법|영|규칙|조례|규정))|(?<![가-힣])(법|영|시행령|시행규칙|규정)(?=\s*제\s*\d+\s*조)')
    for p in parts:
        hm = re.match(r'\s*' + ART, p)
        if not hm:
            continue
        loc = f"제{hm[1]}조" + (f'의{hm[2]}' if hm[2] else '')
        for m in pat.finditer(p):
            rest = p[m.end():m.end() + 160]
            if m[1]:
                law = last = m[1].strip()
                am = re.match(r'\s*\(\s*이하\s*[“"]([^”"]+)[”"]', rest)
                if am:
                    ab[am[1]] = law
            elif m[2]:
                if not last:
                    continue
                g = re.sub(r'\s', '', m[2])[2:]
                b = re.sub(r'\s*(시행령|시행규칙)$', '', last)
                law = {'법': b, '법시행령': b + ' 시행령', '법시행규칙': b + ' 시행규칙',
                       '영': last if re.search(r'(령|규정)$', last) else b + ' 시행령'}.get(g, last)
            else:
                g = m[3]
                law = ab.get(g) or (re.sub(r'\s*(시행령|시행규칙)$', '', last) + ' ' + g if last and g.startswith('시행') else None)
                if not law:
                    continue
            r = tail_refs(rest)
            out.append(dict(ord=name, loc=loc, law=law, ctx=re.sub(r'\s+', ' ', p[max(0, m.start() - 20):m.end() + 100]), refs=r))
    return out


def extract(w):
    base, lst, o = load(P_BASE), load(os.path.join(w, 'ordlist.json')), load(os.path.join(w, 'ords.json'))
    ids = {NAME(v['name']): k for k, v in base['laws'].items()}
    ords_ = {NAME(n) for n in lst}
    out, unknown, need = [], {}, []
    arts = load(P_ART)
    for n in o['add'] + o['chg']:
        f = os.path.join(w, 'r_ord', lst[n]['mst'] + '.txt')
        if not os.path.exists(f):
            print('!! 본문 없음:', n, lst[n]['mst'])
            continue
        t = open(f, encoding='utf-8').read()
        dm = re.search(r'소관부서:\s*(.*)', t)
        lst[n]['dept'] = dm[1].strip() if dm else ''
        cs = cites_of(n, t)
        for c in cs:
            k = NAME(c['law'])
            if k in ids:
                c['id'] = ids[k]
                for a, _, _ in c['refs']:
                    if f"{c['id']}|{a}" not in arts:
                        need.append((base['laws'][c['id']]['mst'], a, 800))
            elif k not in ords_:
                unknown.setdefault(c['law'], []).append(f"{n} {c['loc']}")
        out += cs
        print(f'{n}: 인용 {len(cs)}건')
    save(os.path.join(w, 'new_cites.json'), out)
    save(os.path.join(w, 'ordlist.json'), lst)
    print(f'기준표에 없던 조문 {len(set(need))}개 조회: {pack(sorted(set(need)), "add", w)}번 -> 응답은 r_add 로')
    print('기준표에 없는 이름(옛 제명·오기·새 법령·도 조례·행정규칙인지 search_law 로 확인):')
    for k, v in unknown.items():
        print('  ', k, '|', '; '.join(v[:3]))


# ── 기준표 갱신 ─────────────────────────────────────────────
def accept(w, date):
    base, arts = load(P_BASE), load(P_ART)
    got = load(os.path.join(w, 'got.json'))
    if got['missing']:
        sys.exit('확인 못 한 법령이 남아 있어 기준표를 바꾸지 않음: ' + ', '.join(got['missing']))
    new = read_articles(os.path.join(w, 'r_now'))
    have = {(i, a) for i, v in got['laws'].items() for (n, a) in new if n == NAME(v['name'])}
    byid = {v['mst']: i for i, v in got['laws'].items()}
    lost = 0
    for m, a in got['want']:
        i = byid[m]
        if (i, a) in have:
            arts[f'{i}|{a}'] = new[(NAME(got['laws'][i]['name']), a)]
        else:
            lost += 1
            arts.pop(f'{i}|{a}', None)
    for (n, a), x in read_articles(os.path.join(w, 'r_add')).items():
        for i, v in got['laws'].items():
            if NAME(v['name']) == n:
                arts[f'{i}|{a}'] = x
    for i, v in got['laws'].items():
        if i in base['laws']:
            base['laws'][i] = v
        fu = [u for u in got['up'].get(i, []) if u[1] != v['mst']]
        if fu:
            ef, mst = max(fu)
            base['upcoming'][i] = [mst, ef]
        else:
            base['upcoming'].pop(i, None)
    p = os.path.join(w, 'ords.json')
    if os.path.exists(p):
        o, lst = load(p), load(os.path.join(w, 'ordlist.json'))
        gone = set(o['chg']) | set(o['rm'])
        base['cites'] = [c for c in base['cites'] if c['ord'] not in gone]
        q = os.path.join(w, 'new_cites.json')
        base['cites'] += load(q) if os.path.exists(q) else []
        for n in o['rm']:
            base['ordinances'].pop(n, None)
        for n in o['add'] + o['chg']:
            base['ordinances'][n] = {**base['ordinances'].get(n, {}), **lst[n]}
    base['asOf'] = date
    save(P_BASE, base)
    save(P_ART, arts)
    k = {}
    for v in base['ordinances'].values():
        k[v['kind']] = k.get(v['kind'], 0) + 1
    refs = sum(len({r[0] for r in c.get('refs', [])}) for c in base['cites'])
    print(f"기준표 {date} | 자치법규 {len(base['ordinances'])} {k} | 인용 {len(base['cites'])} | 인용 조문 {refs} | 현행에 없는 조문 {lost}")


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('ordlist', 'ords', 'plan', 'changed', 'compare', 'extract', 'accept'):
        sys.exit(__doc__)
    globals()[sys.argv[1]](*sys.argv[2:])
