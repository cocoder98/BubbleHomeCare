function openDispatchRoster() {
    const roster = orderHistory.roster;
    const date = orderHistory.date;
    if (!roster || orderHistory.saving) return;

    const dialog = document.getElementById('dispatch-roster');
    const form = document.getElementById('dispatch-roster-form');
    const staff = document.getElementById('dispatch-roster-teams');
    const feedback = document.getElementById('dispatch-roster-feedback');
    const heading = document.getElementById('dispatch-roster-date');
    const save = document.getElementById('dispatch-roster-save');
    const memberName = document.getElementById('dispatch-roster-member-name');
    const memberTeam = document.getElementById('dispatch-roster-member-team');
    const addMember = document.getElementById('dispatch-roster-member-add');
    const addTeam = document.getElementById('dispatch-roster-add');
    const draft = new Map(roster.teams.map(team => [team.id, {...team, members: new Set(team.members)}]));
    const newMembers = new Map();

    function newRosterId(prefix) {
        const suffix = Array.from(crypto.getRandomValues(new Uint8Array(8)),
            value => value.toString(16).padStart(2, '0')).join('');
        return `${prefix}-${suffix}`;
    }

    function updateTeams() {
        const enabled = [...draft.values()].filter(team => team.enabled);
        const selected = memberTeam.value;
        heading.textContent = `${date} · 운영 팀 ${enabled.length}개`;
        memberTeam.innerHTML = enabled.map(team =>
            `<option value="${esc(team.id)}" ${team.id === selected ? 'selected' : ''}>${esc(team.name || '새 팀')}</option>`
        ).join('');
        addMember.disabled = !enabled.length;
    }

    function renderTeams() {
        const technicians = [...roster.technicians, ...newMembers.values()];
        staff.innerHTML = [...draft.values()].map(team => `<section class="dispatch-roster-team" data-roster-team="${esc(team.id)}">
            <label><input type="checkbox" data-roster-enabled ${team.enabled ? 'checked' : ''}>
                ${team.isNew ? '새 팀 운영' : `${esc(team.name)} 운영`}</label>
            ${team.isNew ? `<label>팀 이름<input type="text" maxlength="80" data-roster-name value="${esc(team.name)}"></label>` : ''}
            <fieldset ${team.enabled ? '' : 'disabled'}>
                <legend>팀원</legend>
                ${technicians.map(technician => `<label>
                    <input type="checkbox" data-roster-member="${esc(technician.id)}"
                        ${team.members.has(technician.id) ? 'checked' : ''}> ${esc(technician.name)}
                </label>`).join('') || '<p class="muted">등록된 기사가 없습니다.</p>'}
            </fieldset>
        </section>`).join('');
        updateTeams();
    }

    staff.oninput = event => {
        const input = event.target;
        const row = input.closest('[data-roster-team]');
        const team = row && draft.get(row.dataset.rosterTeam);
        if (!team) return;
        feedback.textContent = '';
        if (input.hasAttribute('data-roster-enabled')) {
            team.enabled = input.checked;
            row.querySelector('fieldset').disabled = !input.checked;
            updateTeams();
        } else if (input.hasAttribute('data-roster-name')) {
            team.name = input.value;
            updateTeams();
        } else if (input.dataset.rosterMember) {
            if (input.checked) team.members.add(input.dataset.rosterMember);
            else team.members.delete(input.dataset.rosterMember);
        }
    };

    addTeam.onclick = () => {
        if (orderHistory.saving) return;
        const id = newRosterId('D');
        draft.set(id, {id, name: '', enabled: true, isNew: true, members: new Set()});
        renderTeams();
        staff.querySelector(`[data-roster-team="${id}"] [data-roster-name]`).focus();
    };

    addMember.onclick = () => {
        const team = draft.get(memberTeam.value);
        if (!team?.enabled || orderHistory.saving) return;
        const name = memberName.value.trim();
        if (!name) {
            feedback.textContent = '새 기사 이름을 입력해 주세요.';
            memberName.focus();
            return;
        }
        const id = newRosterId('N');
        newMembers.set(id, {id, name});
        team.members.add(id);
        memberName.value = '';
        feedback.textContent = '';
        renderTeams();
    };

    form.onsubmit = async event => {
        event.preventDefault();
        if (orderHistory.saving) return;
        const teams = [...draft.values()].filter(team => team.enabled);
        if (teams.some(team => team.isNew && !team.name.trim())) {
            feedback.textContent = '새 팀 이름을 입력해 주세요.';
            return;
        }
        const members = teams.flatMap(team => [...team.members]);
        if (new Set(members).size !== members.length) {
            feedback.textContent = '기사는 같은 날 한 팀에만 배정할 수 있습니다.';
            return;
        }
        const token = dispatchCsrfToken();
        if (!token) {
            feedback.textContent = '페이지를 새로고침한 뒤 다시 저장해 주세요.';
            return;
        }

        orderHistory.saving = true;
        save.disabled = true;
        feedback.textContent = '팀 설정을 저장하는 중입니다.';
        try {
            const response = await fetch("{% url 'configure_dispatch_day' %}", {
                method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-CSRFToken': token},
                body: JSON.stringify({
                    date, revision: roster.revision,
                    newTechnicians: Object.fromEntries(members.filter(id => newMembers.has(id))
                        .map(id => [id, newMembers.get(id).name])),
                    teams: teams.map(team => ({
                        id: team.id, newName: team.isNew ? team.name.trim() : '', members: [...team.members],
                    })),
                }),
            });
            if (!response.ok) {
                const payload = await response.json().catch(() => ({}));
                throw new Error(payload.message || '팀 설정을 저장하지 못했습니다.');
            }
            if (dialog.open) dialog.close();
            if (dialog.isConnected) await loadOrders('날짜별 팀 설정을 저장했습니다.');
        } catch (error) {
            feedback.textContent = error.message;
        } finally {
            orderHistory.saving = false;
            save.disabled = false;
            if (document.getElementById('dispatch-bulk-save')) updateDispatchSelection();
        }
    };

    feedback.textContent = '';
    memberName.value = '';
    addTeam.hidden = !roster.canAddTeam;
    addMember.closest('.dispatch-roster-new-member').hidden = !roster.canAddTechnician;
    save.disabled = false;
    renderTeams();
    dialog.showModal();
}
