function admin() {
    const r = current();
    switch (page) {
        case '대시보드':
            return `{% include "admin/dashboard.html" %}`;
        case '주문 내역':
            return `{% include "admin/bookings/list.html" %}`;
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

const technicians = [
    {name: '박기사', skills: '벽걸이/스탠드'},
    {name: '최기사', skills: '시스템형'},
];
const assignmentTechnicians = ['미배정', ...technicians.map(technician => technician.name)];
const dispatchFilters = {technician: '전체', date: ''};
const dispatchSelection = new Set();
let dispatchOptimizing = false;
const demoVisitLocations = {
    '파주시 예시로 10': [37.7599, 126.7800],
    '고양시 예시로 20': [37.6584, 126.8320],
};

function canAssign(booking) {
    return ['예약 확정', '배정 완료'].includes(booking?.status);
}

function assignTechnician(booking, technician) {
    return saveTechnicianAssignments([{booking, technician}]);
}

function saveTechnicianAssignments(assignments) {
    if (assignments.some(({booking}) => !canAssign(booking))) {
        return '예약 확정 상태에서 기사 배정을 시작할 수 있습니다.';
    }
    if (assignments.some(({technician}) => !assignmentTechnicians.includes(technician))) {
        return '등록된 기사 또는 미배정을 선택해 주세요.';
    }
    const changed = assignments.filter(({booking, technician}) =>
        booking.tech !== technician || booking.status !== (technician === '미배정' ? '예약 확정' : '배정 완료'));
    for (const {booking, technician} of changed) {
        booking.tech = technician;
        booking.status = technician === '미배정' ? '예약 확정' : '배정 완료';
    }
    if (changed.length) save();
    return '';
}

function assign() {
    const error = assignTechnician(current(), val('tech'));
    if (error) return toast(error);
    render();
    toast('기사 배정이 저장되었습니다.');
}

function dispatchRows() {
    return data.filter(booking =>
        (dispatchFilters.technician === '전체' || booking.tech === dispatchFilters.technician)
        && (!dispatchFilters.date || booking.date === dispatchFilters.date)
    ).sort((a, b) => `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`));
}

function filterDispatch(form) {
    dispatchFilters.technician = form.elements.technician.value;
    dispatchFilters.date = form.elements.date.value;
    dispatchSelection.clear();
    document.getElementById('dispatch-feedback').textContent = '';
    renderDispatch();
}

function resetDispatchFilters(form) {
    form.elements.technician.value = '전체';
    form.elements.date.value = '';
    filterDispatch(form);
}

function dispatchAssignment(booking) {
    if (!canAssign(booking)) return `<span>${esc(booking.tech)}</span><small>배정 가능 상태: 예약 확정·배정 완료</small>`;
    return `<form class="dispatch-assignment" data-booking="${esc(booking.id)}"
        onsubmit="event.preventDefault(); saveDispatchAssignment(this)">
        <select name="technician" aria-label="${esc(booking.id)} 담당 기사">
            ${assignmentTechnicians.map(name => `<option ${name === booking.tech ? 'selected' : ''}>${esc(name)}</option>`).join('')}
        </select>
        <button class="primary" type="submit">저장</button>
    </form>`;
}

function saveDispatchAssignment(form) {
    const id = form.dataset.booking;
    const booking = data.find(entry => entry.id === id);
    const error = assignTechnician(booking, form.elements.technician.value);
    const feedback = document.getElementById('dispatch-feedback');
    if (error) {
        feedback.textContent = error;
        return;
    }
    const row = renderDispatch().find(entry => entry.dataset.booking === id);
    (row || document.querySelector('.dispatch-filters select')).focus();
    feedback.textContent = `${id} 담당 기사 · ${booking.tech}`;
}

function renderDispatch() {
    const bookings = dispatchRows();
    document.getElementById('dispatch-count').textContent = `${bookings.length}건`;
    const list = document.getElementById('dispatch-rows');
    list.innerHTML = bookings.length ? `<div class="scroll" tabindex="0" aria-label="예약 정보 표">
        <table>
            <thead><tr><th scope="col"><input id="dispatch-select-all" type="checkbox" aria-label="배정 가능한 예약 전체 선택" onchange="selectAllDispatch(this.checked)"></th><th scope="col">예약</th><th scope="col">방문 일정</th><th scope="col">상태</th><th scope="col">담당 기사</th></tr></thead>
            <tbody>${bookings.map(booking => `<tr data-booking="${esc(booking.id)}" tabindex="-1">
                <td><input type="checkbox" aria-label="${esc(booking.id)} 선택" data-booking="${esc(booking.id)}" onchange="selectDispatchBooking(this)" ${canAssign(booking) ? '' : 'disabled'}></td>
                <td><button type="button" data-booking="${esc(booking.id)}" onclick="openJob(this.dataset.booking)">${esc(booking.id)}</button>
                    <small>${esc(booking.name)} · ${esc(booking.type)}</small>
                    <small>${esc(booking.address)}</small></td>
                <td>${esc(booking.date)}<small>${esc(booking.time)}</small></td>
                <td><span class="tag">${esc(booking.status)}</span></td>
                <td>${dispatchAssignment(booking)}</td>
            </tr>`).join('')}</tbody>
        </table></div>` : '<p class="muted">검색 조건에 맞는 예약이 없습니다.</p>';
    const rows = [...list.querySelectorAll('tbody tr')];
    updateDispatchSelection();
    refreshDispatchMap(bookings, rows);
    return rows;
}

function dispatchCheckboxes() {
    return [...document.querySelectorAll('#dispatch-rows tbody input[type="checkbox"]:enabled')];
}

function updateDispatchSelection() {
    const checkboxes = dispatchCheckboxes();
    const visibleIds = new Set(checkboxes.map(input => input.dataset.booking));
    for (const id of dispatchSelection) {
        if (!visibleIds.has(id)) dispatchSelection.delete(id);
    }
    for (const input of checkboxes) input.checked = dispatchSelection.has(input.dataset.booking);
    const all = document.getElementById('dispatch-select-all');
    if (all) {
        all.disabled = checkboxes.length === 0;
        all.checked = checkboxes.length > 0 && dispatchSelection.size === checkboxes.length;
        all.indeterminate = dispatchSelection.size > 0 && !all.checked;
    }
    document.getElementById('dispatch-selection-count').textContent = `${dispatchSelection.size}건 선택`;
    document.getElementById('dispatch-bulk-save').disabled = dispatchSelection.size === 0;
    document.getElementById('dispatch-optimize').disabled = dispatchSelection.size === 0 || dispatchOptimizing;
}

function selectDispatchBooking(input) {
    if (input.checked) dispatchSelection.add(input.dataset.booking);
    else dispatchSelection.delete(input.dataset.booking);
    updateDispatchSelection();
}

function selectAllDispatch(checked) {
    dispatchSelection.clear();
    if (checked) for (const input of dispatchCheckboxes()) dispatchSelection.add(input.dataset.booking);
    updateDispatchSelection();
}

function saveBulkDispatch(form) {
    const technician = form.elements.technician.value;
    const assignments = dispatchRows().filter(booking => dispatchSelection.has(booking.id))
        .map(booking => ({booking, technician}));
    const error = saveTechnicianAssignments(assignments);
    if (!error) {
        dispatchSelection.clear();
        renderDispatch();
    }
    document.getElementById('dispatch-feedback').textContent = error || `${assignments.length}건 · ${technician}`;
}

async function fetchDispatchOptimization(payload, csrfToken) {
    const response = await fetch('{% url "optimize_dispatch" %}', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken},
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(12000),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.message);
    return result;
}

async function requestDispatchOptimization(form) {
    if (dispatchOptimizing) return;
    const feedback = document.getElementById('dispatch-feedback');
    const selected = dispatchRows().filter(booking => dispatchSelection.has(booking.id));
    if (!selected.length) return;
    const people = Number(form.elements.people.value);
    if (!Number.isInteger(people) || people < 1 || people > 15 || people > selected.length) {
        feedback.textContent = '선택한 예약 건수 이하로 배정 인원(1~15명)을 입력해 주세요.';
        return;
    }
    if (new Set(selected.map(booking => booking.date)).size !== 1) {
        feedback.textContent = '같은 방문 날짜의 예약을 선택해 주세요.';
        return;
    }

    const snapshot = selected.map(booking => ({...booking}));
    if (form.elements.basis.value === 'distance') {
        try {
            const plan = planDispatchByDistance(selected, people);
            feedback.textContent = '';
            showDispatchPlan(plan, snapshot, '방문지 간 직선거리');
        } catch (error) {
            feedback.textContent = error.message;
        }
        return;
    }

    const csrfToken = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? '';
    dispatchOptimizing = true;
    updateDispatchSelection();
    feedback.textContent = 'TMS에서 최적 경로를 계산하는 중입니다.';
    try {
        const {token} = await fetchDispatchOptimization({
            reservations: selected.map(booking => booking.id),
            people,
            visitDate: selected[0].date,
        }, csrfToken);
        const deadline = Date.now() + 90000;
        while (feedback.isConnected && Date.now() < deadline) {
            const plan = await fetchDispatchOptimization({token}, csrfToken);
            if (!plan.pending && feedback.isConnected) {
                feedback.textContent = '';
                showDispatchPlan(plan, snapshot, 'T map TMS');
                return;
            }
            await new Promise(resolve => setTimeout(resolve, 2000));
        }
        feedback.textContent = 'TMS 배차 결과 조회 시간이 지났습니다. 다시 요청해 주세요.';
    } catch (error) {
        feedback.textContent = error.name === 'Error' && error.message
            ? error.message : 'TMS 배차 결과를 불러오지 못했습니다.';
    } finally {
        dispatchOptimizing = false;
        if (document.getElementById('dispatch-optimize')) updateDispatchSelection();
    }
}

function showDispatchPlan(plan, snapshot, basis) {
    const dialog = document.getElementById('dispatch-plan');
    const results = document.getElementById('dispatch-plan-results');
    const apply = document.getElementById('dispatch-plan-apply');
    const groups = plan.routes.map((route, index) => {
        const person = `${index + 1}번 인원`;
        const distance = route.distanceKm === undefined ? '' : ` · 약 ${route.distanceKm.toFixed(1)} km`;
        return `<section>
            <h3>${person} · ${route.reservations.length}건${distance}</h3>
            ${route.reservations.length ? `<ol>${route.reservations.map(id => {
                const booking = snapshot.find(entry => entry.id === id);
                return `<li>${esc(booking.time)} · ${esc(booking.address)} · ${esc(id)}</li>`;
            }).join('')}</ol>
            <label>담당 기사
                <select data-route="${index}" aria-label="${person} 담당 기사">
                    <option value="">선택 안 함</option>
                    ${technicians.map(({name}) =>
                        `<option ${route.suggestedTechnician === name ? 'selected' : ''}>${esc(name)}</option>`).join('')}
                </select>
            </label>` : '<p>배정된 방문지 없음</p>'}
        </section>`;
    });
    results.innerHTML = `<p>${esc(basis)} · ${plan.routes.length}명</p>${groups.join('')}`
        + (plan.unassigned.length ? `<p>경로에 포함되지 않은 예약 ${plan.unassigned.length}건 · ${esc(plan.unassigned.join(', '))}</p>` : '')
        + '<p id="dispatch-plan-feedback" role="status"></p>';
    const assignedGroups = () => [...results.querySelectorAll('select[data-route]')].filter(select => select.value);
    const updateApply = () => {
        const names = assignedGroups().map(select => select.value);
        const duplicate = new Set(names).size !== names.length;
        apply.disabled = !names.length || duplicate;
        document.getElementById('dispatch-plan-feedback').textContent = duplicate
            ? '한 기사를 여러 인원에 지정할 수 없습니다.' : '담당 기사를 지정한 경로만 적용됩니다.';
    };
    results.onchange = updateApply;
    updateApply();
    apply.onclick = () => {
        const feedback = document.getElementById('dispatch-feedback');
        const currentBookings = dispatchRows().filter(booking => dispatchSelection.has(booking.id));
        if (currentBookings.length !== snapshot.length || snapshot.some(previous => !currentBookings.some(booking =>
            booking.id === previous.id && booking.tech === previous.tech && booking.status === previous.status
            && booking.date === previous.date && booking.time === previous.time))) {
            dialog.close();
            feedback.textContent = '예약이나 선택이 변경되었습니다. 최적 경로를 다시 계산해 주세요.';
            return;
        }
        const assignments = assignedGroups().flatMap(select => plan.routes[Number(select.dataset.route)].reservations
            .map(id => ({booking: currentBookings.find(booking => booking.id === id), technician: select.value})));
        const error = saveTechnicianAssignments(assignments);
        dialog.close();
        if (!error) {
            dispatchSelection.clear();
            renderDispatch();
        }
        feedback.textContent = error || `경로 기준 배정 ${assignments.length}건 적용`;
    };
    dialog.showModal();
}

function dispatchCoordinates(booking) {
    return booking.coordinates ?? (Object.hasOwn(demoVisitLocations, booking.address)
        ? demoVisitLocations[booking.address] : null);
}

function refreshDispatchMap(bookings = dispatchRows(), rows = [...document.querySelectorAll('#dispatch-rows tbody tr')]) {
    const frame = document.getElementById('dispatch-map');
    const message = document.getElementById('dispatch-map-message');
    if (!frame?.contentWindow) return;

    const mapPage = frame.contentWindow;
    if (mapPage.dispatchMapError) {
        message.textContent = mapPage.dispatchMapError;
        return;
    }
    if (!mapPage.showDispatchReservations) return;

    const visits = bookings.flatMap((booking, index) => {
        const coordinates = dispatchCoordinates(booking);
        if (!coordinates) return [];
        return [{
            coordinates,
            label: `${booking.id} · ${booking.tech}`,
            number: index + 1,
            unassigned: booking.tech === '미배정',
            focusRow: () => rows[index].focus(),
        }];
    });
    mapPage.showDispatchReservations(visits);
    message.textContent = visits.length === bookings.length && visits.length > 0
        ? `예시 방문 위치 ${visits.length}곳 · 주황색은 미배정`
        : `표시 가능한 위치 ${visits.length}건 / 예약 ${bookings.length}건`;
}
