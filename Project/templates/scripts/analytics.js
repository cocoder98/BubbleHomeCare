let dashboardReceipt = '';

function statsTile(title, value, note, target = '') {
    const tag = target ? 'button' : 'div';
    return `<${tag} class="stats-tile" ${target ? `data-destination="${target}"` : ''}>
        ${esc(title)}<strong>${esc(value)}</strong><small>${esc(note)}</small></${tag}>`;
}

function statsCard(title, content, action = '') {
    return `<section class="card"><div class="stats-title"><h3>${esc(title)}</h3>${action}</div>${content}</section>`;
}

function statsLink(label, target, receipt = '') {
    return `<button class="stats-link" data-destination="${target}" data-reference="${esc(receipt)}">${esc(label)}</button>`;
}

function bindStats(panel, periods) {
    panel.querySelectorAll('[data-destination]').forEach(button => button.onclick = () => {
        const target = button.dataset.destination;
        if (target === 'visits' || target === 'waiting') {
            panel.querySelector('[data-section="' + target + '"]').scrollIntoView({block:'center'});
            return;
        }
        dashboardReceipt = button.dataset.reference || '';
        if (target === '작업 할당') {
            dispatchFilters.team = 'all';
            dispatchFilters.date = dispatchToday();
        }
        go(target);
    });
    const readout = panel.querySelector('.readout');
    const bars = panel.querySelectorAll('[data-period]');
    function select(button) {
        const key = button.dataset.period;
        const row = periods[key];
        bars.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
        readout.textContent = `${key} · 순매출 ${money(row.net)} · 수납 ${money(row.paid)} · 환불 ${money(row.refunded)}`;
    }
    for (const bar of bars) bar.onclick = bar.onfocus = () => select(bar);
    const latest = [...bars].reverse().find(b => periods[b.dataset.period].payments || periods[b.dataset.period].refunds);
    if (bars.length) {
        select(latest || bars[bars.length-1]);
        const scroller = panel.querySelector('.stats-chart');
        scroller.scrollLeft = (latest || bars[bars.length-1]).offsetLeft - scroller.offsetLeft - scroller.clientWidth / 2;
    }
}

function salesChart(periods) {
    const values = Object.values(periods).map(row=>row.net);
    const high = Math.max(0,...values);
    const low = Math.min(0,...values);
    const scale = 82 / (high - low || 1);
    const zero = high || low ? high * scale : 82;
    return `<small>막대를 선택하면 수납액과 환불액을 확인할 수 있습니다.</small>
        <div class="stats-chart" style="--zero:${zero}%">${Object.entries(periods).map(([key,row]) => {
            const label = key.length === 7 ? key.slice(5) + '월' : key.slice(5).replace('-', '/');
            const title = key + ' 순매출 ' + money(row.net);
            return `<button type="button" class="stats-bar" data-period="${key}" aria-label="${title}" title="${title}">
                <i class="${row.net<0?'loss':''}" style="top:${zero-Math.max(row.net,0)*scale}%;height:${Math.abs(row.net)*scale}%"></i>
                <small>${label}</small></button>`;
        }).join('')}</div><div class="readout" aria-live="polite"></div>`;
}

function visitList(rows, recent = false) {
    return rows.map(row => `<div class="stats-item"><div>
        ${statsLink(row.customer,'예약 목록',row.receipt)}
        <small>${esc(row.visit.replace('T',' '))} · ${esc(row.team || (row.status==='RECEIVED'?'희망 일정':'팀 미지정'))}
        ${row.sequence ? ' · 방문 '+row.sequence+'번' : ''}</small>
        </div><span class="tag">${esc(bookingStatusLabels[row.status] || row.status)}</span></div>`).join('')
        || `<p class="muted">${recent ? '접수된 예약이 없습니다.' : '오늘 확정된 방문이 없습니다.'}</p>`;
}

function balanceList(data) {
    const rows = [...data.top,...data.pending];
    return `<p>미수 ${data.count}건 · 견적 미확정 ${data.unquoted}건</p>` +
        (rows.map(row=>`<div class="stats-item">${statsLink(row.customer,'결제 관리',row.receipt)}
            <b>${row.amount ? money(row.amount) : '견적 확인'}</b></div>`).join('') ||
        '<p class="muted">확인이 필요한 건이 없습니다.</p>') +
        (rows.length < data.unquoted + data.count ? '<small>항목별 최대 5건 표시</small>' : '');
}

async function readStats(url) {
    const response = await fetch(url, {cache:'no-store'});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || result.message || '통계를 조회할 수 없습니다.');
    return result;
}

async function loadDashboard() {
    const root = document.getElementById('dashboard');
    if (!root) return;
    const panel = root.querySelector('[data-stats]');
    const refresh = root.querySelector('button');
    refresh.disabled = true;
    try {
        const d = await readStats('/api/admin/dashboard');
        if (!root.isConnected) return;
        const counts = d.counts;
        const net = Object.values(d.week).reduce((sum,row)=>sum+row.net,0);
        const done = d.visits.filter(v=>v.status==='COMPLETED').length;
        root.querySelector('[data-date]').textContent = d.today + ' · 한국 시간 기준';
        panel.innerHTML = `<div class="stats-tiles">
            ${statsTile('오늘 순매출',money(d.sales.net),'수납 '+d.sales.payments+'건 · 환불 '+d.sales.refunds+'건','매출 분석')}
            ${statsTile('오늘 방문',d.visits.length+'건','정상 완료 '+done+'건','visits')}
            ${statsTile('전체 접수 대기',(counts.RECEIVED||0)+'건','일정 확정 후 미배정 '+(counts.CONFIRMED||0)+'건',d.waiting.length?'waiting':'예약 목록')}
            ${statsTile('전체 미수금',money(d.balances.amount),'수납 대기 '+d.balances.count+'건','결제 관리')}
        </div><div class="stats-columns">
            ${statsCard('최근 7일 순매출 · '+money(net), salesChart(d.week), statsLink('매출 분석','매출 분석'))}
            ${statsCard('결제 확인',balanceList(d.balances),statsLink('결제 관리','결제 관리'))}
            <div data-section="visits">${statsCard('오늘 방문 일정',visitList(d.visits),statsLink('작업 할당','작업 할당'))}</div>
            <div data-section="waiting">
                ${d.waiting.length ? statsCard('일정 확정 대기',visitList(d.waiting),'<small>접수순 최대 5건</small>') : ''}
                ${statsCard('최근 예약',visitList(d.recent,true),statsLink('예약 목록','예약 목록'))}
            </div>
        </div>
        ${statsCard('전체 예약 · '+Object.values(counts).reduce((a,b)=>a+b,0)+'건',
            '<div class="stats-line">'+Object.entries(bookingStatusLabels).map(([code,name])=>
                `<span class="tag">${esc(name)} ${counts[code]||0}건</span>`).join('')+'</div>')}`;
        bindStats(panel,d.week);
    } catch (error) {
        panel.textContent = bookingMessage(error);
    } finally {
        refresh.disabled = false;
    }
}

function groupTable(groups, title, methods = false) {
    const rows = Object.entries(groups);
    if (!rows.length) return '<p class="muted">해당 기간에 거래가 없습니다.</p>';
    return `<div class="scroll"><table class="amounts"><thead><tr><th>${title}</th><th>수납</th><th>환불</th><th>순매출</th></tr></thead>
        <tbody>${rows.map(([key,row])=>`<tr><td>${esc(methods ? paymentNames[key] || key : key)}</td>
        <td>${money(row.paid)}</td><td>${money(row.refunded)}</td><td class="${row.net<0?'debit':'credit'}">${money(row.net)}</td></tr>`).join('')}
        </tbody></table></div>`;
}

function transactionList(data) {
    if (!data.transactions.length) return '<p class="muted">해당 기간에 거래가 없습니다.</p>';
    return `<div class="scroll"><table><thead><tr><th>거래 일시</th><th>예약자</th><th>구분</th><th>수단</th><th>금액</th></tr></thead>
        <tbody>${data.transactions.map(row => `<tr>
            <td>${esc(row.at.slice(0,16).replace('T',' '))}</td><td>${statsLink(row.customer,'결제 관리',row.receipt)}</td>
            <td>${entryNames[row.kind]}</td><td>${esc(paymentNames[row.method]||row.method)}</td>
            <td class="${row.kind==='PAY'?'credit':'debit'}">${money(row.kind==='PAY'?row.amount:-row.amount)}</td></tr>`).join('')}
        </tbody></table></div>
        ${data.pages > 1 ? `<div class="stats-pager"><button data-page="${data.page-1}" ${data.page===1?'disabled':''}>이전</button>
        ${data.page} / ${data.pages} <button data-page="${data.page+1}" ${data.page===data.pages?'disabled':''}>다음</button></div>` : ''}`;
}

function renderRevenue(panel, data) {
    const total = data.total;
    panel.innerHTML = `<div class="stats-tiles">
        ${statsTile('순매출',money(total.net),'수납액에서 환불액 차감')}
        ${statsTile('수납액',money(total.paid),total.payments+'건 · 부분 결제 포함')}
        ${statsTile('환불액',money(total.refunded),total.refunds+'건 · 환불일 기준')}
        ${statsTile('평균 수납액',money(total.payments ? Math.round(total.paid/total.payments) : 0),'수납 거래 1건 기준')}
        </div>
        ${statsCard(data.start+' ~ '+data.end+' 순매출',salesChart(data.periods)+
            `<details><summary>${data.period==='month'?'월별':'일별'} 상세 보기</summary>${groupTable(data.periods,'기간')}</details>`)}
        <div class="stats-columns">
        ${statsCard('서비스별 매출',groupTable(data.services,'서비스')+'<small>복수 품목 거래는 확정 견적의 품목별 금액 비율로 배분합니다.</small>')}
        ${statsCard('결제 수단별 매출',groupTable(data.methods,'수단',true))}
        </div>
        ${statsCard('대표 기사별 매출',groupTable(data.workers,'기사')+'<small>작업 보고서 담당 기사 기준입니다.</small>')}
        <div id="sales-transactions">${statsCard('거래 내역',transactionList(data))}</div>`;
    bindStats(panel,data.periods);
}

function initRevenue() {
    const form = document.getElementById('sales-filter');
    if (!form) return;
    const panel = document.querySelector('#revenue [data-stats]');
    const {start,end,period} = form.elements;
    let sequence = 0;
    async function load(pageNumber = 1, filters = new FormData(form)) {
        const query = new URLSearchParams(filters);
        query.set('page',pageNumber);
        const request = ++sequence;
        panel.textContent = '거래 내역을 조회하고 있습니다.';
        try {
            const data = await readStats('/api/admin/revenue?' + query);
            if (!panel.isConnected || request !== sequence) return;
            renderRevenue(panel,data);
            panel.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>load(Number(b.dataset.page),filters));
            if (pageNumber > 1) panel.querySelector('#sales-transactions').scrollIntoView();
        } catch (error) {
            if (request === sequence) panel.textContent = bookingMessage(error);
        }
    }
    function choose(range) {
        const today = dispatchToday();
        const first = today.slice(0,7) + '-01';
        const offset = (value,n) => new Date(Date.parse(value)+n*86400000).toISOString().slice(0,10);
        end.value = range === 'previous' ? offset(first,-1) : today;
        start.value = {today,week:offset(today,-6),month:first,previous:end.value.slice(0,7)+'-01',
            year:today.slice(0,4)+'-01-01'}[range];
        period.value = range==='year'?'month':'day';
        form.querySelectorAll('[data-range]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.range===range)));
        load();
    }
    form.querySelectorAll('[data-range]').forEach(button=>button.onclick=()=>choose(button.dataset.range));
    form.oninput = () => form.querySelectorAll('[data-range]').forEach(b=>b.setAttribute('aria-pressed','false'));
    form.onsubmit = event => {event.preventDefault();load();};
    choose('month');
}
