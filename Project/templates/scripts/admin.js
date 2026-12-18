function admin() {
    const r = current();
    switch (page) {
        case '대시보드':
            queueMicrotask(loadDashboard);
            return `{% include "admin/dashboard.html" %}`;
        case '예약 목록':
            return `{% include "admin/bookings/directory.html" %}`;
        case '작업 할당':
            return `{% include "admin/bookings/list.html" %}`;
        case '상담 관리':
            return card('상담 등록', `{% include "admin/support/consultations.html" %}`);
        case '챗봇 관리':
            queueMicrotask(loadChatAdmin);
            return `{% include "admin/support/chat.html" %}`;
        case '녹음 파일 관리':
            return card('전화 상담 녹음', `{% include "admin/support/recordings.html" %}`);
        case 'AI 상담 분석':
            return card('STT 및 요약 검수', `{% include "admin/support/analysis.html" %}`);
        case '고객 관리':
            queueMicrotask(loadCustomers);
            return `{% include "admin/bookings/customers.html" %}`;
        case '기사 정산':
            queueMicrotask(loadSettlements);
            return `{% include "admin/settlements.html" %}`;
        case '제품 관리':
            return card('제품 마스터', `{% include "admin/catalog/products.html" %}`);
        case '모델 매뉴얼':
            return manual();
        case '가격 정책':
            return card('기본 단가 (예시)', `{% include "admin/catalog/pricing.html" %}`);
        case '기사 관리':
            return card('기사 목록', `{% include "admin/operations/workers.html" %}`);
        case '작업 관리':
            queueMicrotask(() => loadJobReports());
            return card('작업 보고서', `{% include "admin/operations/jobs.html" %}`);
        case '결제 관리':
            queueMicrotask(initBilling);
            return card('견적 및 결제 관리', `{% include "admin/billing/payments.html" %}`);
        case '매출 분석':
            queueMicrotask(initRevenue);
            return `{% include "admin/billing/revenue.html" %}`;
        default:
            return card('알림 및 설정', `{% include "admin/settings.html" %}`);
    }
}

function serviceCardsAdmin(){return Object.entries(prices).map(([k,v])=>`<p>${k} · 예시 모델군 · ${money(v)}</p>`).join('')}

function loadTechnicianDirectory() {
    const directory = document.getElementById('technician-directory');
    const search = directory.querySelector('#technician-search');
    const availability = directory.querySelector('#technician-availability');
    const refresh = directory.querySelector('#technician-refresh');
    const feedback = directory.querySelector('#technician-feedback');
    const results = directory.querySelector('#technician-results');
    const rows = directory.querySelector('#technician-rows');
    const teamHeading = directory.querySelector('#technician-team-heading');
    const actionsHeading = directory.querySelector('#technician-actions-heading');
    const add = directory.querySelector('#technician-add');
    const dialog = directory.querySelector('#technician-add-dialog');
    const form = dialog.querySelector('form');
    const serviceOptions = dialog.querySelector('#technician-service-options');
    const errorMessage = dialog.querySelector('#technician-add-error');
    const cancel = dialog.querySelector('#technician-add-cancel');
    const save = dialog.querySelector('#technician-add-save');
    let profiles;
    let canDelete = false;
    let deleting = false;

    function renderProfiles() {
        if (!profiles) return;
        const name = search.value.trim().toLowerCase();
        const filtered = profiles.filter(profile => profile.name.toLowerCase().includes(name)
            && (availability.value === 'all' || profile.available === (availability.value === 'available')));
        rows.innerHTML = filtered.map(profile => `
            <tr>
                <th scope="row">${esc(profile.name)}</th>
                <td><span class="technician-status${profile.available ? ' tag' : ''}">${profile.available ? '근무 가능' : '근무 불가'}</span></td>
                <td>${esc(profile.team ?? '미배정')}</td>
                <td>${esc(profile.services.join(', ') || '미등록')}</td>
                ${canDelete ? `<td><button type="button" class="technician-delete" data-delete-technician="${esc(profile.id)}"
                    aria-label="${esc(profile.name)} 삭제">삭제</button></td>` : ''}
            </tr>`).join('');
        results.hidden = filtered.length === 0;
        feedback.textContent = filtered.length ? `${filtered.length}명 / 전체 ${profiles.length}명`
            : profiles.length ? '검색 조건에 맞는 기사가 없습니다.' : '등록된 기사가 없습니다.';
    }

    async function refreshProfiles(successMessage = '') {
        refresh.disabled = true;
        add.disabled = true;
        profiles = undefined;
        results.hidden = true;
        feedback.textContent = '기사 목록을 불러오는 중입니다.';
        try {
            const response = await fetch(directory.dataset.url, {headers: {Accept: 'application/json'}});
            const data = await response.json();
            if (!response.ok) throw new Error(data.message);
            profiles = data.technicians;
            canDelete = data.canDelete;
            actionsHeading.hidden = !canDelete;
            add.hidden = !data.canAdd;
            serviceOptions.querySelector('div').innerHTML = data.services.map(service => `
                <label class="check"><input type="checkbox" name="services" value="${esc(service.code)}"> ${esc(service.name)}</label>
            `).join('') || '<small>선택할 수 있는 서비스가 없습니다.</small>';
            teamHeading.textContent = `운영 팀 (${data.date})`;
            renderProfiles();
            if (successMessage) feedback.textContent = `${successMessage} ${feedback.textContent}`;
        } catch (error) {
            add.hidden = true;
            const message = error instanceof SyntaxError ? '기사 목록을 불러오지 못했습니다.'
                : error.message || '기사 목록을 불러오지 못했습니다.';
            feedback.textContent = [successMessage, message].filter(Boolean).join(' ');
        } finally {
            refresh.disabled = false;
            add.disabled = false;
        }
    }

    rows.onclick = async event => {
        const button = event.target.closest('[data-delete-technician]');
        if (!button || deleting || !canDelete) return;
        const profile = profiles?.find(entry => entry.id === button.dataset.deleteTechnician);
        if (!profile || !confirm(`${profile.name} 기사 프로필을 삭제하시겠습니까?`)) return;
        const token = dispatchCsrfToken();
        if (!token) {
            feedback.textContent = '페이지를 새로고침한 뒤 다시 시도해 주세요.';
            return;
        }
        button.disabled = true;
        deleting = true;
        try {
            const response = await fetch(`${directory.dataset.url}/${encodeURIComponent(profile.id)}/delete`, {
                method: 'POST', headers: {'X-CSRFToken': token},
            });
            const data = await response.json();
            if (!response.ok && response.status !== 404) {
                feedback.textContent = data.message || '기사를 삭제하지 못했습니다.';
                return;
            }
            await refreshProfiles(data.message);
        } catch {
            feedback.textContent = '삭제 결과를 확인하지 못했습니다. 목록을 새로고침해 주세요.';
        } finally {
            button.disabled = false;
            deleting = false;
        }
    };

    function showAddError(message, field) {
        errorMessage.textContent = message;
        const input = field === 'services' ? serviceOptions : form.elements.namedItem(field ?? '');
        input?.focus();
    }

    add.onclick = () => {
        form.reset();
        errorMessage.textContent = '';
        dialog.showModal();
    };
    cancel.onclick = () => dialog.close();
    dialog.oncancel = event => {
        if (save.disabled) event.preventDefault();
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (save.disabled) return;
        errorMessage.textContent = '';
        const fields = new FormData(form);
        const name = fields.get('name').trim();
        const username = fields.get('username').trim();
        if (!name) {
            showAddError('기사 이름을 입력해 주세요.', 'name');
            return;
        }
        if (!/^[a-z0-9][a-z0-9_-]{2,39}$/.test(username)) {
            showAddError('관리용 아이디를 영문 소문자 또는 숫자로 시작하는 3~40자로 입력해 주세요.', 'username');
            return;
        }
        const token = dispatchCsrfToken();
        if (!token) {
            showAddError('페이지를 새로고침한 뒤 다시 시도해 주세요.');
            return;
        }
        save.disabled = cancel.disabled = true;
        try {
            const response = await fetch(form.action, {
                method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-CSRFToken': token},
                body: JSON.stringify({
                    name, username, available: fields.get('available') === 'true',
                    services: fields.getAll('services'),
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                showAddError(data.message, data.field);
                return;
            }
            dialog.close();
            search.value = '';
            availability.value = 'all';
            await refreshProfiles(data.message);
        } catch {
            showAddError('저장 결과를 확인하지 못했습니다. 다시 시도해 주세요.');
        } finally {
            save.disabled = cancel.disabled = false;
        }
    };

    search.oninput = renderProfiles;
    availability.onchange = renderProfiles;
    refresh.onclick = () => refreshProfiles();
    return refreshProfiles();
}

const dispatchTeams = [
    {id: 'A', name: 'A팀', color: '#1d4ed8'},
    {id: 'B', name: 'B팀', color: '#047857'},
    {id: 'C', name: 'C팀', color: '#7e22ce'},
];
const orderHistory = {teams: [], bookings: [], reservedStops: {}, roster: null, controller: null, date: null, canDispatch: false, saving: false};
const dispatchSelection = new Set();
const dispatchPreviewByBooking = new Map();

function dispatchToday() {
    return new Intl.DateTimeFormat('sv-SE', {
        timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(new Date());
}

const dispatchFilters = {team: 'all', date: dispatchToday()};

function canAssign(booking) {
    return ['예약 확정', '배정 완료'].includes(booking?.status);
}

function dispatchTeamOptions(selected, includeAll = false) {
    const options = [{id: '', name: '미배정'}, ...dispatchTeams];
    if (includeAll) options.unshift({id: 'all', name: '전체'});
    return options.map(({id, name}) =>
        `<option value="${esc(id)}" ${id === selected ? 'selected' : ''}>${esc(name)}</option>`).join('');
}

function saveTeamAssignments(assignments) {
    if (!assignments.length || assignments.some(({booking}) => !canAssign(booking))) {
        return '예약 확정 또는 배정 완료 상태에서 팀을 배정할 수 있습니다.';
    }
    if (assignments.some(({teamId}) => teamId !== '' && !dispatchTeams.some(team => team.id === teamId))) {
        return '등록된 팀 또는 미배정을 선택해 주세요.';
    }
    const byId = new Map(assignments.map(assignment => [assignment.booking.id, assignment]));
    const updatedBookings = data.map(booking => {
        const assignment = byId.get(booking.id);
        if (!assignment) return booking;
        const {teamId, sequence} = assignment;
        const dispatchRoute = sequence === undefined
            ? (storedDispatchTeam(booking)?.id === teamId ? booking.dispatchRoute : undefined)
            : {sequence, date: booking.date, time: booking.time};
        return {...booking, assignedTeamId: teamId, dispatchRoute, status: teamId ? '배정 완료' : '예약 확정'};
    });
    if (!save(updatedBookings)) return '브라우저에 팀 배정을 저장하지 못했습니다.';
    data = updatedBookings;
    return '';
}

function openAdminBooking(id, trigger) {
    if (!data.some(booking => booking.id === id) || document.getElementById('admin-booking-dialog')) return;
    selected = id;
    const sourcePage = page;
    const dialog = document.createElement('dialog');
    dialog.id = 'admin-booking-dialog';
    dialog.className = 'admin-booking-dialog';
    dialog.setAttribute('aria-labelledby', 'admin-booking-title');
    dialog.innerHTML = `<div class="dispatch-heading">
        <h2 id="admin-booking-title">예약 상세</h2>
        <form method="dialog"><button autofocus>닫기</button></form>
    </div><div id="admin-booking-content"></div><p id="admin-booking-feedback" role="status"></p>`;
    dialog.addEventListener('close', () => {
        dialog.remove();
        if (role !== 'admin' || page !== sourcePage) return;
        if (dialog.dataset.changed) render();
        const activeButton = trigger?.isConnected ? trigger : [...document.querySelectorAll('button[data-booking]')]
            .find(button => button.dataset.booking === id);
        (activeButton || document.querySelector('.dispatch-filters select'))?.focus();
    }, {once: true});
    document.getElementById('app').append(dialog);
    renderAdminBookingDetail();
    dialog.showModal();
}

function renderAdminBookingDetail() {
    const r = current();
    document.getElementById('admin-booking-content').innerHTML = `{% include "admin/bookings/detail.html" %}`;
}

function updateAdminBooking(status) {
    const booking = current();
    const price = status === '견적 확정' ? Math.max(0, Number(val('price'))) : booking.price;
    const updated = data.map(entry => entry.id === booking.id ? {...entry, price, status} : entry);
    if (!save(updated)) return showAdminBookingFeedback('브라우저에 예약을 저장하지 못했습니다.');
    data = updated;
    markAdminBookingChanged('예약 변경사항이 저장되었습니다.');
}

function assign() {
    const error = saveTeamAssignments([{booking: current(), teamId: val('booking-team')}]);
    if (error) return showAdminBookingFeedback(error);
    markAdminBookingChanged('팀 배정이 저장되었습니다.');
}

function markAdminBookingChanged(message) {
    document.getElementById('admin-booking-dialog').dataset.changed = 'true';
    renderAdminBookingDetail();
    document.querySelector('#admin-booking-dialog form button').focus();
    showAdminBookingFeedback(message);
}

function showAdminBookingFeedback(message) {
    document.getElementById('admin-booking-feedback').textContent = message;
}

function orderTeamOptions() {
    const options = [{id: 'all', name: '전체'}, {id: '', name: '미배정'}, ...orderHistory.teams];
    return options.map(({id, name}) =>
        `<option value="${esc(id)}" ${id === dispatchFilters.team ? 'selected' : ''}>${esc(name)}</option>`).join('');
}

function dispatchRows() {
    return orderHistory.bookings.filter(booking =>
        dispatchFilters.team === 'all' || booking.assignedTeamId === dispatchFilters.team);
}

async function loadOrders(successMessage = '') {
    orderHistory.controller?.abort();
    const controller = new AbortController();
    orderHistory.controller = controller;
    const feedback = document.getElementById('dispatch-feedback');
    const date = dispatchFilters.date;
    const refreshingSavedAssignments = Boolean(successMessage) && orderHistory.date === date;
    feedback.textContent = '작업 할당 정보를 불러오는 중입니다.';
    if (!refreshingSavedAssignments) {
        orderHistory.bookings = [];
        orderHistory.date = null;
        orderHistory.canDispatch = false;
        orderHistory.roster = null;
        dispatchSelection.clear();
        dispatchPreviewByBooking.clear();
        renderDispatchControls();
        renderDispatch();
    }
    try {
        const query = new URLSearchParams({date});
        const response = await fetch(`{% url 'admin_orders' %}?${query}`, {
            signal: controller.signal, cache: 'no-store',
        });
        const payload = await response.json();
        if (controller.signal.aborted || !feedback.isConnected) return;
        if (!response.ok) throw new Error(payload.message);
        dispatchSelection.clear();
        dispatchPreviewByBooking.clear();
        orderHistory.bookings = payload.orders;
        orderHistory.teams = payload.teams;
        orderHistory.reservedStops = payload.reservedStops;
        orderHistory.roster = payload.roster;
        orderHistory.date = date;
        orderHistory.canDispatch = payload.canDispatch;
        if (dispatchFilters.team && !orderHistory.teams.some(team => team.id === dispatchFilters.team)) {
            dispatchFilters.team = 'all';
        }
        document.querySelector('.dispatch-filters select').innerHTML = orderTeamOptions();
        feedback.textContent = successMessage;
        renderDispatchControls();
        renderDispatch();
    } catch (error) {
        if (controller.signal.aborted || !feedback.isConnected) return;
        feedback.textContent = [successMessage, error.message || '작업 할당 정보를 불러오지 못했습니다.'].filter(Boolean).join(' ');
    }
}

function filterDispatch(form) {
    dispatchSelection.clear();
    dispatchFilters.team = form.elements.team.value;
    dispatchFilters.date = form.elements.date.value || dispatchToday();
    form.elements.date.value = dispatchFilters.date;
    if (orderHistory.date === dispatchFilters.date) renderDispatch();
    else loadOrders();
}

function resetDispatchFilters(form) {
    form.elements.team.value = 'all';
    form.elements.date.value = dispatchToday();
    filterDispatch(form);
}

function orderTeam(booking) {
    return orderHistory.teams.find(team => team.id === booking.assignedTeamId);
}

function orderAssignee(booking) {
    return orderTeam(booking)?.name ?? booking.assignedTechnician ?? '미배정';
}

function orderDisplayStops(preview = new Map()) {
    const teams = new Map();
    const stops = new Map();
    for (const booking of orderHistory.bookings) {
        const planned = preview.get(booking.id);
        const team = planned?.team.id ?? booking.assignedTeamId;
        const sequence = planned?.sequence ?? booking.sequence;
        if (sequence == null) continue;
        if (!team) {
            stops.set(booking.id, sequence);
            continue;
        }
        if (!teams.has(team)) teams.set(team, []);
        teams.get(team).push({id: booking.id, sequence});
    }
    for (const orders of teams.values()) {
        orders.sort((a, b) => a.sequence - b.sequence)
            .forEach(({id}, index) => stops.set(id, index + 1));
    }
    return stops;
}

function openOrderDetails(id, trigger) {
    const booking = orderHistory.bookings.find(entry => entry.id === id);
    if (!booking) return;
    const stop = orderDisplayStops().get(id);
    const dialog = document.getElementById('order-details');
    document.getElementById('order-details-content').innerHTML = `
        <p>${esc(booking.id)} · ${esc(booking.status)}</p>
        <p>${esc(booking.name)} · ${esc(booking.phone)}</p>
        <p>${esc(booking.address)} · ${esc(booking.date)} ${esc(booking.time)}</p>
        <p>${esc(orderAssignee(booking))}${stop ? ` · 방문 ${esc(stop)}번` : ''}</p>
        <p>견적 ${booking.price === null ? '미확정' : money(booking.price)} · ${esc(booking.pay)}</p>
        <p>작업 대상 ${booking.qty}대</p>
        <ul>${booking.items.map(item => `<li>${esc(item.label)}${item.model ? ` · ${esc(item.model)}` : ''}</li>`).join('')}</ul>
        ${booking.note ? `<p>${esc(booking.note)}</p>` : ''}`;
    dialog.addEventListener('close', () => trigger.focus(), {once: true});
    dialog.showModal();
}

function renderDispatch() {
    const bookings = dispatchRows();
    const stops = orderDisplayStops();
    document.getElementById('dispatch-count').textContent = orderHistory.date ? `${bookings.length}건` : '';
    const list = document.getElementById('dispatch-rows');
    list.innerHTML = bookings.length ? `<div class="scroll" tabindex="0" aria-label="예약 정보 표">
        <table>
            <thead><tr>${orderHistory.canDispatch ? '<th scope="col"><input id="dispatch-select-all" type="checkbox" aria-label="조회된 예약 전체 선택" onchange="selectAllDispatch(this.checked)"></th>' : ''}<th scope="col">예약</th><th scope="col">방문 일정</th><th scope="col">상태</th><th scope="col">담당</th></tr></thead>
            <tbody>${bookings.map(booking => `<tr tabindex="-1">
                ${orderHistory.canDispatch ? `<td><input type="checkbox" aria-label="${esc(booking.id)} 선택" data-booking="${esc(booking.id)}" onchange="selectDispatchBooking(this)"></td>` : ''}
                <td><button type="button" data-booking="${esc(booking.id)}" onclick="openOrderDetails(this.dataset.booking,this)">${esc(booking.id)}</button>
                    <small>${esc(booking.name)} · ${esc(booking.type)} ${booking.qty}대</small>
                    <small>${esc(booking.address)}</small></td>
                <td>${esc(booking.date)}<small>${esc(booking.time)}</small></td>
                <td><span class="tag">${esc(booking.status)}</span></td>
                <td>${esc(orderAssignee(booking))}
                    ${stops.has(booking.id) ? `<small>방문 ${esc(stops.get(booking.id))}번</small>` : ''}</td>
            </tr>`).join('')}</tbody>
        </table></div>` : orderHistory.date ? '<p class="muted">검색 조건에 맞는 예약이 없습니다.</p>' : '';
    if (orderHistory.canDispatch) updateDispatchSelection();
    refreshDispatchMap(bookings, [...list.querySelectorAll('tbody tr')]);
}

function storedDispatchTeam(booking) {
    const teamId = booking.assignedTeamId ?? booking.dispatchRoute?.teamId;
    return dispatchTeams.find(team => team.id === teamId);
}

function renderDispatchTeamTotals(entries) {
    const totals = new Map([...orderHistory.teams, {id: '', name: '팀 미배정'}].map(team =>
        [team.id, {team, bookings: 0, quantity: 0, amount: 0}]));
    for (const {booking, team} of entries) {
        const row = totals.get(team?.id ?? '');
        row.bookings++;
        row.quantity += Number(booking.qty) || 0;
        row.amount += Number(booking.price) || 0;
    }
    document.getElementById('dispatch-team-totals').innerHTML = [...totals.values()]
        .map(({team, bookings, quantity, amount}) => `<tr>
            <th scope="row">${team.color ? `<span class="dispatch-team-dot" style="background-color:${team.color}"></span> ` : ''}${esc(team.name)}
                ${team.members?.length ? `<small class="dispatch-team-members">${team.members.map(esc).join(', ')}</small>` : ''}</th>
            <td>${bookings}건</td><td>${quantity}대</td><td>${money(amount)}</td>
        </tr>`).join('');
}

function refreshDispatchMap(bookings = dispatchRows(), rows = [...document.querySelectorAll('#dispatch-rows tbody tr')]) {
    const frame = document.getElementById('dispatch-map');
    const message = document.getElementById('dispatch-map-message');
    if (!frame) return;

    const stops = orderDisplayStops(dispatchPreviewByBooking);
    const entries = bookings.map(booking => ({
        booking, team: dispatchPreviewByBooking.get(booking.id)?.team ?? orderTeam(booking), sequence: stops.get(booking.id),
    }));
    renderDispatchTeamTotals(entries);

    const mapPage = frame.contentWindow;
    if (mapPage?.dispatchMapError) {
        message.textContent = mapPage.dispatchMapError;
        return;
    }
    if (!mapPage?.showDispatchReservations) return;

    const visibleTeams = new Set();
    const visits = entries.flatMap(({booking, team, sequence}, index) => {
        const coordinates = booking.coordinates;
        if (!coordinates) return [];
        if (team) visibleTeams.add(team);
        return [{
            id: booking.id,
            coordinates,
            color: team?.color,
            label: [booking.id, team?.name, sequence ? `방문 ${sequence}번` : '방문 순서 없음'].filter(Boolean).join(' · '),
            number: sequence ?? '–',
            unassigned: !team,
            focusRow: () => rows[index].focus(),
        }];
    });
    mapPage.showDispatchReservations(visits);
    document.getElementById('dispatch-map-legend').innerHTML = orderHistory.teams.filter(team => visibleTeams.has(team))
        .map(team => `<span><i class="dispatch-team-dot" style="background-color:${team.color}"></i> ${esc(team.name)}</span>`).join('');
    message.textContent = `지도 ${visits.length}건 / 조회 ${bookings.length}건 · 숫자는 팀별 방문 순서 · –는 순서 없음`;
}

function dispatchWriteTeamOptions(selected) {
    const teams = [{id: '', name: '미배정', active: true}, ...orderHistory.teams];
    return teams.filter(team => team.active || team.id === selected).map(team =>
        `<option value="${esc(team.id)}" ${team.id === selected ? 'selected' : ''} ${team.active ? '' : 'disabled'}>${esc(team.name)}</option>`
    ).join('');
}

function renderDispatchControls() {
    const dispatch = orderHistory.canDispatch ? `{% include "admin/bookings/dispatch-controls.html" %}` : '';
    const roster = orderHistory.roster ? '<button type="button" onclick="openDispatchRoster()">날짜별 팀 설정</button>' : '';
    document.getElementById('dispatch-controls').innerHTML = dispatch + roster;
}

function updateDispatchSelection() {
    const checkboxes = [...document.querySelectorAll('#dispatch-rows input[data-booking]')];
    for (const input of checkboxes) input.checked = dispatchSelection.has(input.dataset.booking);
    const all = document.getElementById('dispatch-select-all');
    if (all) {
        all.checked = dispatchSelection.size === checkboxes.length;
        all.indeterminate = dispatchSelection.size > 0 && !all.checked;
    }
    document.getElementById('dispatch-selection-count').textContent = `${dispatchSelection.size}건 선택`;
    const dispatchDisabled = !dispatchSelection.size || orderHistory.saving;
    document.getElementById('dispatch-bulk-save').disabled = dispatchDisabled;
    document.getElementById('dispatch-optimize').disabled = dispatchDisabled || !orderHistory.teams.some(team => team.active);
}

function selectDispatchBooking(input) {
    if (input.checked) dispatchSelection.add(input.dataset.booking);
    else dispatchSelection.delete(input.dataset.booking);
    updateDispatchSelection();
}

function selectAllDispatch(checked) {
    dispatchSelection.clear();
    if (checked) dispatchRows().forEach(booking => dispatchSelection.add(booking.id));
    updateDispatchSelection();
}

async function saveOrderDispatch(assignments, feedback, successMessage) {
    if (!orderHistory.canDispatch || orderHistory.saving || !assignments.length) return false;
    const pageFeedback = document.getElementById('dispatch-feedback');
    const csrfToken = dispatchCsrfToken();
    if (!csrfToken) {
        feedback.textContent = '페이지를 새로고침한 뒤 배정을 다시 저장해 주세요.';
        return false;
    }
    orderHistory.saving = true;
    updateDispatchSelection();
    feedback.textContent = '배정을 저장하는 중입니다.';
    try {
        const response = await fetch("{% url 'save_order_dispatch' %}", {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken},
            body: JSON.stringify({
                date: assignments[0].booking.date,
                assignments: assignments.map(({booking, teamId, sequence}) => ({
                    receipt: booking.id, team: teamId, sequence: sequence ?? null,
                    previousTeam: booking.assignedTeamId, previousSequence: booking.sequence,
                })),
            }),
        });
        if (!response.ok) {
            const payload = await response.json().catch(() => ({}));
            throw new Error(payload.message || '배정을 저장하지 못했습니다. 페이지를 다시 열어 주세요.');
        }
        if (pageFeedback.isConnected) await loadOrders(successMessage);
        return true;
    } catch (error) {
        (feedback.isConnected ? feedback : pageFeedback).textContent = error.message;
        return false;
    } finally {
        orderHistory.saving = false;
        if (document.getElementById('dispatch-bulk-save')) updateDispatchSelection();
    }
}

function dispatchCsrfToken() {
    return document.cookie.split('; ').find(cookie => cookie.startsWith('csrftoken='))?.slice('csrftoken='.length);
}

function saveBulkDispatch(form) {
    const teamId = form.elements.team.value;
    const feedback = document.getElementById('dispatch-feedback');
    if (teamId === 'choose') {
        feedback.textContent = '담당 팀을 선택해 주세요.';
        return;
    }
    saveBulkTeam(dispatchRows().filter(booking => dispatchSelection.has(booking.id)), teamId, feedback);
}

function saveBulkTeam(bookings, teamId, feedback) {
    const assignments = bookings.map(booking => ({booking, teamId}));
    saveOrderDispatch(assignments, feedback, `${assignments.length}건의 일괄 배정을 저장했습니다.`);
}

function availableDispatchStops(teamId, count, additionalStops = []) {
    const occupied = new Set([...(orderHistory.reservedStops[teamId] ?? []), ...additionalStops]);
    const stops = [];
    for (let sequence = 1; stops.length < count; sequence++) {
        if (!occupied.has(sequence)) stops.push(sequence);
    }
    return stops;
}

function requestDistanceDispatch(form) {
    const feedback = document.getElementById('dispatch-feedback');
    const selected = dispatchRows().filter(booking => dispatchSelection.has(booking.id));
    if (!selected.length || orderHistory.saving) return;
    const teamIds = new FormData(form).getAll('teams');
    const teams = orderHistory.teams.filter(team => team.active && teamIds.includes(team.id));
    if (!teams.length || teams.length > selected.length) {
        feedback.textContent = '배정 팀을 선택해 주세요. 팀 수는 선택한 예약 건수 이하여야 합니다.';
        return;
    }
    if (teams.length === 1) {
        saveBulkTeam(selected, teams[0].id, feedback);
        return;
    }
    try {
        const plan = planDispatchByDistance(selected, teams.length);
        const byId = new Map(selected.map(booking => [booking.id, booking]));
        const groups = plan.routes.map((route, index) => {
            const team = teams[index];
            const occupied = orderHistory.bookings.filter(booking =>
                booking.assignedTeamId === team.id && !byId.has(booking.id)).map(booking => booking.sequence);
            const stops = availableDispatchStops(team.id, route.reservations.length, occupied);
            const assignments = route.reservations.map((id, index) =>
                ({booking: byId.get(id), teamId: team.id, sequence: stops[index]}));
            return {team, distance: route.distanceKm, assignments};
        });
        for (const {team, assignments} of groups) {
            for (const {booking, sequence} of assignments) dispatchPreviewByBooking.set(booking.id, {team, sequence});
        }
        feedback.textContent = `${selected.length}건을 ${teams.length}개 팀으로 분류했습니다.`;
        showDispatchPlan(plan, groups);
    } catch (error) {
        feedback.textContent = error.message;
    }
}

function showDispatchPlan(plan, groups) {
    const dialog = document.getElementById('dispatch-plan');
    const assignments = groups.flatMap(group => group.assignments);
    refreshDispatchMap();
    dialog.addEventListener('close', () => {
        if (!dispatchPreviewByBooking.size) return;
        dispatchPreviewByBooking.clear();
        refreshDispatchMap();
    }, {once: true});
    const stops = orderDisplayStops(dispatchPreviewByBooking);
    let hasOverlap = false;
    const results = groups.map(({team, distance, assignments}) => {
        const timeCounts = new Map();
        for (const {booking} of assignments) {
            timeCounts.set(booking.time, (timeCounts.get(booking.time) ?? 0) + 1);
        }
        const overlaps = [...timeCounts.values()].some(count => count > 1);
        hasOverlap ||= overlaps;
        return `<section>
        <h3><span class="dispatch-team-dot" style="background-color:${team.color}"></span>
            ${esc(team.name)} · ${assignments.length}건 · 약 ${distance.toFixed(1)} km</h3>
        <ol>${assignments.map(({booking}) => `<li value="${stops.get(booking.id)}">
            ${esc(booking.date)} ${esc(booking.time)} · ${esc(booking.address)} · ${esc(booking.id)}
            ${timeCounts.get(booking.time) > 1 ? '<strong> · 시간 중복</strong>' : ''}</li>`).join('')}</ol>
    </section>`;
    }).join('');
    document.getElementById('dispatch-plan-results').innerHTML =
        `<p>${groups.length}개 팀 · 총 직선거리 약 ${plan.totalDistanceKm.toFixed(1)} km</p>
        ${hasOverlap ? '<p role="status">같은 팀에 방문 시간이 겹치는 예약이 있습니다. 적용 전에 확인해 주세요.</p>' : ''}
        ${results}<p id="dispatch-plan-feedback" role="status"></p>`;
    const apply = document.getElementById('dispatch-plan-apply');
    apply.disabled = false;
    apply.onclick = async () => {
        apply.disabled = true;
        const feedback = document.getElementById('dispatch-plan-feedback');
        const saved = await saveOrderDispatch(assignments, feedback, `거리별 팀 할당 ${assignments.length}건을 저장했습니다.`);
        if (saved && dialog.open) dialog.close();
        if (!saved) apply.disabled = false;
    };
    dialog.showModal();
}

function openDispatchBoard() {
    const date = dispatchFilters.date;
    if (!orderHistory.canDispatch || orderHistory.saving || !orderHistory.bookings.length) return;
    const bookings = [...orderHistory.bookings];
    const byId = new Map(bookings.map(booking => [booking.id, booking]));
    const teams = [{id: '', name: '미배정', active: true}, ...orderHistory.teams];
    const teamById = new Map(teams.map(team => [team.id, team]));
    const lanes = new Map(teams.map(team => [team.id, []]));
    const dialog = document.getElementById('dispatch-board');
    const board = document.getElementById('dispatch-board-lanes');
    const mapFrame = document.getElementById('dispatch-board-map');
    const mapStatus = document.getElementById('dispatch-board-map-status');
    const feedback = document.getElementById('dispatch-board-feedback');
    const saveButton = document.getElementById('dispatch-board-save');
    let draggedCard;
    let dropLane;
    let dropCard;
    let selectedCardId;

    function clearDropTarget() {
        dropLane?.classList.remove('dispatch-board-drop-lane');
        dropCard?.removeAttribute('data-drop-edge');
        dropLane = undefined;
        dropCard = undefined;
    }

    function clearDrag() {
        clearDropTarget();
        draggedCard?.classList.remove('dispatch-board-dragging');
        draggedCard = undefined;
    }

    function dropPosition(event) {
        if (!draggedCard) return;
        const lane = event.target.closest('[data-team]');
        if (!lane || !teamById.get(lane.dataset.team)?.active || (!lane.dataset.team && lane.contains(draggedCard))) return;
        const card = event.target.closest('[data-id]');
        const rect = card?.getBoundingClientRect();
        const after = rect && event.clientY > rect.top + rect.height / 2;
        return {lane, card, after};
    }

    bookings.sort((a, b) => (a.sequence ?? Infinity) - (b.sequence ?? Infinity)
        || a.time.localeCompare(b.time) || a.id.localeCompare(b.id));
    for (const booking of bookings) lanes.get(booking.assignedTeamId).push(booking.id);
    const originalLanes = new Map([...lanes].map(([id, orders]) => [id, [...orders]]));

    function updateBoardButtons() {
        saveButton.disabled = orderHistory.saving || [...lanes].every(([id, orders]) =>
            orders.join() === originalLanes.get(id).join());
    }

    function boardCard(id) {
        return [...board.querySelectorAll('[data-id]')].find(card => card.dataset.id === id);
    }

    function selectBoardCard(id) {
        if (selectedCardId === id) return;
        const previous = boardCard(selectedCardId);
        previous?.classList.remove('dispatch-board-order-selected');
        if (!id && document.activeElement === previous) previous.blur();
        selectedCardId = id;
        boardCard(id)?.classList.add('dispatch-board-order-selected');
    }

    function refreshBoardMap(recenter) {
        if (!dialog.open) return;
        const map = mapFrame.contentWindow;
        if (map?.dispatchMapError) {
            mapStatus.textContent = map.dispatchMapError;
            return;
        }
        if (!map?.showDispatchReservations) return;
        const visits = teams.flatMap(team => lanes.get(team.id).flatMap((id, index) => {
            const {coordinates} = byId.get(id);
            if (!coordinates) return [];
            const number = team.id ? index + 1 : '–';
            return [{
                id, coordinates, number, color: team.color, unassigned: !team.id,
                label: `${id} · ${team.name}${team.id ? ` · 방문 ${number}번` : ''}`,
                focusRow: () => {
                    const card = boardCard(id);
                    if (!card) return;
                    selectBoardCard(id);
                    card.focus({preventScroll: true});
                    card.scrollIntoView({block: 'nearest', inline: 'nearest'});
                },
            }];
        }));
        map.showDispatchReservations(visits, recenter, () => selectBoardCard());
        mapStatus.textContent = visits.length
            ? `지도 ${visits.length}건 / 전체 ${bookings.length}건`
            : '지도에 표시할 방문 좌표가 없습니다.';
    }

    function renderBoard(focusId) {
        board.innerHTML = teams.map(team => {
            const orders = lanes.get(team.id);
            let quantity = 0;
            let amount = 0;
            for (const id of orders) {
                const booking = byId.get(id);
                quantity += Number(booking.qty) || 0;
                amount += Number(booking.price) || 0;
            }
            const teamName = `${team.color ? `<span class="dispatch-team-dot" style="background-color:${team.color}"></span> ` : ''}
                ${esc(team.name)}`;
            return `<section class="dispatch-board-lane" data-team="${esc(team.id)}">
                <h3>${teamName} <small>${orders.length}건 · ${quantity}대 · ${money(amount)}</small></h3>
                ${team.members?.length ? `<p class="dispatch-team-members">${team.members.map(esc).join(', ')}</p>` : ''}
                <ol>${orders.map((id, index) => {
                    const booking = byId.get(id);
                    return `<li class="dispatch-board-order${id === selectedCardId ? ' dispatch-board-order-selected' : ''}" data-id="${esc(id)}" draggable="true" tabindex="-1">
                        <strong class="dispatch-board-start">시작 ${esc(booking.time)}${team.id ? ` · 방문 ${index + 1}번` : ''}</strong>
                        <strong class="dispatch-board-address">${esc(booking.address)}</strong>
                        <span>${esc(booking.type || '서비스 미지정')}${booking.qty ? ` · ${esc(booking.qty)}대` : ''}</span>
                        <details class="dispatch-board-receipt">
                            <summary>주문번호</summary>
                            <code>${esc(id)}</code>
                        </details>
                        <div class="dispatch-board-actions">
                            <select aria-label="${esc(id)} 이동할 팀">${dispatchWriteTeamOptions(team.id)}</select>
                            <button type="button" data-step="-1" aria-label="${esc(id)} 위로" ${!team.id || !team.active || index === 0 ? 'disabled' : ''}>↑</button>
                            <button type="button" data-step="1" aria-label="${esc(id)} 아래로" ${!team.id || !team.active || index === orders.length - 1 ? 'disabled' : ''}>↓</button>
                        </div>
                    </li>`;
                }).join('')}</ol>
            </section>`;
        }).join('');
        if (focusId) boardCard(focusId)?.focus({preventScroll: true});
    }

    function moveOrder(id, teamId, beforeId) {
        const target = lanes.get(teamId);
        const source = [...lanes.values()].find(orders => orders.includes(id));
        if (orderHistory.saving || !source || !target || !teamById.get(teamId)?.active || id === beforeId || (!teamId && source === target)) return;
        const oldIndex = source.indexOf(id);
        source.splice(oldIndex, 1);
        const beforeIndex = target.indexOf(beforeId);
        const newIndex = beforeIndex < 0 ? target.length : beforeIndex;
        target.splice(newIndex, 0, id);
        if (source === target && oldIndex === newIndex) return;
        updateBoardButtons();
        feedback.textContent = '';
        const animate = !matchMedia('(prefers-reduced-motion: reduce)').matches;
        const previous = new Map(animate ? [...board.querySelectorAll('[data-id]')].map(card =>
            [card.dataset.id, card.getBoundingClientRect()]) : []);
        renderBoard(id);
        refreshBoardMap(false);
        for (const card of board.querySelectorAll('[data-id]')) {
            const origin = previous.get(card.dataset.id);
            if (!origin) continue;
            const next = card.getBoundingClientRect();
            const x = origin.left - next.left;
            const y = origin.top - next.top;
            if (x || y) {
                card.animate([{transform: `translate(${x}px, ${y}px)`}, {transform: 'none'}],
                    {duration: 180, easing: 'ease-out'});
            }
        }
    }

    board.ondragstart = event => {
        const card = event.target.closest('[data-id]');
        if (!card) return;
        draggedCard = card;
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', card.dataset.id);
    };
    board.ondragend = clearDrag;
    board.ondragleave = event => {
        if (!board.contains(event.relatedTarget)) clearDropTarget();
    };
    board.ondragover = event => {
        const target = dropPosition(event);
        if (!target) {
            clearDropTarget();
            return;
        }
        event.preventDefault();
        event.dataTransfer.dropEffect = 'move';
        draggedCard.classList.add('dispatch-board-dragging');
        const {lane, card, after} = target;
        const edge = after ? 'after' : 'before';
        if (dropLane === lane && dropCard === card && card?.dataset.dropEdge === edge) return;
        clearDropTarget();
        dropLane = lane;
        dropCard = card;
        lane.classList.add('dispatch-board-drop-lane');
        if (card && card !== draggedCard) card.dataset.dropEdge = edge;
    };
    board.ondrop = event => {
        const target = dropPosition(event);
        const id = draggedCard?.dataset.id;
        clearDrag();
        if (!target) return;
        event.preventDefault();
        const {lane, card, after} = target;
        if (card?.dataset.id === id) return;
        const beforeId = after ? card.nextElementSibling?.dataset.id : card?.dataset.id;
        moveOrder(id, lane.dataset.team, beforeId);
    };
    dialog.onclick = event => {
        selectBoardCard(event.target.closest('.dispatch-board-order')?.dataset.id);
    };
    board.onchange = event => {
        const card = event.target.closest('[data-id]');
        if (event.target.matches('select') && card) moveOrder(card.dataset.id, event.target.value);
    };
    board.onclick = event => {
        const button = event.target.closest('[data-step]');
        if (!button) return;
        const card = button.closest('[data-id]');
        const teamId = card.closest('[data-team]').dataset.team;
        const orders = lanes.get(teamId);
        const index = orders.indexOf(card.dataset.id);
        const beforeId = orders[index + (button.dataset.step === '-1' ? -1 : 2)];
        moveOrder(card.dataset.id, teamId, beforeId);
    };

    saveButton.onclick = async () => {
        const current = new Map(orderHistory.bookings.map(booking => [booking.id, booking]));
        if (bookings.some(booking => current.get(booking.id) !== booking || !canAssign(booking) || booking.date !== date)) {
            feedback.textContent = '예약이 변경되었습니다. 할당 화면을 다시 열어 주세요.';
            return;
        }
        const assignments = [...lanes].flatMap(([teamId, orders]) => {
            if (!teamById.get(teamId).active || orders.join() === originalLanes.get(teamId).join()) return [];
            const stops = availableDispatchStops(teamId, orders.length);
            return orders.flatMap((id, index) => {
                const booking = byId.get(id);
                if (!teamId && !booking.assignedTeamId) return [];
                return [{booking, teamId, sequence: teamId ? stops[index] : undefined}];
            });
        });
        saveButton.disabled = true;
        const saved = await saveOrderDispatch(assignments, feedback, '팀 배정과 방문 순서를 저장했습니다.');
        if (saved && dialog.open) dialog.close();
        if (!saved) updateBoardButtons();
    };

    document.getElementById('dispatch-board-date').textContent = `${date} · 예약 ${bookings.length}건`;
    feedback.textContent = bookings.length ? '' : '배정 가능한 예약이 없습니다.';
    updateBoardButtons();
    renderBoard();
    dialog.showModal();
    mapStatus.textContent = '지도를 불러오는 중입니다.';
    mapFrame.onload = () => refreshBoardMap(true);
    if (!mapFrame.hasAttribute('src')) mapFrame.src = mapFrame.dataset.src;
    else refreshBoardMap(true);
}
