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
        case '팀 일정':
            return card('팀별 배정 일정', `{% include "admin/operations/schedule.html" %}`);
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
const dispatchTeams = [
    {id: 'A', name: 'A팀', color: '#1d4ed8'},
    {id: 'B', name: 'B팀', color: '#047857'},
    {id: 'C', name: 'C팀', color: '#7e22ce'},
];
let dispatchPreviewByBooking = new Map();
function dispatchToday() {
    return new Intl.DateTimeFormat('sv-SE', {
        timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(new Date());
}

const dispatchFilters = {team: 'all', date: dispatchToday()};
const dispatchSelection = new Set();
const demoVisitLocations = {
    '파주시 예시로 10': [37.7599, 126.7800],
    '고양시 예시로 20': [37.6584, 126.8320],
};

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

function assign() {
    const error = saveTeamAssignments([{booking: current(), teamId: val('booking-team')}]);
    if (error) return toast(error);
    render();
    toast('팀 배정이 저장되었습니다.');
}

function dispatchRows() {
    return data.filter(booking =>
        canAssign(booking) && (dispatchFilters.team === 'all' || (storedDispatchTeam(booking)?.id ?? '') === dispatchFilters.team)
        && booking.date === dispatchFilters.date
    ).sort((a, b) => `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`));
}

function filterDispatch(form) {
    dispatchFilters.team = form.elements.team.value;
    dispatchFilters.date = form.elements.date.value || dispatchToday();
    form.elements.date.value = dispatchFilters.date;
    dispatchSelection.clear();
    document.getElementById('dispatch-feedback').textContent = '';
    renderDispatch();
}

function resetDispatchFilters(form) {
    form.elements.team.value = 'all';
    form.elements.date.value = dispatchToday();
    filterDispatch(form);
}

function dispatchAssignment(booking) {
    return `<form class="dispatch-assignment" data-booking="${esc(booking.id)}"
        onsubmit="event.preventDefault(); saveDispatchAssignment(this)">
        <select name="team" aria-label="${esc(booking.id)} 담당 팀">
            ${dispatchTeamOptions(storedDispatchTeam(booking)?.id ?? '')}
        </select>
        <button class="primary" type="submit">저장</button>
    </form>`;
}

function saveDispatchAssignment(form) {
    const id = form.dataset.booking;
    const booking = data.find(entry => entry.id === id);
    const teamId = form.elements.team.value;
    const error = saveTeamAssignments([{booking, teamId}]);
    const feedback = document.getElementById('dispatch-feedback');
    if (error) {
        feedback.textContent = error;
        return;
    }
    const row = renderDispatch().find(entry => entry.dataset.booking === id);
    (row || document.querySelector('.dispatch-filters select')).focus();
    feedback.textContent = `${id} 담당 팀 · ${dispatchTeams.find(team => team.id === teamId)?.name ?? '미배정'}`;
}

function renderDispatch() {
    const bookings = dispatchRows();
    document.getElementById('dispatch-count').textContent = `${bookings.length}건`;
    const list = document.getElementById('dispatch-rows');
    list.innerHTML = bookings.length ? `<div class="scroll" tabindex="0" aria-label="예약 정보 표">
        <table>
            <thead><tr><th scope="col"><input id="dispatch-select-all" type="checkbox" aria-label="배정 가능한 예약 전체 선택" onchange="selectAllDispatch(this.checked)"></th><th scope="col">예약</th><th scope="col">방문 일정</th><th scope="col">상태</th><th scope="col">담당 팀</th></tr></thead>
            <tbody>${bookings.map(booking => `<tr data-booking="${esc(booking.id)}" tabindex="-1">
                <td><input type="checkbox" aria-label="${esc(booking.id)} 선택" data-booking="${esc(booking.id)}" onchange="selectDispatchBooking(this)" ${canAssign(booking) ? '' : 'disabled'}></td>
                <td><button type="button" data-booking="${esc(booking.id)}" onclick="openJob(this.dataset.booking)">${esc(booking.id)}</button>
                    <small>${esc(booking.name)} · ${esc(booking.type)}</small>
                    <small>${esc(booking.address)}</small></td>
                <td>${esc(booking.date)}<small>${esc(booking.time)}</small></td>
                <td><span class="tag">${esc(booking.status)}</span></td>
                <td>${dispatchAssignment(booking)}
                    ${dispatchVisitSequence(booking) ? `<small>방문 ${esc(dispatchVisitSequence(booking))}번</small>` : ''}</td>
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
    document.getElementById('dispatch-optimize').disabled = dispatchSelection.size === 0;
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
    const teamId = form.elements.team.value;
    const assignments = dispatchRows().filter(booking => dispatchSelection.has(booking.id))
        .map(booking => ({booking, teamId}));
    const error = saveTeamAssignments(assignments);
    if (!error) {
        dispatchSelection.clear();
        renderDispatch();
    }
    document.getElementById('dispatch-feedback').textContent = error || `${assignments.length}건 · ${dispatchTeams.find(team => team.id === teamId)?.name ?? '미배정'}`;
}

function requestDispatchOptimization(form) {
    const feedback = document.getElementById('dispatch-feedback');
    const selected = dispatchRows().filter(booking => dispatchSelection.has(booking.id));
    if (!selected.length) return;
    const teamIds = new FormData(form).getAll('teams');
    const teams = dispatchTeams.filter(team => teamIds.includes(team.id));
    if (!teams.length || teams.length > selected.length) {
        feedback.textContent = '배정 팀을 선택해 주세요. 팀 수는 선택한 예약 건수 이하여야 합니다.';
        return;
    }
    const snapshot = selected.map(booking => ({...booking}));
    try {
        const plan = planDispatchByDistance(selected, teams.length);
        dispatchPreviewByBooking = new Map(plan.routes.flatMap((route, index) =>
            route.reservations.map((id, position) => [id, {team: teams[index], sequence: position + 1}])));
        feedback.textContent = `${selected.length}건을 ${teams.length}개 팀으로 분류했습니다.`;
        refreshDispatchMap();
        showDispatchPlan(plan, snapshot, teams);
    } catch (error) {
        feedback.textContent = error.message;
    }
}

function showDispatchPlan(plan, snapshot, teams) {
    const dialog = document.getElementById('dispatch-plan');
    const results = document.getElementById('dispatch-plan-results');
    dialog.addEventListener('close', () => {
        dispatchPreviewByBooking.clear();
        refreshDispatchMap();
    }, {once: true});
    const apply = document.getElementById('dispatch-plan-apply');
    const groups = plan.routes.map((route, index) => {
        const team = teams[index];
        const distance = ` · 약 ${route.distanceKm.toFixed(1)} km`;
        return `<section>
            <h3><span class="dispatch-team-dot" style="background-color:${team.color}"></span> ${esc(team.name)} · ${route.reservations.length}건${distance}</h3>
            <ol>${route.reservations.map(id => {
                const booking = snapshot.find(entry => entry.id === id);
                return `<li>${esc(booking.date)} ${esc(booking.time)} · ${esc(booking.address)} · ${esc(id)}</li>`;
            }).join('')}</ol>
        </section>`;
    });
    results.innerHTML = `<p>${teams.length}개 팀 · 총 직선거리 약 ${plan.totalDistanceKm.toFixed(1)} km</p>
        ${groups.join('')}<p id="dispatch-plan-feedback" role="status"></p>`;
    apply.disabled = false;
    apply.onclick = () => {
        const feedback = document.getElementById('dispatch-feedback');
        const currentBookings = dispatchRows().filter(booking => dispatchSelection.has(booking.id));
        if (currentBookings.length !== snapshot.length || snapshot.some(previous => !currentBookings.some(booking =>
            booking.id === previous.id && storedDispatchTeam(booking)?.id === storedDispatchTeam(previous)?.id && booking.status === previous.status
            && booking.date === previous.date && booking.time === previous.time))) {
            dialog.close();
            feedback.textContent = '예약이나 선택이 변경되었습니다. 최적 경로를 다시 계산해 주세요.';
            return;
        }
        try {
            const savedPlan = planDispatchByDistance(currentBookings, teams.length);
            const byId = new Map(currentBookings.map(booking => [booking.id, booking]));
            const assignments = savedPlan.routes.flatMap((route, index) =>
                route.reservations.map((id, position) => ({
                    booking: byId.get(id), teamId: teams[index].id, sequence: position + 1,
                })));
            const error = saveTeamAssignments(assignments);
            if (error) throw new Error(error);
            dispatchPreviewByBooking.clear();
            dispatchSelection.clear();
            dialog.close();
            renderDispatch();
            feedback.textContent = `담당 팀 및 최적 경로 ${assignments.length}건 적용`;
        } catch (error) {
            document.getElementById('dispatch-plan-feedback').textContent = error.message;
        }
    };
    dialog.showModal();
}

function storedDispatchTeam(booking) {
    const teamId = booking.assignedTeamId ?? booking.dispatchRoute?.teamId;
    return dispatchTeams.find(team => team.id === teamId);
}

function dispatchVisitSequence(booking) {
    const route = booking.dispatchRoute;
    return route && route.date === booking.date && route.time === booking.time
        ? route.sequence : undefined;
}

function dispatchCoordinates(booking) {
    return booking.coordinates ?? (Object.hasOwn(demoVisitLocations, booking.address)
        ? demoVisitLocations[booking.address] : null);
}

function renderDispatchTeamTotals(entries) {
    const totals = new Map([...dispatchTeams, {id: '', name: '미배정'}].map(team =>
        [team.id, {team, bookings: 0, quantity: 0, amount: 0}]));
    for (const {booking, team} of entries) {
        const row = totals.get(team?.id ?? '');
        row.bookings++;
        row.quantity += Number(booking.qty) || 0;
        row.amount += Number(booking.price) || 0;
    }
    document.getElementById('dispatch-team-totals').innerHTML = [...totals.values()]
        .map(({team, bookings, quantity, amount}) => `<tr>
            <th scope="row">${team.color ? `<span class="dispatch-team-dot" style="background-color:${team.color}"></span> ` : ''}${esc(team.name)}</th>
            <td>${bookings}건</td><td>${quantity}대</td><td>${money(amount)}</td>
        </tr>`).join('');
}

function refreshDispatchMap(bookings = dispatchRows(), rows = [...document.querySelectorAll('#dispatch-rows tbody tr')]) {
    const frame = document.getElementById('dispatch-map');
    const message = document.getElementById('dispatch-map-message');
    if (!frame) return;

    const entries = bookings.map(booking => {
        const preview = dispatchPreviewByBooking.get(booking.id);
        const team = preview?.team ?? storedDispatchTeam(booking);
        const sequence = team ? (preview?.sequence ?? dispatchVisitSequence(booking)) : undefined;
        return {booking, team, sequence};
    });
    renderDispatchTeamTotals(entries);

    const mapPage = frame.contentWindow;
    if (mapPage?.dispatchMapError) {
        message.textContent = mapPage.dispatchMapError;
        return;
    }
    if (!mapPage?.showDispatchReservations) return;

    const visibleTeams = new Set();
    const visits = entries.flatMap(({booking, team, sequence}, index) => {
        const coordinates = dispatchCoordinates(booking);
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
    document.getElementById('dispatch-map-legend').innerHTML = dispatchTeams.filter(team => visibleTeams.has(team))
        .map(team => `<span><i class="dispatch-team-dot" style="background-color:${team.color}"></i> ${esc(team.name)}</span>`).join('');
    message.textContent = `지도 ${visits.length}건 / 조회 ${bookings.length}건 · 숫자는 팀별 방문 순서 · –는 순서 없음`;
}
