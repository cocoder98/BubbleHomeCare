let receipt = null;
let bookingKey = null;
let bookingBusy = false;
const dateLabel = value => value ? esc(value.replace('T', ' ')) : '미확정';
const statusLabel = status => esc(status === 'RECEIVED' ? '접수' : status);

function bookingForm() {
    if (!serviceOptions.length) return unavailableServices();
    bookingKey = null;
    return `{% include "customer/booking/request.html" %}`;
}

function toggleBookingItem(choice) {
    const details = choice.closest('[data-item]').querySelector('.item-details');
    details.hidden = !choice.checked;
    const quantity = details.querySelector('.item-quantity');
    quantity.disabled = !choice.checked;
    quantity.required = choice.checked;
    const photos = details.querySelector('.item-photos');
    photos.disabled = !choice.checked;
    if (!choice.checked) photos.value = '';
}

async function book(event) {
    event.preventDefault();
    if (bookingBusy) return;
    const form = event.currentTarget;
    const message = form.querySelector('#booking-message');
    const selectedItems = [...form.querySelectorAll('[data-item]')].filter(row => row.querySelector('.item-choice').checked);
    if (!selectedItems.length) {
        message.textContent = '서비스를 하나 이상 선택해 주세요.';
        return;
    }
    const items = selectedItems.map(row => ({
        serviceCode: row.dataset.item, quantity: Number(row.querySelector('.item-quantity').value)
    }));
    const body = new FormData();
    body.append('booking', new Blob([JSON.stringify({
        customerName: val('name'), customerPhone: val('phone'), visitAddress: val('address'),
        preferredVisitAt: val('date') + 'T' + val('time') + ':00', customerNote: val('note'), items
    })], {type: 'application/json'}));
    for (const row of selectedItems) {
        for (const photo of row.querySelector('.item-photos').files) body.append('photos.' + row.dataset.item, photo);
    }
    const fields = form.querySelector('#booking-fields');
    bookingBusy = fields.disabled = true;
    message.textContent = '예약을 접수하고 있습니다.';
    try {
        bookingKey ||= Array.from(crypto.getRandomValues(new Uint8Array(16)),
            byte => byte.toString(16).padStart(2, '0')).join('');
        const response = await fetch('/api/bookings', {method:'POST', headers:{'Idempotency-Key':bookingKey}, body});
        if (!response.ok) throw new Error(await apiMessage(response));
        receipt = await response.json();
        bookingBusy = false;
        go('신청 완료');
    } catch (error) {
        message.textContent = error.message || '예약 접수에 실패했습니다. 다시 시도해 주세요.';
    } finally {
        bookingBusy = fields.disabled = false;
    }
}

async function apiMessage(response) {
    const fallback = {400:'입력값과 사진을 확인해 주세요.', 404:'일치하는 예약이 없습니다.',
        409:'같은 요청 키로 다른 내용이 접수되었습니다. 내용을 수정한 뒤 다시 시도해 주세요.',
        413:'첨부 용량을 줄여 주세요.', 429:'조회 횟수를 초과했습니다. 잠시 뒤 다시 시도해 주세요.'};
    const error = await response.json().catch(() => ({}));
    return error.message || fallback[response.status] || '서버 요청에 실패했습니다. 다시 시도해 주세요.';
}

function bookingSummary(result) {
    return `<p><span class="tag">${statusLabel(result.status)}</span> <strong>${esc(result.receiptNo)}</strong></p>
        <ul>${result.items.map(item => `<li>${esc(item.name)} ${esc(item.quantity)}대</li>`).join('')}</ul>`;
}

async function copyReceipt() {
    try {
        await navigator.clipboard.writeText(receipt.receiptNo);
        toast('접수번호를 복사했습니다.');
    } catch {
        toast('접수번호를 선택해 직접 복사해 주세요.');
    }
}

async function submitLookup(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const result = form.querySelector('#result');
    const button = form.querySelector('button');
    button.disabled = true;
    result.textContent = '예약을 조회하고 있습니다.';
    try {
        const response = await fetch('/api/bookings/lookup', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({receiptNo:val('lookup'), customerPhone:val('lookupPhone')})});
        if (!response.ok) throw new Error(await apiMessage(response));
        const booking = await response.json();
        result.innerHTML = `${bookingSummary(booking)}<p>희망 일정 ${dateLabel(booking.preferredVisitAt)}</p>
            <p>확정 일정 ${dateLabel(booking.confirmedVisitAt)}</p>`;
    } catch (error) {
        result.textContent = error.message || '조회에 실패했습니다. 다시 시도해 주세요.';
    } finally {
        button.disabled = false;
    }
}
