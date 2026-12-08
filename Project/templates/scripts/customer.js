function customer() {
    switch (page) {
        case '서비스 설명':
            return `{% include "customer/catalog/services.html" %}`;
        case '예약':
            return receipt
                ? `{% include "customer/booking/confirmation.html" %}`
                : `{% include "customer/booking/request.html" %}`;
        case '예약 목록':
            return `{% include "customer/booking/lookup.html" %}`;
        case '상담':
            return `{% include "customer/support/chat.html" %}`;
        case '작업 전후':
            return `{% include "customer/support/gallery.html" %}`;
        default:
            return `{% include "customer/home.html" %}`;
    }
}

const answers = {
    '가격': '확정된 단가는 서비스 설명에서 확인할 수 있습니다.',
    '청소 범위': '제품별 청소 범위는 서비스 설명에 나와 있습니다.',
    '준비 사항': '제품 주변에 작업 공간을 확보해 주세요. 제품별 준비 사항은 서비스 설명에서 확인할 수 있습니다.',
    '예약 변경': '예약 목록에서 본인 확인 후 접수 상태의 예약을 변경할 수 있습니다. 확정된 일정은 상담이 필요합니다.'
};

function chatSend(message) {
    const question = message.trim();
    if (!question) return;
    const answer = Object.entries(answers).find(([topic]) => question.includes(topic))?.[1];
    const log = document.getElementById('chat-log');
    log.insertAdjacentHTML('beforeend', `<p><strong>고객</strong> ${esc(question)}</p>
        <p><strong>버블홈케어</strong> ${answer || '상담원 연결 안내를 확인해 주세요.'}
        ${answer ? '' : '<a href="#direct-support">상담원 연결</a>'}</p>`);
    document.getElementById('message').value = '';
}

function preview(input, id) {
    const target = document.getElementById(id);
    target.replaceChildren();
    if (!input.files[0]) return;
    const img = document.createElement('img');
    const url = URL.createObjectURL(input.files[0]);
    img.onload = img.onerror = () => URL.revokeObjectURL(url);
    img.src = url;
    img.alt = '선택한 사진 미리보기';
    img.className = 'photo-preview';
    target.append(img);
}

async function findModel(button) {
    const finder = button.closest('.model-finder');
    const input = finder.querySelector('input[type="file"]');
    const mode = finder.querySelector('select').value;
    const model = finder.closest('[data-target-id]').querySelector('.item-model');
    const status = finder.querySelector('[role="status"]');
    const candidates = finder.querySelector('.model-candidates');
    candidates.replaceChildren();
    if (!input.files.length) {
        status.textContent = '본체 또는 라벨 사진을 선택해 주세요.';
        input.focus();
        return;
    }
    button.disabled = true;
    status.textContent = '사진을 분석하고 있습니다.';
    await demoDelay();
    button.disabled = false;
    if (mode === 'error' || !input.files[0]?.type.startsWith('image/')) {
        status.textContent = '사진 처리에 실패했습니다. 다시 시도하거나 모델명을 직접 입력해 주세요.';
    } else if (mode === 'empty') {
        status.textContent = '후보 모델을 찾지 못했습니다. 모델명을 직접 입력하거나 비워 두세요.';
    } else {
        status.textContent = '예시 후보를 선택해 주세요.';
        for (const name of ['시연 모델 A', '시연 모델 B']) {
            const choice = document.createElement('button');
            choice.type = 'button';
            choice.textContent = name;
            choice.onclick = () => {
                model.value = name;
                status.textContent = name + '을 반영했습니다.';
                model.focus();
            };
            candidates.append(choice);
        }
    }
}

function filterWorkCases(filter) {
    const example = document.getElementById('sample-case');
    const service = filter.options[filter.selectedIndex].text;
    example.hidden = Boolean(filter.value && filter.value !== example.dataset.service);
    document.getElementById('case-empty').textContent = filter.value
        ? service + '의 공개 작업 사례가 없습니다.' : '등록된 공개 작업 사례가 없습니다.';
}
