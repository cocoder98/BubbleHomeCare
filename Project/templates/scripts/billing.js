const paymentNames = {CASH:'현금', CARD:'현장 카드', TRANSFER:'계좌이체', ONLINE:'온라인 PG'};
const entryNames = {QUOTE:'견적 확정', PAY:'수납', REFUND:'환불'};

function billLine(label, value) {
    return `<div class="bill-line"><span>${esc(label)}</span><b>${money(value)}</b></div>`;
}

function quoteLines(quote) {
    return (quote.products || []).map(item => billLine(item.title, item.price)).join('') +
        (quote.extra ? billLine('추가 · ' + quote.extraReason, quote.extra) : '') +
        (quote.discount ? billLine('할인 · ' + quote.discountReason, -quote.discount) : '');
}

function billTotals(bill) {
    return `<div class="bill-totals">
        <strong>${esc(bill.state)}</strong>
        ${quoteLines(bill.quote)}
        ${bill.total != null ? billLine('확정 견적',bill.total) : ''}
        ${bill.paid ? billLine('수납액', bill.paid) : ''}
        ${bill.refunded ? billLine('환불액',bill.refunded) + billLine('실결제액',bill.net) : ''}
        ${bill.due ? billLine('미수금', bill.due) : ''}
    </div>`;
}

function customerBill(booking) {
    const bill = booking.billing;
    const result = booking.result;
    const summary = bill && (bill.total || bill.paid) ? billTotals(bill) : '';
    if (!result) return summary;
    return summary + `<h3>작업 결과</h3><p>종료 ${jobTime(result.completed)}</p>
        <p class="job-notes">${esc(result.notes)}</p>
        ${result.targets.map((t,i) => `<strong>제품 ${i+1} · ${esc(jobOutcomes[t.outcome])}</strong>
            <div class="bill-pair">${['BEFORE','AFTER'].map(stage => `<div>
                ${t.photos.filter(p=>p.stage===stage).map((p,j)=>`<button data-result-photo="${p.key}">${stage==='BEFORE'?'작업 전':'작업 후'} 사진 ${j+1}</button>`).join('')}
            </div>`).join('')}</div>`).join('')}`;
}

function bindCustomerPhotos(dialog, booking) {
    const identity = lookupIdentity;
    dialog.querySelectorAll('[data-result-photo]').forEach(button => button.onclick = async () => {
        if (identity !== lookupIdentity || !identity) return;
        button.disabled = true;
        try {
            const response = await fetch('/api/bookings/result-photo', {
                method:'POST', headers:{'Content-Type':'application/json','X-CSRFToken':dispatchCsrfToken()},
                body: JSON.stringify({...identity, receiptNo:booking.receiptNo, key:button.dataset.resultPhoto}),
            });
            if (!response.ok) throw new Error();
            const blob = await response.blob();
            if (identity === lookupIdentity && button.isConnected) button.replaceWith(jobImage(blob,button.textContent));
        } catch {
            if (button.isConnected) dialog.querySelector('#detail-status').textContent = '사진을 불러오지 못했습니다. 잠시 후 다시 조회해 주세요.';
            button.disabled = false;
        }
    });
}

function wonInput(name, label, value, max=2147483647, min=0) {
    return `<label>${esc(label)} (원)<input name="${name}" type="number" inputmode="numeric"
        min="${min}" max="${max}" required value="${value ?? ''}"></label>`;
}

function quoteForm(bill) {
    const quote = bill.quote;
    return `<form data-kind="QUOTE">
        <h3>제품별 최종 견적</h3>
        ${bill.lines.map((line,i) => wonInput('price', line.title + ' · ' + line.hint,
            quote.products?.[i]?.price ?? line.price)).join('')}
        ${wonInput('extra','추가 요금',quote.extra || 0)}
        <label>추가 사유 (고객 공개)<input name="extraReason" maxlength="300" value="${esc(quote.extraReason)}"></label>
        ${wonInput('discount','할인',quote.discount || 0)}
        <label>할인 사유 (고객 공개)<input name="discountReason" maxlength="300" value="${esc(quote.discountReason)}"></label>
        <p><strong data-total></strong></p><button class="primary">견적 확정</button>
    </form>`;
}

function billHistory(row, admin) {
    const refund = admin && row.refundable ? `<details><summary>환불 기록</summary>
        <form data-kind="REFUND" data-payment="${row.id}">
        ${wonInput('amount','환불액',row.refundable,row.refundable,1)}
        <label>환불 사유<input required name="reason" maxlength="300"></label>
        <button>환불 기록 저장</button></form></details>` : '';
    return `<div class="bill-history"><strong>${entryNames[row.kind]} · ${money(row.amount)} ${paymentNames[row.method] || ''}</strong>
        <p>${jobTime(row.at)} · ${esc(row.actor)}</p>
        ${row.details.previousTotal != null ? billLine('변경 전 견적', row.details.previousTotal) : ''}
        ${row.kind === 'QUOTE' ? quoteLines(row.details) : esc(row.details.reason || '')}${refund}</div>`;
}

function renderBill(panel, bill, worker) {
    const editable = !worker || worker.leader;
    const payment = editable && bill.due ? `<form data-kind="PAY">
        <h3>현장 결제 기록</h3>
        <label>결제 수단<select name="method" required><option value="">선택</option>
        <option value="CARD">현장 카드</option><option value="TRANSFER">계좌이체</option><option value="CASH">현금</option>
        </select></label>${wonInput('amount','수납 금액',bill.due,bill.due,1)}
        <button class="primary">수납 기록 저장</button></form>` : '';
    panel.innerHTML = `<p>${esc(bill.customer)} · ${esc(bookingStatusLabels[bill.status])}</p>
        <small>${esc(bill.receipt)}</small>${billTotals(bill)}
        ${editable && bill.canQuote ? quoteForm(bill) : ''}
        ${payment}<p role="alert"></p>
        ${bill.history.length ? '<h3>변경 및 결제 이력</h3>' : ''}
        ${bill.history.slice().reverse().map(row=>billHistory(row,!worker)).join('')}`;
    const quote = panel.querySelector('[data-kind=QUOTE]');
    if (quote) {
        quote.oninput = () => {
            const fields = new FormData(quote);
            const base = fields.getAll('price').reduce((sum,p)=>sum+Number(p),0);
            quote.querySelector('[data-total]').textContent = '최종 금액 ' +
                money(base + Number(fields.get('extra')) - Number(fields.get('discount')));
            quote.elements.extraReason.required = Number(fields.get('extra')) > 0;
            quote.elements.discountReason.required = Number(fields.get('discount')) > 0;
        };
        quote.oninput();
    }
    for (const form of panel.querySelectorAll('form')) {
        form.onsubmit = async event => {
            event.preventDefault();
            if (panel.inert) return;
            const fields = new FormData(form);
            const kind = form.dataset.kind;
            const entry = {receipt:bill.receipt, kind, version:bill.version};
            if (kind === 'QUOTE') {
                Object.assign(entry, {prices:fields.getAll('price').map(Number), extra:Number(fields.get('extra')),
                    discount:Number(fields.get('discount')), extraReason:fields.get('extraReason'),
                    discountReason:fields.get('discountReason')});
            } else {
                Object.assign(entry,{amount:Number(fields.get('amount')),method:fields.get('method'),
                    payment:form.dataset.payment,reason:fields.get('reason')});
            }
            const label = kind === 'QUOTE' ? quote.querySelector('[data-total]').textContent : money(entry.amount);
            if (!confirm(label + ' · ' + entryNames[kind] + ' 내역을 저장할까요?')) return;
            const signature = JSON.stringify(entry);
            if (form.signature !== signature) {
                form.signature = signature;
                form.requestKey = Array.from(crypto.getRandomValues(new Uint8Array(16)),
                    n=>n.toString(16).padStart(2,'0')).join('');
            }
            entry.key = form.requestKey;
            panel.inert = true;
            try {
                const updated = worker ? await postBooking('/api/worker/bill',workerFields({
                    receipt:bill.receipt,team:worker.visit.team,entry:JSON.stringify(entry),
                })) : await postBooking('/api/admin/billing',entry);
                if (!panel.isConnected) return;
                renderBill(panel,updated,worker);
                if (!worker) panel.previousElementSibling.textContent = billingTitle(updated);
                toast(entryNames[kind] + ' 내역을 저장했습니다.');
            } catch (error) {
                const message = panel.querySelector('[role=alert]');
                message.textContent = bookingMessage(error);
                message.scrollIntoView({block:'center'});
            } finally {
                panel.inert = false;
            }
        };
    }
}

function billingTitle(bill) {
    return [bill.customer,bill.receipt,bill.state,bill.due ? '미수금 ' + money(bill.due) : ''].filter(Boolean).join(' · ');
}

function initBilling() {
    const form = document.getElementById('billing-search');
    const panel = document.getElementById('billing-list');
    if (!form) return;
    form.elements.q.value = dashboardReceipt;
    dashboardReceipt = '';
    let request = 0;
    async function load(pageNumber) {
        const current = ++request;
        const query = new URLSearchParams({page:pageNumber,q:form.elements.q.value});
        try {
            const response = await fetch('/api/admin/billing?' + query);
            const data = await response.json();
            if (!panel.isConnected || current !== request) return;
            if (!response.ok) throw new Error(data.message);
            panel.innerHTML = data.bookings.map(bill => `<details><summary>${esc(billingTitle(bill))}</summary>
                <div class="billing"></div></details>`).join('') || '<p>조회된 예약이 없습니다.</p>';
            panel.querySelectorAll('.billing').forEach((node,i)=>renderBill(node,data.bookings[i]));
            if (data.bookings.length === 1 && form.elements.q.value) panel.querySelector('details').open = true;
            panel.insertAdjacentHTML('beforeend',`<p><button data-prev ${data.page<=1?'disabled':''}>이전</button>
                ${data.page} / ${data.pages} <button data-next ${data.page>=data.pages?'disabled':''}>다음</button></p>`);
            panel.querySelector('[data-prev]').onclick = () => load(data.page-1);
            panel.querySelector('[data-next]').onclick = () => load(data.page+1);
        } catch(error) {
            panel.textContent = bookingMessage(error);
        }
    }
    form.onsubmit = event => {event.preventDefault();load(1);};
    load(1);
}
