let receipt = null;
let bookingBusy = false;
let lookupIdentity = null;
let lookupTimer;
let detailTrigger;
let customerBookings = [];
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
    targets.insertAdjacentHTML('beforeend', bookingTarget(newBookingTarget(), targets.children.length + 1, form.bookingServiceOptions || serviceOptions));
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

const bookingStatusLabels = {
    RECEIVED: '접수', CONFIRMED: '예약 확정', ASSIGNED: '배정 완료',
    EN_ROUTE: '이동 중', ARRIVED: '현장 도착', IN_PROGRESS: '작업 중',
    COMPLETED: '작업 완료', PARTIAL: '부분 완료', UNABLE: '작업 불가', CANCELLED: '취소',
};
function bookingBody(form, booking, original, identity) {
    const fields = new FormData(form);
    const body = new FormData();
    const originalItems = new Map(original?.items.map(item => [item.id, item.recordId]));
    const items = booking.items.map((item, index) => {
        for (const photo of item.photos) body.append(`photos.${index}`, photo);
        return {
            recordId: originalItems.get(item.id), removePhotos: item.removePhotos,
            serviceCode: item.serviceCode || null, label: item.label, modelName: item.model,
        };
    });
    body.set('booking', JSON.stringify({
        customerName: identity?.customerName ?? fields.get('customerName').trim(),
        customerPhone: identity?.customerPhone ?? fields.get('customerPhone'),
        visitAddress: booking.visitAddress,
        visitAddressDetail: fields.get('visitAddressDetail'),
        addressSelectionToken: fields.get('addressSelectionToken') || undefined,
        preferredVisitAt: booking.preferredVisitAt,
        customerNote: booking.customerNote,
        receiptNo: original?.receiptNo, version: original?.version,
        items,
    }));
    return body;
}

async function postBooking(url, body, headers = {}) {
    if (!(body instanceof FormData)) {
        headers['Content-Type'] = 'application/json';
        body = JSON.stringify(body);
    }
    const response = await fetch(url, {
        method: 'POST', body, headers: {...headers, 'X-CSRFToken': dispatchCsrfToken() || ''},
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.message || '예약 정보를 확인해 주세요.');
    return result;
}

function bookingMessage(error) {
    return error instanceof TypeError || error instanceof SyntaxError
        ? '처리 결과를 확인하지 못했습니다. 예약을 조회하거나 같은 내용으로 다시 시도해 주세요.'
        : error.message;
}

async function submitCustomerBooking(event) {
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
    const body = bookingBody(form, booking);
    form.requestKey ??= Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('');
    const progress = form.querySelector('#booking-progress');
    bookingBusy = true;
    form.inert = true;
    form.querySelector('.sticky-actions button').disabled = true;
    progress.textContent = '예약을 접수하고 있습니다.';
    try {
        const result = await postBooking('/api/bookings', body, {'Idempotency-Key': form.requestKey});
        receipt = {...booking, receiptNo: result.receiptNo, status: bookingStatusLabels[result.status] || result.status};
    } catch (error) {
        progress.textContent = bookingMessage(error);
        return;
    } finally {
        form.inert = false;
        form.querySelector('.sticky-actions button').disabled = false;
        bookingBusy = false;
    }
    go('예약');
    document.querySelector('.customer-main h1').focus();
}

async function copyReceipt(button) {
    try {
        await navigator.clipboard.writeText(receipt.receiptNo);
        button.textContent = '복사 완료';
    } catch {
        button.textContent = '접수번호를 선택해 복사해 주세요';
    }
}

function resetCustomerDemo() {
    receipt = null;
    clearBookingLookup();
}

function clearBookingLookup() {
    clearTimeout(lookupTimer);
    lookupIdentity = null;
    customerBookings = [];
    detailTrigger = null;
}

function leaveCustomerPage() {
    if (page === '예약 목록') clearBookingLookup();
    if (page === '예약' && document.querySelector('.customer-main .booking-receipt')) receipt = null;
}

function customerBooking(data) {
    return {
        ...data, status: bookingStatusLabels[data.status] || data.status,
        items: data.items.map((item, index) => newBookingTarget(item.serviceCode, {
            quotedPrice: data.billing?.quote.products?.[index]?.price,
            ...item, photos: Array.from({length: item.photoCount}, (_, i) => ({name: '사진 ' + (i + 1)})),
        })),
    };
}

async function lookupCustomerBookings(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const dialog = form.closest('dialog');
    const identity = {
        customerName: form.elements.name.value.trim(),
        customerPhone: normalizePhone(form.elements.phone.value)
    };
    const status = document.getElementById('lookup-status');
    if (!identity.customerName || !validPhone(identity.customerPhone)) {
        status.textContent = '예약 당시 이름과 휴대폰 번호를 확인해 주세요.';
        return;
    }
    const submit = form.querySelector('button');
    if (submit.disabled) return;
    const request = {};
    dialog.lookupRequest = request;
    submit.disabled = true;
    status.textContent = '조회 중입니다.';
    try {
        const result = await postBooking('/api/bookings/list', identity);
        if (dialog.lookupRequest !== request || !dialog.open || !dialog.isConnected) return;
        customerBookings = result.bookings.map(customerBooking);
        lookupIdentity = identity;
    } catch (error) {
        if (dialog.lookupRequest === request) status.textContent = bookingMessage(error);
        return;
    } finally {
        if (dialog.lookupRequest === request) submit.disabled = false;
    }
    lookupTimer = setTimeout(() => {
        clearBookingLookup();
        document.getElementById('lookup-results').replaceChildren();
        const detail = document.getElementById('booking-detail');
        detail.close();
        detail.replaceChildren();
        document.getElementById('booking-results-status').textContent = '조회 시간이 만료되었습니다. 다시 조회해 주세요.';
    }, 5 * 60 * 1000);
    form.reset();
    dialog.close();
    renderBookingResults();
    document.getElementById('booking-results-status').focus();
}

function bookingTargetSummary(items) {
    const first = items[0];
    const title = targetServiceName(first?.serviceCode) || first?.label || '작업 대상';
    return esc(title) + (items.length > 1 ? ` 외 ${items.length - 1}` : '');
}

function bookingBoard(bookings) {
    return `{% include "customer/booking/results.html" %}`;
}

function renderBookingResults() {
    const bookings = customerBookings;
    document.getElementById('booking-results-status').textContent = bookings.length
        ? `예약 ${bookings.length}건을 찾았습니다.` : '표시할 예약이 없습니다. 입력 정보를 확인해 주세요.';
    document.getElementById('lookup-results').innerHTML = bookingBoard(bookings);
}

function openBookingIdentity() {
    clearBookingLookup();
    document.getElementById('lookup-results').replaceChildren();
    document.getElementById('booking-results-status').textContent = '';
    const dialog = document.getElementById('booking-identity');
    dialog.lookupRequest = null;
    dialog.querySelector('form button').disabled = false;
    dialog.querySelector('form').reset();
    document.getElementById('lookup-status').textContent = '';
    dialog.showModal();
}

function openBookingDetail(receiptNo) {
    const booking = customerBookings.find(entry => entry.receiptNo === receiptNo);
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
    const canEdit = booking.status === '접수' && !booking.confirmedVisitAt;
    const detail = `<dl class="customer-details">
        <dt>작업 대상</dt><dd><ul class="target-summary">${targetDetails(booking.items)}</ul></dd>
        <dt>희망 일정</dt><dd>${dateLabel(booking.preferredVisitAt)}</dd>
        <dt>확정 일정</dt><dd>${dateLabel(booking.confirmedVisitAt)}</dd>
        <dt>방문 주소</dt><dd>${esc(booking.visitAddress)}</dd>
        ${booking.visitAddressDetail ? `<dt>상세 주소</dt><dd>${esc(booking.visitAddressDetail)}</dd>` : ''}
        <dt>요청사항</dt><dd>${esc(booking.customerNote) || '없음'}</dd>
    </dl>`;
    dialog.innerHTML = `{% include "customer/booking/detail.html" %}`;
    if (!editing) bindCustomerPhotos(dialog, booking);
    dialog.querySelector('[data-close]').onclick = () => dialog.close();
    dialog.querySelector('[data-edit]')?.addEventListener('click', () => renderBookingDetail(booking, true));
    dialog.querySelector('[data-cancel]')?.addEventListener('click', () => renderBookingDetail(booking));
    dialog.querySelector('[data-support]')?.addEventListener('click', () => go('상담'));
    dialog.querySelector('[data-withdraw]')?.addEventListener('click', () => {
        if (confirm('이 예약을 취소하시겠습니까?')) changeCustomerBooking(booking);
    });
    const form = dialog.querySelector('form');
    if (form) {
        form.bookingServiceOptions = serviceOptions;
        form.onsubmit = event => {
            event.preventDefault();
            changeCustomerBooking(booking, form);
        };
    }
    if (dialog.open) dialog.querySelector(editing ? 'legend' : '#booking-detail-title').focus();
}

async function changeCustomerBooking(booking, form) {
    if (bookingBusy || !lookupIdentity) return;
    const dialog = document.getElementById('booking-detail');
    const identity = lookupIdentity;
    let body = {...identity, receiptNo: booking.receiptNo, version: booking.version};
    if (form) {
        const updated = readBooking(form, [], booking.visitAddress);
        if (!updated) return;
        body = bookingBody(form, updated, booking, identity);
    }
    bookingBusy = true;
    dialog.inert = true;
    dialog.oncancel = event => event.preventDefault();
    try {
        const result = await postBooking(form ? '/api/bookings/update' : '/api/bookings/cancel', body);
        if (lookupIdentity !== identity) return;
        Object.assign(booking, customerBooking(result));
        renderBookingResults();
        renderBookingDetail(booking);
        dialog.querySelector('#detail-status').textContent = form ? '변경 사항을 저장했습니다.' : '예약이 취소되었습니다.';
    } catch (error) {
        if (lookupIdentity === identity) dialog.querySelector('.form-error, #detail-status').textContent = bookingMessage(error);
    } finally {
        bookingBusy = false;
        dialog.inert = false;
        dialog.oncancel = null;
    }
}
