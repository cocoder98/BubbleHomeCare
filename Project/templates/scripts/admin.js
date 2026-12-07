function admin() {
    const r = current();
    switch (page) {
        case '대시보드':
            return `{% include "admin/dashboard.html" %}`;
        case '예약 목록':
            return card('예약 검색', `{% include "admin/bookings/list.html" %}`);
        case '예약 상세':
            return card('예약 상세', `{% include "admin/bookings/detail.html" %}`);
        case '상담 관리':
            return card('상담 등록', `{% include "admin/support/consultations.html" %}`);
        case '녹음 파일 관리':
            return card('전화 상담 녹음', `{% include "admin/support/recordings.html" %}`);
        case 'AI 상담 분석':
            return card('STT 및 요약 검수', `{% include "admin/support/analysis.html" %}`);
        case '고객 관리':
            return card('고객 목록', `{% include "admin/bookings/customers.html" %}`);
        case '제품 관리':
            return card('제품 마스터', `{% include "admin/catalog/products.html" %}`);
        case '모델 매뉴얼':
            return manual();
        case '가격 정책':
            return card('기본 단가 (예시)', `{% include "admin/catalog/pricing.html" %}`);
        case '기사 관리':
            return card('기사 목록', `{% include "admin/operations/workers.html" %}`);
        case '기사 일정':
            return card('기사별 배정 일정', `{% include "admin/operations/schedule.html" %}`);
        case '경로 관리':
            return card('방문 순서 추천 (시연)', `{% include "admin/operations/routes.html" %}`);
        case '작업 관리':
            return card('작업 보고서', `{% include "admin/operations/jobs.html" %}`);
        case '결제 관리':
            return card('결제 기록', `{% include "admin/billing/payments.html" %}`);
        case '매출 분석':
            return card('결제 완료 매출', `{% include "admin/billing/revenue.html" %}`);
        default:
            return card('알림 및 설정', `{% include "admin/settings.html" %}`);
    }
}

function serviceCardsAdmin(){return Object.entries(prices).map(([k,v])=>`<p>${k} · 예시 모델군 · ${money(v)}</p>`).join('')}

function assign(){let r=current();if(!['예약 확정','배정 완료'].includes(r.status))return toast('예약 확정을 먼저 진행하세요');r.tech=val('tech');r.status=r.tech==='미배정'?'예약 확정':'배정 완료';save();render()}
