"""공공데이터포털 공식 자료에서 접수 중인 공고를 모아 jobs.js로 적는다.
인증키는 환경 변수 DATA_GO_KR_KEY로만 받고, 화면이나 파일에 남기지 않는다.
인증키가 없으면 같은 세 곳의 공개 목록 화면을 1초에 한 쪽씩 읽는다. 막힌 화면은 우회하지 않는다."""
import datetime, html, json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

KEY = os.environ.get('DATA_GO_KR_KEY', '').strip()
BASE = os.environ.get('API_BASE', 'https://apis.data.go.kr')
KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(KST)
TODAY = NOW.date().isoformat()


def get(path, **params):
    key = KEY if '%' in KEY else urllib.parse.quote(KEY, safe='')
    url = f'{BASE}/{path}?serviceKey={key}&{urllib.parse.urlencode(params)}'
    for n in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            code = e.code
            if code in (401, 403):
                break
        except (urllib.error.URLError, TimeoutError, OSError):
            code = '연결 안 됨'
        time.sleep(2 * (n + 1))
    raise RuntimeError(f'응답 {code}')  # 주소에 키가 들어 있어 주소는 적지 않는다


def ok(code, msg=''):
    if str(code).lstrip('0') not in ('', '200'):
        raise RuntimeError(f'결과 코드 {code} {str(msg)[:60]}')


def text(v, n):
    t = html.unescape(re.sub(r'<[^>]+>', ' ', html.unescape(str(v or ''))))
    t = re.sub(r'[\w.+-]+@[\w-]+\.[\w.]+', '', t)
    t = re.sub(r'\(?0\d{1,2}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}', '', t)
    return re.sub(r'\s+', ' ', t).strip()[:n]


def day(v):
    m = re.search(r'(\d{4})\D?(\d{2})\D?(\d{2})', str(v or ''))
    return '-'.join(m.groups()) if m else ''


def link(v, base, fallback):
    u = urllib.parse.urljoin(base, str(v)) if v else fallback
    return u if re.match(r'https?://', u) else fallback


def job(src, sn, title, org, area, pay, due, body, url):
    return dict(s=src, i=str(sn), t=text(title, 120), o=text(org, 60), a=text(area, 60), p=text(pay, 40), d=day(due), b=text(body, 400), u=url)


def aslist(v):
    if isinstance(v, dict):
        v = v.get('item', v)
    return v if isinstance(v, list) else [v] if v else []


def seoul_edu():
    out, page = [], 1
    while page <= 30:
        d = json.loads(get('7011321/SeoulEducationJobPortal/getJobInfo', pageNo=page, numOfRows=100, sort='latest'))
        d = d.get('response', d)
        ok(d['header']['resultCode'], d['header'].get('resultMsg'))
        rows = aslist(d['body'].get('items'))
        for r in rows:
            pay = ' '.join(str(r.get(k) or '') for k in ('salaryTypeName', 'salaryAmount'))
            cats = ' '.join(str(c.get('categoryName', '')) for c in aslist(r.get('jobCategories')) if isinstance(c, dict))
            out.append(job('서울교육일자리', r.get('rcrtSn'), r.get('title'), r.get('institutionName'),
                           '서울 ' + str(r.get('areaName') or '').replace('서울특별시', '').replace('서울', '').strip(), pay, r.get('receiptEndAt'),
                           f"{r.get('jobName') or ''} {r.get('primaryJobCategoryName') or ''} {cats} {r.get('descriptionHtml') or ''}",
                           link(r.get('detailPath'), 'https://work.sen.go.kr/', 'https://work.sen.go.kr/')))
        if not rows or page >= int(d['body'].get('totalPages') or 1):
            break
        page += 1
    return out


def alio():
    out, page = [], 1
    while page <= 30:
        d = json.loads(get('1051000/recruitment/list', pageNo=page, numOfRows=100, ongoingYn='Y', resultType='json'))
        ok(d['resultCode'], d.get('resultMsg'))
        rows = aslist(d.get('result'))
        for r in rows:
            r = r.get('item', r)
            sn = r.get('recrutPblntSn')
            out.append(job('잡알리오', sn, r.get('recrutPbancTtl'), r.get('instNm'), r.get('workRgnNmLst'), r.get('hireTypeNmLst'), r.get('pbancEndYmd'),
                           f"{r.get('ncsCdNmLst') or ''} {r.get('aplyQlfcCn') or ''} {r.get('prefCn') or ''}",
                           link(r.get('srcUrl'), 'https://job.alio.go.kr/', 'https://job.alio.go.kr/recruit.do')))
        if not rows or page * 100 >= int(d.get('totalCount') or 0):
            break
        page += 1
    return out


def gojobs():
    out = []
    begin = (NOW.date() - datetime.timedelta(days=60)).isoformat()
    for inst in ('g01', 'g02', 'g03', 'g04'):
        for kind in ('e01', 'e02', 'e03', 'e04', 'e06'):
            page = 1
            while page <= 10:
                x = ET.fromstring(get('1760000/PblJobService/getList', pageNo=page, numOfRows=100, Pblanc_ty=kind, Instt_se=inst,
                                      Begin_de=begin, End_de=TODAY, Sort_order=1))
                ok(x.findtext('.//resultCode') or x.findtext('.//returnReasonCode') or '0', x.findtext('.//resultMsg'))
                rows = [i for i in x.iter('item') if i.find('idx') is not None]
                for r in rows:
                    org = r.findtext('insttname') or ''
                    out.append(job('나라일터', r.findtext('idx'), r.findtext('title'), org, org, '', r.findtext('enddate'), '',
                                   'https://www.gojobs.go.kr/apmView.do?empmnsn=' + urllib.parse.quote(r.findtext('idx') or '')))
                if not rows or page * 100 >= int(x.findtext('.//totalCount') or 0):
                    break
                page += 1
    return out


def page_of(url):
    time.sleep(1)
    # 파이썬에 인증서 묶음이 없는 맥이 있어, 시스템 인증서로 확인하는 curl을 쓴다
    r = subprocess.run(['curl', '-sSL', '--proto', '=https', '-m', '30', '-A', 'Mozilla/5.0 (compatible; ilgampan-list-reader/1.0)',
                        '-w', '\n%{http_code}', url], capture_output=True)
    body, _, code = r.stdout.decode('utf-8', 'replace').rpartition('\n')
    if r.returncode or code != '200':
        raise RuntimeError(f'응답 {code or r.returncode}')
    return body


def find(pat, s, n=1):
    m = re.search(pat, s, re.S)
    return m.group(n) if m else ''


def seoul_edu_web():
    out, page, total = [], 1, 0
    base = 'https://work.sen.go.kr/work/search/recInfo/'
    while page <= 10:
        t = page_of(f'{base}BD_selectSrchRecInfo.do?q_currPage={page}&q_rowPerPage=300')
        total = int(find(r'검색건수\s*<span>([\d,]+)건', t).replace(',', '') or 0)
        rows = t.split('<li class="flex_cont">')[1:]
        for r in rows:
            r = re.sub(r'<!--.*?-->', '', r, flags=re.S)
            sn = find(r'q_rcrtSn=(\d+)', r)
            tag = {text(k, 20): v for k, v in re.findall(r'<p class="tag_title">(.*?)</p>(.*?)(?=<p class="tag_title">|</div>)', r, re.S)}
            due = find(r'~\s*(\d{4}\.\d{2}\.\d{2})', tag.get('접수기간', ''))
            out.append(job('서울교육일자리', sn, find(r'<h4 class="list_title">(.*?)</h4>', r), find(r'<span class="s_title">([^|<]*)', r),
                           '서울 ' + text(tag.get('모집정보'), 40), tag.get('보수/임금'), due,
                           f"{tag.get('과목(담당업무)', '')} {tag.get('직무분야', '')}", f'{base}BD_selectRecDetail.do?q_rcrtSn={sn}'))
        if not rows or page * 300 >= total:
            break
        page += 1
    return check(out, total)


def alio_web():
    out, page, total = [], 1, 0
    while page <= 20:
        t = page_of(f'https://job.alio.go.kr/recruit.do?pageNo={page}&pageSet=100&ing=2')
        rows = [x for x in re.findall(r'<tr>(.*?)</tr>', t, re.S) if 'recruitview.do?idx=' in x and '진행중' in x]
        for r in rows:
            c = re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)
            sn = find(r'recruitview\.do\?idx=(\d+)', r)
            total = total or int(text(c[1], 9))
            due = find(r'(\d{2}\.\d{2}\.\d{2})', c[7])
            out.append(job('잡알리오', sn, c[2], c[3], c[4], c[5], '20' + due if due else '', '', f'https://job.alio.go.kr/recruitview.do?idx={sn}'))
        if len(rows) < 100:
            break
        page += 1
    return check(out, total)


def gojobs_web():
    # 지난 공고까지 1,600쪽이 넘어, 최근 14일에 올라온 것만 읽는다
    since = (NOW.date() - datetime.timedelta(days=14)).isoformat()
    out, page, seen = [], 1, set()
    while page <= 200:
        t = page_of(f'https://www.gojobs.go.kr/apmList.do?pageIndex={page}')
        new = 0
        for r in re.findall(r'<tr\s*>(.*?)</tr>', t, re.S):
            sn = find(r"fn_apmView\('020', '(\d+)'\)", r)
            if not sn or sn in seen:
                continue
            seen.add(sn)
            c = re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)
            if day(c[3]) < since:
                continue
            new += 1
            org = text(c[2], 60)
            out.append(job('나라일터', sn, c[1], org, org, '', c[4], '', f'https://www.gojobs.go.kr/apmView.do?empmnsn={sn}'))
        if not new:
            break
        page += 1
    return check(out, 0)


def check(rows, total):
    # 화면 모양이 바뀌면 엉뚱한 글이 들어오므로, 제목과 마감일이 거의 다 있어야 받은 것으로 친다
    good = [j for j in rows if j['t'] and j['i'] and j['d']]
    if not good or len(good) < 0.8 * max(len(rows), total):
        raise RuntimeError(f'목록 모양이 달라짐 ({len(good)}/{max(len(rows), total)})')
    return good


# 채용 공고가 아니라 결과나 일정을 알리는 글
NOTICE = re.compile(r'합격자|전형\s*결과|시험\s*결과|채용\s*결과|선발\s*결과|면접\s*(시험\s*)?일정|채용\s*취소|공고\s*취소')


def main():
    old = {}
    if os.path.exists('jobs.js'):
        try:
            for j in json.loads(open('jobs.js', encoding='utf-8').read().split('=', 1)[1].rstrip(';\n'))['list']:
                old.setdefault(j['s'], []).append(j)
        except (ValueError, KeyError, IndexError):
            pass
    jobs, failed = [], []
    for name, fn in (('서울교육일자리', seoul_edu if KEY else seoul_edu_web), ('잡알리오', alio if KEY else alio_web), ('나라일터', gojobs if KEY else gojobs_web)):
        try:
            rows = fn()
        except Exception as e:  # 한 곳이 막혀도 나머지는 보여 준다. 막힌 곳은 지난번 것을 쓴다
            rows = old.get(name, [])
            failed.append(name)
            print(f'{name}: 못 받음 ({type(e).__name__}: {e if isinstance(e, RuntimeError) else "내용을 읽지 못함"}), 지난 공고 {len(rows)}개 유지')
        else:
            print(f'{name}: {len(rows)}개')
        jobs += rows
    seen, keep = set(), []
    for j in jobs:
        k = (re.sub(r'\W', '', j['t']), re.sub(r'\W', '', j['o']))
        if not j['t'] or NOTICE.search(j['t']) or k in seen or (j['d'] and j['d'] < TODAY):
            continue
        seen.add(k)
        keep.append(j)
    if not keep:
        print('접수 중인 공고가 없어 파일을 바꾸지 않았습니다.')
        return 1 if failed else 0
    data = json.dumps(dict(at=NOW.strftime('%Y-%m-%d %H:%M'), failed=failed, list=keep), ensure_ascii=False, separators=(',', ':'))
    with open('jobs.js', 'w', encoding='utf-8') as f:
        f.write('window.JOBS=' + data.replace('<', '\\u003c').replace('\u2028', ' ').replace('\u2029', ' ') + ';\n')
    print(f'접수 중 {len(keep)}개 저장')
    return 1 if len(failed) == 3 else 0  # 세 곳 모두 막히면 실패로 표시해 알 수 있게 한다


if __name__ == '__main__':
    sys.exit(main())
