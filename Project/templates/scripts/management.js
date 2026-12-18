function managementTable(headings, rows) {
    if (!rows.length) return '<p>조회 결과가 없습니다.</p>';
    return `<div class="scroll"><table><thead><tr>${headings.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
        <tbody>${rows.map(row=>`<tr>${row.map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function managementPanel(id, renderResults) {
    const panel = document.getElementById(id);
    if (!panel) return;
    const form = panel.querySelector('form'), status = panel.querySelector('[role=status]');
    const results = panel.querySelector('[data-results]'), url = '/api/admin/'+id;
    let serial = 0, filters;
    async function load(params, message = '') {
        const request = ++serial;
        status.textContent = '조회 중…';
        results.innerHTML = '';
        try {
            const data = await readStats(url+'?'+new URLSearchParams(params));
            if (request !== serial) return;
            filters = params;
            renderResults(results, data, params, load, save);
            bindStats(results, {});
            status.textContent = message;
        } catch (e) {
            if (request === serial) status.textContent = e.message;
        }
    }
    async function save(body, editor) {
        const request = ++serial;
        const buttons = editor.querySelectorAll('button');
        buttons.forEach(b=>b.disabled=true);
        const output = editor.querySelector('output');
        output.textContent = '저장 중…';
        try {
            await postBooking(url, body);
            if (request === serial) await load(filters, '저장했습니다.');
        } catch (e) {
            output.textContent = e.message;
            buttons.forEach(b=>b.disabled=false);
        }
    }
    if (form.elements.month) form.elements.month.value = dispatchToday().slice(0,7);
    form.oninput = () => {
        serial++;
        results.innerHTML = '';
        status.textContent = '조건을 변경했습니다. 조회를 눌러 주세요.';
    };
    form.onsubmit = e => {
        e.preventDefault();
        load(Object.fromEntries(new FormData(form)));
    };
    form.requestSubmit();
}

function loadCustomers() {
    managementPanel('customers', (panel, data, filters, load, save)=>{
        const c = data.detail;
        const rows = data.rows.map(r=>[
            `<button class="stats-link" data-person="${r.id}">${esc(r.name)}</button>`, esc(r.phone),
            r.count, r.visits + (r.visits >= 2 ? ' · 재방문' : ''), money(r.net), money(r.due),
        ]);
        const pager = `<div class="stats-pager"><button data-page="${data.page-1}" ${data.page===1?'disabled':''}>이전</button>
            ${data.page} / ${data.pages}<button data-page="${data.page+1}" ${data.page===data.pages?'disabled':''}>다음</button></div>`;
        panel.innerHTML = statsCard(`고객 ${data.count}명 · 재방문 ${data.returning}명`,
            managementTable(['고객명','연락처','예약','이용','누적 순매출','미수금'], rows), pager);
        panel.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>load({...filters,page:b.dataset.page,id:''}));
        panel.querySelectorAll('[data-person]').forEach(b=>b.onclick=()=>load({...filters,id:b.dataset.person}));
        if (!c) return;
        const visits = c.history.map(h=>[
            statsLink(h.receipt,'예약 목록',h.receipt), esc(h.visit?.slice(0,16).replace('T',' ') || '미정'),
            esc(h.services), esc(bookingStatusLabels[h.status] || h.status), money(h.net), statsLink(money(h.due),'결제 관리',h.receipt),
        ]);
        panel.insertAdjacentHTML('afterbegin',statsCard(c.name+' · '+c.phone,
            `<form><label>관리자 전용 메모<textarea name="note" maxlength="1000" rows="2">${esc(c.note)}</textarea></label>
            <button class="primary">메모 저장</button> <output></output></form>
            ${managementTable(['예약번호','방문 예정일','서비스','상태','순매출','미수금'],visits)}`));
        const editor = panel.querySelector('form');
        editor.onsubmit = e=>{
            e.preventDefault();
            save({id:c.id, receipt:c.history[0].receipt, revision:c.revision, note:editor.elements.note.value},editor);
        };
    });
}

function loadSettlements() {
    managementPanel('settlements', (panel, data, filters, load, save)=>{
        const sum = key => data.rows.reduce((total,r)=>total+r[key],0);
        const rows = data.rows.map(r=>{
            const s = r.record;
            const state = s?.paid ? '지급 기록' : s?.confirmed ? '확정' : s ? '초안' : '미작성';
            return [`<button class="stats-link" data-worker="${r.id}">${esc(r.name)} · #${r.id}</button>`,
                r.completed,r.partial,r.unable,money(r.paid),money(r.refunded),money(r.net),
                s ? money(s.amount) : '—',state+(s && s.net!==r.net?' · 매출 변동':'')];
        });
        panel.innerHTML = `<div class="stats-tiles">
            ${statsTile('완료 · 부분 완료',sum('completed')+sum('partial')+'건','방문 불가 '+sum('unable')+'건')}
            ${statsTile('기사 순매출',money(sum('net')),'환불 '+money(sum('refunded')))}
            ${statsTile('확정 후 지급 대기',money(data.rows.reduce((n,r)=>n+(r.record?.confirmed&&!r.record.paid?r.record.amount:0),0)),'초안 제외')}
            ${statsTile('담당자 미지정',money(data.unassigned.net),'기사 정산 제외','매출 분석')}
            </div>${statsCard(filters.month+' 기사별 실적 · 이름을 눌러 정산',managementTable(
                ['기사','완료','부분','불가','수납','환불','순매출','정산액','상태'],rows))}<div data-editor></div>`;
        const edit = r=>{
            const s = r.record, locked = s?.confirmed, disabled = locked?'disabled':'';
            const box = panel.querySelector('[data-editor]');
            box.innerHTML = statsCard(filters.month+' · '+r.name+' #'+r.id, `
                <p>순매출 × 수당률 (원 미만 내림) + 조정액 · 지급 기록은 실제 송금을 실행하지 않습니다.</p>
                ${s && s.net!==r.net?`<p>저장 당시 ${money(s.net)} → 현재 ${money(r.net)} · ${locked?'지급 전 변동 내역 확인 필요':'현재 기준으로 재계산'}</p>`:''}
                <form><div class="stats-tools">
                    <label>수당률 (%)<input name="rate" type="number" required min="0" max="100" value="${s?.rate??''}" ${disabled}></label>
                    <label>조정액 (원)<input name="adjustment" type="number" required value="${s?.adjustment??0}" ${disabled}></label>
                    <label>조정 사유<input name="reason" maxlength="300" value="${esc(s?.reason)}" ${disabled}></label>
                </div><h3></h3>
                ${locked?`확정 ${s.confirmed.replace('T',' ')} · ${s.paid?'지급 기록 '+s.paid.replace('T',' '):s.net===r.net?'<button value="pay">지급 완료 기록</button>':'지급 보류'}`:
                '<button value="draft">초안 저장</button> <button class="primary" value="confirm">정산 확정</button>'}
                <output></output></form>`);
            const editor = box.querySelector('form'), fields = editor.elements;
            editor.oninput = ()=>{
                const amount = locked ? s.amount : Math.floor(r.net*Number(fields.rate.value)/100)+Number(fields.adjustment.value);
                editor.querySelector('h3').textContent = fields.rate.value ? '정산액 '+money(amount) : '수당률을 입력하세요.';
            };
            editor.oninput();
            editor.onsubmit = e=>{
                e.preventDefault();
                const action = e.submitter?.value;
                if (!action || (action==='confirm' && !confirm('확정하면 수정할 수 없습니다. 정산을 확정할까요?'))
                    || (action==='pay' && !confirm('실제 지급을 마쳤나요? 지급 완료로 기록합니다.'))) return;
                save({month:filters.month,id:r.id,revision:s?.revision||0,net:r.net,action,
                    rate:Number(fields.rate.value),adjustment:Number(fields.adjustment.value),reason:fields.reason.value},editor);
            };
            box.scrollIntoView({block:'nearest'});
        };
        panel.querySelectorAll('[data-worker]').forEach((b,i)=>b.onclick=()=>edit(data.rows[i]));
    });
}
