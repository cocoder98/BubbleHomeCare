const checklist=['작업 전 상태 확인','분해 및 세척 확인','건조 및 조립 확인','작동 점검 완료'];

function worker() {
    const r = current();
    switch (page) {
        case '로그인':
            return card('기사 로그인 (데모)', `{% include "worker/login.html" %}`);
        case '오늘의 일정':
        case '내 일정':
            return `{% include "worker/schedule.html" %}`;
        case '작업 상세':
            return card('현장 작업', `{% include "worker/jobs/detail.html" %}`);
        case '길 안내':
            return card('방문 주소', `{% include "worker/jobs/directions.html" %}`);
        case '제품 매뉴얼':
            return manual();
        case '작업 체크리스트':
            return card('현장 체크리스트', `{% include "worker/jobs/checklist.html" %}`);
        case '작업 사진':
            return card('작업 전후 사진', `{% include "worker/jobs/photos.html" %}`);
        case '작업 보고서':
            return card('작업 결과', `{% include "worker/jobs/report.html" %}`);
        default:
            return card('결제 확인', `{% include "worker/payment.html" %}`);
    }
}

function toggleCheck(i,on){let r=current();r.checks=on?[...new Set([...r.checks,i])]:r.checks.filter(x=>x!==i);save()}

function finish(){let r=current();if(r.status!=='작업 중'||r.checks.length!==4||r.photos!==2||!val('report').trim())return toast('작업 시작, 체크리스트, 전후 사진, 보고서를 확인하세요');r.report=val('report');r.status='작업 완료';save();go('결제 확인')}
