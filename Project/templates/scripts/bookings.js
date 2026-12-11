let receipt = null;
let bookingBusy = false;
let lookupIdentity = null;
let lookupTimer;
let detailTrigger;
let requestedReceipt = null;
const demoBookings = [];
const normalizePhone = phone => phone.replace(/\D/g, '');
const validPhone = phone => /^01[016789]\d{7,8}$/.test(normalizePhone(phone));
const demoDelay = () => new Promise(resolve => setTimeout(resolve, 350));
const dateLabel = value => value ? esc(value.replace('T', ' ')) : '미확정';

let nextBookingTargetId = 0;

function targetPrice(item) {
    return item.quotedPrice == null ? '상담 후 안내' : money(item.quotedPrice);
}

function targetServiceName(serviceCode) {
    return serviceOptions.find(option => option.code === serviceCode)?.name;
}

function targetDetails(items) {
    return items.map((item, index) => {
        const title = [item.serviceName || targetServiceName(item.serviceCode), item.label, item.model].filter(Boolean).map(esc).join(' · ');
        const photos = item.photos.map(photo => esc(photo.name)).join(', ');
        return `<li><strong>대상 ${index + 1}${title ? ' · ' + title : ''}</strong>
            <div>대상별 가격 ${targetPrice(item)}</div>
            ${photos ? `<div>첨부 사진 ${photos}</div>` : ''}</li>`;
    }).join('');
}

function bookingTargets(items, services) {
    return `<div class="booking-targets">${items.map((item, index) => bookingTarget(item, index + 1, services)).join('')}</div>
        <div class="customer-actions"><button type="button" class="add-target" onclick="addBookingTarget(this)">대상 추가</button></div>
        <p class="form-error" role="alert"></p>`;
}

function bookingTarget(item, number, services) {
    const service = item.serviceName || targetServiceName(item.serviceCode);
    const id = 'target-' + item.id;
    const photos = item.photos.map(photo => esc(photo.name)).join(', ');
    return `<fieldset class="booking-item" data-target-id="${item.id}" data-service-code="${esc(item.serviceCode)}">
        <legend><span class="target-number">대상 ${number}</span>${service ? ' · ' + esc(service) : ''}</legend>
        ${services ? `<label for="${id}-service">서비스 (선택)</label>
            <select id="${id}-service" class="target-service">
                <option value="">서비스 미지정</option>
                ${services.map(option => `<option value="${esc(option.code)}"${option.code === item.serviceCode ? ' selected' : ''}>${esc(option.name)}</option>`).join('')}
            </select>` : ''}
        <label for="${id}-label">대상을 구분할 이름 (선택)</label>
        <input id="${id}-label" class="target-label" maxlength="100" placeholder="예: 거실 에어컨, 세탁실 세탁기" value="${esc(item.label)}">
        <label for="${id}-model">모델명 (선택)</label>
        <input id="${id}-model" class="item-model" maxlength="100" value="${esc(item.model)}">
        <p class="target-price">대상별 가격 ${targetPrice(item)}</p>
        ${photos ? `<p>기존 첨부 사진 ${photos}</p>
            <label class="check"><input class="remove-photos" type="checkbox">기존 사진 제외</label>` : ''}
        <label for="${id}-photos">제품 사진 ${photos ? '추가 ' : ''}(선택)</label>
        <input id="${id}-photos" class="target-photos" type="file" multiple accept="image/*">
        {% include "customer/catalog/model-finder.html" %}
        <div class="customer-actions"><button type="button" onclick="removeBookingTarget(this)">대상 삭제</button></div>
    </fieldset>`;
}

function newBookingTarget(serviceCode = '', values = {}) {
    return {id: ++nextBookingTargetId, serviceCode, label: '', model: '', quotedPrice: null, photos: [], ...values};
}

function numberBookingTargets(form) {
    form.querySelectorAll('.target-number').forEach((label, index) => {
        label.textContent = `대상 ${index + 1}`;
    });
}

function addBookingTarget(button) {
    const form = button.form;
    const targets = form.querySelector('.booking-targets');
    targets.insertAdjacentHTML('beforeend', bookingTarget(newBookingTarget(), targets.children.length + 1, form.bookingServiceOptions));
    form.querySelector('.form-error').textContent = '';
    targets.lastElementChild.querySelector('.target-service, .target-label').focus();
}

function removeBookingTarget(button) {
    const form = button.form;
    const row = button.closest('[data-target-id]');
    const next = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    numberBookingTargets(form);
    (next?.querySelector('.target-label') || form.querySelector('.add-target')).focus();
}

function visitFields(booking, requesting, prefix = '', admin = false) {
    const [date, time] = (booking?.preferredVisitAt || '').split('T');
    const addressSearchUrl = admin ? '{% url "admin_booking_address_search" %}' : '{% url "customer_booking_address_search" %}';
    return `<fieldset><legend>방문 정보</legend>
        <p>희망 일정은 방문 요청 시간입니다. 관리자가 확인한 뒤 일정이 확정됩니다.</p>
        ${requesting ? `<label for="${prefix}customer-name">고객명</label>
            <input id="${prefix}customer-name" name="customerName" maxlength="100" autocomplete="name" value="${esc(booking?.customerName)}" required>
            <label for="${prefix}customer-phone">휴대폰 번호</label>
            <input id="${prefix}customer-phone" name="customerPhone" type="tel" autocomplete="tel" value="${esc(booking?.customerPhone)}" required>` : ''}
        <label for="${prefix}visit-address">방문 주소 <small class="booking-address-readonly">직접 입력 불가</small></label>
        <div class="booking-address-search-query">
            <input id="${prefix}visit-address" name="visitAddress" maxlength="300" value="${esc(booking?.visitAddress)}"
                readonly placeholder="검색 결과에서 주소를 선택해 주세요">
            <button type="button" data-address-open="${addressSearchUrl}" aria-haspopup="dialog" aria-controls="booking-address-dialog">주소 검색</button>
            <input type="hidden" name="addressSelectionToken">
        </div>
        <label for="${prefix}visit-address-detail">상세 주소 (선택)</label>
        <input id="${prefix}visit-address-detail" name="visitAddressDetail" maxlength="200"
            value="${esc(booking?.visitAddressDetail)}" placeholder="동·호수, 층 등">
        <div class="grid visit-time">
            <div><label for="${prefix}visit-date">희망 날짜</label><input id="${prefix}visit-date" name="date" type="date" required value="${esc(date)}"></div>
            <div><label for="${prefix}visit-time">희망 시간 (한국 시간)</label><input id="${prefix}visit-time" name="time" type="time" required value="${esc(time)}"></div>
        </div>
        <label for="${prefix}customer-note">요청사항 (선택)</label>
        <textarea id="${prefix}customer-note" name="customerNote" maxlength="4000">${esc(booking?.customerNote)}</textarea>
    </fieldset>`;
}

function readBooking(form, originalItems = [], originalAddress) {
    const targets = [...form.querySelectorAll('[data-target-id]')];
    const error = form.querySelector('.form-error');
    const fields = new FormData(form);
    const address = fields.get('visitAddress').trim();
    if (!address || (address !== originalAddress && !fields.get('addressSelectionToken'))) {
        error.textContent = '주소 검색 결과에서 방문 주소를 선택해 주세요.';
        form.querySelector('[data-address-open]').focus();
        return null;
    }
    if (!targets.length) {
        error.textContent = '작업 대상을 한 대 이상 추가해 주세요.';
        form.querySelector('.add-target').focus();
        return null;
    }
    for (const field of form.querySelectorAll('input[required][type="text"], input[required]:not([type])')) {
        if (field.value.trim()) continue;
        error.textContent = field.labels[0].textContent + '을 입력해 주세요.';
        field.focus();
        return null;
    }
    error.textContent = '';
    return {
        items: targets.map(row => {
            const id = Number(row.dataset.targetId);
            const original = originalItems.find(item => item.id === id);
            const removePhotos = row.querySelector('.remove-photos')?.checked ?? false;
            const photos = removePhotos ? [] : original?.photos || [];
            const model = row.querySelector('.item-model').value.trim();
            return {
                id, serviceCode: row.querySelector('.target-service')?.value ?? row.dataset.serviceCode,
                label: row.querySelector('.target-label').value.trim(),
                model,
                quotedPrice: model === original?.model ? original.quotedPrice : null,
                photos: [...photos, ...row.querySelector('.target-photos').files], removePhotos
            };
        }),
        visitAddress: address,
        visitAddressDetail: fields.get('visitAddressDetail').trim(),
        preferredVisitAt: fields.get('date') + 'T' + fields.get('time'),
        customerNote: fields.get('customerNote').trim()
    };
}

async function submitDemoBooking(event) {
    event.preventDefault();
    if (bookingBusy) return;
    const form = event.currentTarget;
    const booking = readBooking(form);
    if (!booking) return;
    if (!validPhone(form.elements.customerPhone.value)) {
        form.querySelector('.form-error').textContent = '휴대폰 번호를 확인해 주세요.';
        form.elements.customerPhone.focus();
        return;
    }
    const fields = new FormData(form);
    const pendingFields = form.querySelectorAll('fieldset, button[type="submit"], .sticky-actions button');
    bookingBusy = true;
    pendingFields.forEach(field => field.disabled = true);
    form.querySelector('#booking-progress').textContent = '예약을 접수하고 있습니다.';
    await demoDelay();
    receipt = {
        ...booking, receiptNo: 'DEMO-' + String(demoBookings.length + 1).padStart(4, '0'),
        customerName: fields.get('customerName').trim(),
        phone: normalizePhone(fields.get('customerPhone')),
        status: '접수', version: 1
    };
    demoBookings.unshift(receipt);
    bookingBusy = false;
    go('예약');
    document.querySelector('.customer-main h1').focus();
}

function sampleBookings() {
    const sample = {
        customerName: '예시고객', phone: '01000000000', visitAddress: '서울시 예시로 10',
        customerNote: '방문 전 연락 부탁드립니다.', version: 1
    };
    return [
        {...sample, receiptNo: '108', status: '접수', preferredVisitAt: '2026-12-12T15:00',
            items: [
                newBookingTarget('AC_WALL', {label: '거실', model: '시연 모델 A', quotedPrice: 70000}),
                newBookingTarget('AC_WALL', {label: '안방', model: '시연 모델 B', quotedPrice: 90000}),
                newBookingTarget('WASHING_MACHINE')
            ]},
        {...sample, receiptNo: '107', status: '일정 확정', preferredVisitAt: '2026-12-11T10:00',
            confirmedVisitAt: '2026-12-11T14:00', items: [newBookingTarget('AC_WALL', {model: '시연 모델 A', quotedPrice: 70000})]},
        ...[
            ['106', 'WASHING_MACHINE', '2026-12-10', '접수'],
            ['105', 'AC_STAND', '2026-12-09', '일정 확정'],
            ['104', 'AC_WALL', '2026-12-16', '일정 확정'],
            ['103', 'WASHING_MACHINE', '2026-12-17', '접수'],
            ['102', 'AC_SYSTEM', '2026-12-18', '일정 확정'],
            ['101', 'AC_STAND', '2026-12-19', '일정 확정']
        ].map(([receiptNo, serviceCode, preferredVisitAt, status]) => ({
            ...sample, receiptNo, preferredVisitAt, status,
            confirmedVisitAt: status === '일정 확정' ? preferredVisitAt : '',
            items: [newBookingTarget(serviceCode)]
        }))
    ];
}

let examples = sampleBookings();

function previewBookingBoard() {
    return bookingBoard(examples, false);
}

function resetCustomerDemo() {
    receipt = null;
    demoBookings.length = 0;
    examples = sampleBookings();
}

function leaveCustomerPage() {
    if (page === '예약 목록') {
        clearTimeout(lookupTimer);
        lookupIdentity = null;
        detailTrigger = null;
        requestedReceipt = null;
    }
}

function lookupDemoBookings(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const identity = {
        name: form.elements.name.value.trim(),
        phone: normalizePhone(form.elements.phone.value)
    };
    const status = document.getElementById('lookup-status');
    if (!identity.name || !validPhone(identity.phone)) {
        status.textContent = '예약 당시 이름과 휴대폰 번호를 확인해 주세요.';
        return;
    }
    const selected = requestedReceipt;
    const bookings = matchingBookings(identity);
    if (!bookings.length || (selected && !bookings.some(booking => booking.receiptNo === selected))) {
        status.textContent = '예약을 표시할 수 없습니다. 예약 당시 입력 정보를 확인해 주세요.';
        return;
    }
    lookupIdentity = identity;
    requestedReceipt = null;
    clearTimeout(lookupTimer);
    lookupTimer = setTimeout(() => {
        lookupIdentity = null;
        detailTrigger = null;
        document.getElementById('lookup-results').innerHTML = previewBookingBoard();
        const dialog = document.getElementById('booking-detail');
        if (dialog.open) dialog.close();
        dialog.replaceChildren();
        document.getElementById('booking-results-status').textContent = '조회 시간이 만료되었습니다. 다시 조회해 주세요.';
        if (!document.getElementById('booking-identity').open) {
            document.getElementById('find-my-bookings').focus();
        }
    }, 5 * 60 * 1000);
    form.closest('dialog').close('verified');
    renderBookingResults();
    if (selected) openBookingDetail(selected);
    else document.getElementById('booking-results-status').focus();
}

function matchingBookings(identity = lookupIdentity) {
    if (!identity) return [];
    return [...demoBookings, ...examples].filter(booking =>
        booking.customerName === identity.name && booking.phone === identity.phone);
}

function bookingTargetSummary(items, showLabels) {
    const first = items[0];
    const title = targetServiceName(first?.serviceCode) || (showLabels ? first?.label : '') || '작업 대상';
    return esc(title) + (items.length > 1 ? ` 외 ${items.length - 1}` : '');
}

function bookingBoard(bookings, verified) {
    return `{% include "customer/booking/results.html" %}`;
}

function renderBookingResults() {
    const bookings = matchingBookings();
    document.getElementById('booking-results-status').textContent = bookings.length
        ? `예약 ${bookings.length}건을 찾았습니다.` : '표시할 예약이 없습니다. 입력 정보를 확인해 주세요.';
    document.getElementById('lookup-results').innerHTML = bookingBoard(bookings, true);
}

function selectBookingRow(trigger) {
    const receiptNo = trigger.dataset.receipt;
    if (lookupIdentity) {
        openBookingDetail(receiptNo);
        return;
    }
    openBookingIdentity(receiptNo);
}

function openBookingIdentity(receiptNo = null) {
    const dialog = document.getElementById('booking-identity');
    requestedReceipt = receiptNo;
    dialog.returnValue = '';
    dialog.querySelector('form').reset();
    document.getElementById('lookup-status').textContent = '';
    document.getElementById('lookup-selection').textContent = receiptNo ? `접수번호 ${receiptNo}` : '';
    dialog.showModal();
}

function handleBookingIdentityClose(dialog) {
    if (dialog.returnValue === 'verified') return;
    const trigger = [...document.querySelectorAll('[data-receipt]')]
        .find(button => button.dataset.receipt === requestedReceipt);
    requestedReceipt = null;
    (trigger || document.getElementById('find-my-bookings')).focus({preventScroll: true});
}

function openBookingDetail(receiptNo) {
    const booking = matchingBookings().find(entry => entry.receiptNo === receiptNo);
    if (!booking) return false;
    detailTrigger = booking.receiptNo;
    renderBookingDetail(booking);
    document.getElementById('booking-detail').showModal();
    return true;
}

function restoreBookingFocus() {
    const trigger = [...document.querySelectorAll('[data-receipt]')].find(button => button.dataset.receipt === detailTrigger);
    trigger?.focus({preventScroll: true});
}

function renderBookingDetail(booking, editing = false) {
    const dialog = document.getElementById('booking-detail');
    const canEdit = booking.status === '접수';
    const detail = `<dl class="customer-details">
        <dt>작업 대상</dt><dd><ul class="target-summary">${targetDetails(booking.items)}</ul></dd>
        <dt>희망 일정</dt><dd>${dateLabel(booking.preferredVisitAt)}</dd>
        <dt>확정 일정</dt><dd>${dateLabel(booking.confirmedVisitAt)}</dd>
        <dt>방문 주소</dt><dd>${esc(booking.visitAddress)}</dd>
        ${booking.visitAddressDetail ? `<dt>상세 주소</dt><dd>${esc(booking.visitAddressDetail)}</dd>` : ''}
        <dt>요청사항</dt><dd>${esc(booking.customerNote) || '없음'}</dd>
    </dl>`;
    dialog.innerHTML = `{% include "customer/booking/detail.html" %}`;
    dialog.querySelector('[data-close]').onclick = () => dialog.close();
    dialog.querySelector('[data-edit]')?.addEventListener('click', () => renderBookingDetail(booking, true));
    dialog.querySelector('[data-cancel]')?.addEventListener('click', () => renderBookingDetail(booking));
    dialog.querySelector('[data-support]')?.addEventListener('click', () => go('상담'));
    const version = booking.version;
    const form = dialog.querySelector('form');
    if (form) {
        form.addEventListener('submit', event => saveDemoBooking(event, booking.receiptNo, version));
    }
    if (dialog.open) dialog.querySelector(editing ? 'legend' : '#booking-detail-title').focus();
}

function saveDemoBooking(event, receiptNo, version) {
    event.preventDefault();
    const form = event.currentTarget;
    const booking = matchingBookings().find(entry => entry.receiptNo === receiptNo);
    const status = form.querySelector('.form-error');
    if (!booking || booking.status !== '접수') {
        status.textContent = '변경할 수 없습니다. 인증 상태와 예약 상태를 확인해 주세요.';
        return;
    }
    if (booking.version !== version) {
        status.textContent = '예약이 변경되었습니다. 수정 취소 후 최신 정보를 확인해 주세요.';
        return;
    }
    const updated = readBooking(form, booking.items, booking.visitAddress);
    if (!updated) return;
    Object.assign(booking, updated, {version: version + 1});
    renderBookingResults();
    renderBookingDetail(booking);
    document.getElementById('detail-status').textContent = '변경 사항을 저장했습니다.';
}
