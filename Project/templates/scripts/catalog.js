let serviceOptions = [];
let servicesError = '';
const localBookingUrl = 'http://127.0.0.1:8000/';

const servicePrice = service => service?.basePrice == null ? '가격 미확정' : money(service.basePrice);

async function loadServices() {
    if (location.protocol === 'file:') return;
    try {
        const response = await fetch('/api/services');
        if (!response.ok) throw new Error();
        serviceOptions = await response.json();
        servicesError = '';
        draft.type ||= serviceOptions[0]?.code ?? '';
    } catch {
        servicesError = '예약 서버에서 서비스 목록을 불러오지 못했습니다. 서버 주소와 실행 상태를 확인해 주세요.';
    }
    if (role === 'customer' && ['홈', '서비스 안내', '가격 안내', '견적 신청', '예약 신청'].includes(page)) render();
}

function unavailableServices() {
    if (location.protocol === 'file:') {
        return `<p>예약 서비스는 서버에서 불러옵니다. <a href="${localBookingUrl}">예약 서버에서 화면 열기</a></p>`;
    }
    return servicesError
        ? `<p role="alert">${servicesError}</p>${btn('다시 불러오기', 'loadServices()')}`
        : '<p>신청 가능한 서비스 목록을 확인 중이거나 현재 신청 가능한 서비스가 없습니다.</p>';
}

function serviceCards() {
    if (!serviceOptions.length) return unavailableServices();
    return `{% include "customer/catalog/services.html" %}`;
}

function estimateForm() {
    if (!serviceOptions.length) return unavailableServices();
    const service = serviceOptions.find(option => option.code === draft.type);
    return `{% include "customer/catalog/estimate.html" %}`;
}

function calculate() {
    draft.type = val('type');
    draft.qty = Number(val('qty'));
    candidate = val('model');
    const service = serviceOptions.find(option => option.code === draft.type);
    document.getElementById('estimate').textContent = service?.basePrice == null
        ? '가격 미확정' : money(service.basePrice * draft.qty);
}
