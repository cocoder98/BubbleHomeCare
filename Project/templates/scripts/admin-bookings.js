function adminBookingFields(booking, prefix = '') {
    return `{% include "admin/bookings/editor-fields.html" %}`;
}

function loadAdminBookingDirectory() {
    const directory = document.getElementById('admin-booking-directory');
    const find = suffix => directory.querySelector('#admin-booking-' + suffix);
    const status = find('list-status');
    const results = find('list-results');
    const rows = find('list-rows');
    const previous = find('previous');
    const next = find('next');
    const pagination = find('pagination');
    const pageNumber = find('page');
    const add = find('new');
    const dialog = find('new-dialog');
    const detailDialog = find('detail-dialog');
    const form = dialog.querySelector('form');
    const error = find('new-error');
    const cancel = find('cancel');
    const save = find('save');
    const statusLabels = {
        RECEIVED: '접수', CONFIRMED: '예약 확정', ASSIGNED: '배정 완료',
        COMPLETED: '작업 완료', CANCELLED: '취소',
    };
    let currentPage = 1;
    let lastPage = 1;
    let requestKey;

    function bookingBody(form, booking, original) {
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
            customerName: fields.get('customerName').trim(),
            customerPhone: fields.get('customerPhone'),
            visitAddress: booking.visitAddress,
            visitAddressDetail: fields.get('visitAddressDetail'),
            addressSelectionToken: fields.get('addressSelectionToken') || undefined,
            preferredVisitAt: booking.preferredVisitAt,
            customerNote: booking.customerNote,
            version: original?.version,
            items,
        }));
        return body;
    }

    function renderDetail(data, url, editing = false, message = '') {
        const booking = {
            ...data,
            status: statusLabels[data.status] ?? data.status,
            items: data.items.map(item => newBookingTarget(item.serviceCode || '', {
                ...item,
                photos: item.photoIds.map((_, index) => ({name: `사진 ${index + 1}`})),
            })),
        };
        detailDialog.innerHTML = `{% include "admin/bookings/detail.html" %}`;
        if (!editing) {
            detailDialog.querySelector('[data-close]').onclick = () => detailDialog.close();
            const edit = detailDialog.querySelector('[data-edit]');
            if (edit) edit.onclick = () => renderDetail(data, url, true);
            detailDialog.querySelector('#detail-status').textContent = message;
            detailDialog.querySelector('#booking-detail-title').focus();
            return;
        }
        const editForm = detailDialog.querySelector('form');
        editForm.bookingServiceOptions = booking.services;
        const editCancel = editForm.querySelector('[data-cancel]');
        const editSave = editForm.querySelector('button[type="submit"]');
        const editError = editForm.querySelector('[data-edit-error]');
        editCancel.onclick = () => renderDetail(data, url);
        editForm.querySelector('legend').focus();
        editForm.onsubmit = async event => {
            event.preventDefault();
            if (editSave.disabled) return;
            editError.textContent = '';
            const updated = readBooking(editForm, [], booking.visitAddress);
            if (!updated) return;
            if (updated.items.length > 100) {
                editError.textContent = '예약 한 건에는 작업 대상을 최대 100대까지 추가할 수 있습니다.';
                return;
            }
            const token = dispatchCsrfToken();
            if (!token) {
                editError.textContent = '페이지를 새로고침한 뒤 다시 시도해 주세요.';
                return;
            }
            editSave.disabled = editCancel.disabled = true;
            detailDialog.oncancel = event => event.preventDefault();
            try {
                const response = await fetch(url, {
                    method: 'POST',
                    body: bookingBody(editForm, updated, booking),
                    headers: {'X-CSRFToken': token},
                });
                const result = await response.json();
                if (!response.ok) {
                    editError.textContent = result.message || '변경 사항을 저장하지 못했습니다.';
                    return;
                }
                renderDetail(result, url, false, '변경 사항을 저장했습니다.');
                await loadPage(currentPage);
            } catch {
                editError.textContent = '저장 결과를 확인하지 못했습니다. 예약을 다시 열어 확인해 주세요.';
            } finally {
                editSave.disabled = editCancel.disabled = false;
                detailDialog.oncancel = null;
            }
        };
    }

    async function openDetail(trigger) {
        const url = directory.dataset.url + '/' + encodeURIComponent(trigger.dataset.receipt);
        trigger.disabled = true;
        try {
            const response = await fetch(url);
            const data = await response.json();
            if (!response.ok) throw new Error(data.message);
            if (!trigger.isConnected || detailDialog.open) return;
            detailDialog.onclose = () => {
                [...rows.querySelectorAll('[data-receipt]')]
                    .find(button => button.dataset.receipt === trigger.dataset.receipt)?.focus();
            };
            detailDialog.showModal();
            renderDetail(data, url);
        } catch (err) {
            status.textContent = err instanceof SyntaxError ? '예약 정보를 불러오지 못했습니다.'
                : err.message || '예약 정보를 불러오지 못했습니다.';
        } finally {
            trigger.disabled = false;
        }
    }

    async function loadPage(page, message = '') {
        previous.disabled = next.disabled = add.disabled = true;
        status.textContent = '예약 목록을 불러오는 중입니다.';
        try {
            const response = await fetch(directory.dataset.url + '?page=' + page);
            const data = await response.json();
            if (!response.ok) throw new Error(data.message);
            currentPage = data.page;
            lastPage = data.pages;
            rows.innerHTML = data.bookings.map(booking => {
                const counts = new Map();
                for (const item of booking.items) counts.set(item, (counts.get(item) ?? 0) + 1);
                const work = [...counts].map(([name, count]) => `${esc(name)} ${count}대`).join(', ');
                const visit = booking.confirmedVisitAt || booking.preferredVisitAt;
                return `<tr>
                    <td><button type="button" class="booking-link" data-receipt="${esc(booking.receiptNo)}">${esc(booking.receiptNo)}</button></td>
                    <td>${esc(booking.customerName)}<span class="booking-meta">${esc(booking.customerPhone)}</span></td>
                    <td class="admin-booking-wrap">${esc(booking.visitAddress)}${booking.visitAddressDetail ? `<span class="booking-meta">${esc(booking.visitAddressDetail)}</span>` : ''}</td>
                    <td class="admin-booking-wrap">${work || '미등록'}</td>
                    <td>${dateLabel(visit)}<span class="booking-meta">${booking.confirmedVisitAt ? '확정 일정' : '희망 일정'}</span></td>
                    <td><span class="board-status${booking.confirmedVisitAt ? ' board-status-confirmed' : ''}">${esc(statusLabels[booking.status] ?? booking.status)}</span></td>
                </tr>`;
            }).join('');
            form.bookingServiceOptions = data.services;
            results.hidden = !data.total;
            pagination.hidden = data.pages <= 1;
            pageNumber.textContent = `${data.page} / ${data.pages}`;
            add.hidden = !data.canAdd;
            status.textContent = [message, data.total ? `전체 ${data.total}건` : '등록된 예약이 없습니다.'].filter(Boolean).join(' ');
        } catch (err) {
            status.textContent = [message, err instanceof SyntaxError ? '예약 목록을 불러오지 못했습니다.'
                : err.message || '예약 목록을 불러오지 못했습니다.'].filter(Boolean).join(' ');
        } finally {
            previous.disabled = currentPage <= 1;
            next.disabled = currentPage >= lastPage;
            add.disabled = false;
        }
    }

    previous.onclick = () => loadPage(currentPage - 1);
    next.onclick = () => loadPage(currentPage + 1);
    rows.onclick = event => {
        const trigger = event.target.closest('tr')?.querySelector('[data-receipt]');
        if (trigger && !trigger.disabled) openDetail(trigger);
    };
    add.onclick = () => {
        requestKey = crypto.randomUUID();
        form.reset();
        form.querySelector('.booking-targets').replaceChildren();
        form.querySelector('.form-error').textContent = '';
        error.textContent = '';
        dialog.showModal();
        form.querySelector('.add-target').focus();
    };
    cancel.onclick = () => dialog.close();
    dialog.oncancel = event => {
        if (save.disabled) event.preventDefault();
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (save.disabled) return;
        error.textContent = '';
        const booking = readBooking(form);
        if (!booking) return;
        if (booking.items.length > 100) {
            error.textContent = '예약 한 건에는 작업 대상을 최대 100대까지 추가할 수 있습니다.';
            return;
        }
        const token = dispatchCsrfToken();
        if (!token) {
            error.textContent = '페이지를 새로고침한 뒤 다시 시도해 주세요.';
            return;
        }
        save.disabled = cancel.disabled = true;
        try {
            const response = await fetch(form.action, {
                method: 'POST', body: bookingBody(form, booking),
                headers: {'X-CSRFToken': token, 'Idempotency-Key': requestKey},
            });
            const data = await response.json();
            if (!response.ok) {
                error.textContent = data.message || '예약을 저장하지 못했습니다.';
                return;
            }
            dialog.close();
            await loadPage(1, '예약을 접수했습니다.');
        } catch {
            error.textContent = '저장 결과를 확인하지 못했습니다. 같은 내용으로 다시 시도해 주세요.';
        } finally {
            save.disabled = cancel.disabled = false;
        }
    };

    return loadPage(1);
}
