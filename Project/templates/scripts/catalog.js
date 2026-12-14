let serviceOptions = [
    {code: 'AC_WALL', name: '벽걸이 에어컨', scope: '필터, 커버, 열교환기 세척', prep: '실내기 아래 가구와 물건을 옮겨 주세요.', check: '실내기가 높거나 접근 공간이 좁으면 알려 주세요.'},
    {code: 'AC_STAND', name: '스탠드 에어컨', scope: '필터, 커버, 송풍부 세척', prep: '제품 주변에 작업 공간을 확보해 주세요.', check: '빌트인 제품이나 이동이 어려운 가구가 있으면 알려 주세요.'},
    {code: 'AC_SYSTEM', name: '시스템 에어컨', scope: '필터, 패널, 열교환기 세척', prep: '실내기 아래 공간을 비워 주세요.', check: '천장 높이와 실내기 대수를 알려 주세요.'},
    {code: 'WASHING_MACHINE', name: '세탁기', scope: '세탁조와 분리 가능한 부품 세척', prep: '세탁물을 비우고 급수·배수 주변을 정리해 주세요.', check: '건조기가 위에 설치되어 있거나 빌트인 구조라면 알려 주세요.'}
];

async function loadServices() {
    chatRequest(chatApi).then(result => {
        applyChatGuides(result.guides);
        if (role === 'customer' && ['홈', '서비스 설명'].includes(page)) render();
    }).catch(() => {
        // The previous catalog is available when the local chatbot is disabled.
    });
    try {
        const response = await fetch('/api/services');
        if (!response.ok) return;
        const catalog = await response.json();
        serviceOptions = serviceOptions.map(service => ({
            ...service, basePrice: catalog.find(option => option.code === service.code)?.basePrice
        }));
        if (role === 'customer' && page === '서비스 설명') {
            document.querySelectorAll('[data-service-price]').forEach(price => {
                price.textContent = servicePrice(serviceOptions.find(service => service.code === price.dataset.servicePrice));
            });
        }
    } catch {
        // The preview can display the catalog while prices are unavailable.
    }
}

function applyChatGuides(guides) {
    serviceOptions = serviceOptions.map(service => {
        const guide = guides.find(entry => entry.code === service.code);
        return guide ? {...service, scope: guide.scope, prep: guide.preparation, basePrice: guide.basePrice} : service;
    });
}

function servicePrice(service) {
    return service?.basePrice == null ? '상담 후 안내' : money(service.basePrice);
}

function showService(code) {
    go('서비스 설명');
    const section = document.getElementById(code);
    section?.focus({preventScroll: true});
    section?.scrollIntoView({block: 'start'});
}

function startBooking(code, quantity = 1, visit = {}, variant = '') {
    if (bookingBusy) return;
    selectedService = code;
    receipt = null;
    go('예약');
    const form = document.querySelector('.booking-form');
    if (!form) return;
    if (visit.date) form.elements.date.value = visit.date;
    if (visit.time) form.elements.time.value = visit.time;
    const targets = form.querySelector('.booking-targets');
    if (code && targets) {
        if (variant) targets.querySelector('.target-label').value = variant;
        for (let number = 2; number <= quantity; number++) {
            targets.insertAdjacentHTML('beforeend', bookingTarget(newBookingTarget(code, {label: variant}), number));
        }
    }
}
