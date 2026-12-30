"""공공데이터포털 공식 자료에서 접수 중인 공고를 모아 jobs.js로 적는다.
인증키는 환경 변수 DATA_GO_KR_KEY로만 받고, 화면이나 파일에 남기지 않는다."""
import datetime, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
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


def main():
    if not KEY:
        print('인증키가 아직 없어 모으지 않았습니다.')
        return 0
    old = {}
    if os.path.exists('jobs.js'):
        try:
            for j in json.loads(open('jobs.js', encoding='utf-8').read().split('=', 1)[1].rstrip(';\n'))['list']:
                old.setdefault(j['s'], []).append(j)
        except (ValueError, KeyError, IndexError):
            pass
    jobs, failed = [], []
    for name, fn in (('서울교육일자리', seoul_edu), ('잡알리오', alio), ('나라일터', gojobs)):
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
        if not j['t'] or k in seen or (j['d'] and j['d'] < TODAY):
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
