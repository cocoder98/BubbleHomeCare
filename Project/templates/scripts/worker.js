const checklist=['작업 전 상태 확인','분해 및 세척 확인','건조 및 조립 확인','작동 점검 완료'];

let workerId = '';
let workerDate = '';
let workerReceipt = '';
let workerSaving = false;

function worker() {
    if (['기사 선택', '오늘의 일정', '내 일정', '작업 상세', '길 안내'].includes(page)) {
        if (page === '오늘의 일정' || !workerDate) workerDate = dispatchToday();
        queueMicrotask(loadWorker);
        return `<section id="visits" class="worker-visits" aria-live="polite">일정을 불러오는 중입니다.</section>`;
    }
    return '<p class="notice">시연 화면입니다. 실제 배정과 작업 기록에 반영되지 않습니다.</p>' + workerDemo();
}

function workerDemo() {
    const r = current();
    switch (page) {
        case '제품 매뉴얼':
            return manual();
        case '작업 체크리스트':
            return card('현장 체크리스트', `{% include "worker/jobs/checklist.html" %}`);
        case '작업 사진':
            return card('작업 전후 사진', `{% include "worker/jobs/photos.html" %}`);
        case '작업 보고서':
            return card('작업 결과', `{% include "worker/jobs/report.html" %}`);
        default:
            return card('결제 확인', `{% include "worker/payment.html" %}`);
    }
}

function toggleCheck(i,on){let r=current();r.checks=on?[...new Set([...r.checks,i])]:r.checks.filter(x=>x!==i);save()}

function finish(){let r=current();if(r.status!=='작업 중'||r.checks.length!==4||r.photos!==2||!val('report').trim())return toast('작업 시작, 체크리스트, 전후 사진, 보고서를 확인하세요');r.report=val('report');r.status='작업 완료';save();go('결제 확인')}

function workerFields(extra = {}) {
    const fields = new FormData();
    for (const [name, value] of Object.entries({technician: workerId, date: workerDate, ...extra})) {
        fields.set(name, value);
    }
    return fields;
}

async function loadWorker() {
    const panel = document.getElementById('visits');
    if (!panel) return;
    try {
        const {technicians} = await postBooking('/api/worker/technicians', workerFields());
        if (!panel.isConnected) return;
        if (!technicians.some(t => String(t.id) === workerId)) workerId = '';
        panel.innerHTML = `{% include "worker/login.html" %}<div data-schedule></div>`;
        panel.querySelector('select').onchange = event => {
            workerId = event.target.value;
            workerReceipt = '';
            go('내 일정');
        };
        panel.querySelector('[type=date]').onchange = event => {
            if (!event.target.value) return;
            workerDate = event.target.value;
            workerReceipt = '';
            go('내 일정');
        };
        if (!workerId) return;
        const {team, crew, visits} = await postBooking('/api/worker/schedule', workerFields());
        if (!panel.isConnected) return;
        const results = panel.querySelector('[data-schedule]');
        const visit = visits.find(v => v.receiptNo === workerReceipt);
        const details = page === '작업 상세' || page === '길 안내';
        const leader = String(crew[0]?.id) === workerId;
        const heading = team ? `<div class="card"><strong>${esc(team)} · ${visits.length}건</strong>
            <p>${crew.map((t,i) => esc(t.display_name) + (i ? '' : ' (대표)')).join(' · ')}</p>
            <small>팀에서 가장 먼저 등록된 기사가 대표입니다.</small></div>` : '';
        if (!details || !visit) {
            results.innerHTML = heading + `{% include "worker/schedule.html" %}`;
            results.querySelectorAll('[data-open-visit]').forEach(button => button.onclick = () => {
                workerReceipt = button.dataset.openVisit;
                go('작업 상세');
            });
            return;
        }
        const address = [visit.visitAddress,visit.visitAddressDetail].filter(Boolean).join(' ');
        const destination = encodeURIComponent(visit.visitAddress);
        const route = visit.coordinates
            ? 'tmap://route?goalx=' + visit.coordinates[1] + '&goaly=' + visit.coordinates[0] + '&goalname=' + destination
            : 'tmap://search?name=' + destination;
        const directions = `{% include "worker/jobs/directions.html" %}`;
        results.innerHTML = heading + (page === '길 안내' ? directions : `{% include "worker/jobs/detail.html" %}`);
        results.querySelector('[data-copy]').onclick = async () => {
            try { await navigator.clipboard.writeText(address); toast('주소를 복사했습니다.'); }
            catch { toast('주소를 선택해 복사해 주세요.'); }
        };
        results.querySelectorAll('[data-photo]').forEach(button => button.onclick = async () => {
            button.disabled = true;
            try {
                const response = await fetch('/api/worker/photo', {
                    method:'POST', headers:{'X-CSRFToken':dispatchCsrfToken()},
                    body:workerFields({receipt:visit.receiptNo, photo:button.dataset.photo}),
                });
                if (!response.ok) throw new Error();
                const image = new Image();
                image.alt = button.textContent;
                image.onload = image.onerror = () => URL.revokeObjectURL(image.src);
                image.src = URL.createObjectURL(await response.blob());
                button.replaceWith(image);
            } catch {
                button.disabled = false;
                toast('사진을 열 수 없습니다. 일정을 다시 확인해 주세요.');
            }
        });
        const advance = results.querySelector('[data-advance]');
        if (advance) advance.onclick = async () => {
            if (workerSaving || !confirm(bookingStatusLabels[visit.next] + ' 상태로 변경할까요?')) return;
            workerSaving = true;
            panel.inert = true;
            try {
                await postBooking('/api/worker/status', workerFields({
                    receipt:visit.receiptNo, team:visit.team, version:visit.version, status:visit.next,
                }));
                if (panel.isConnected) render();
            } catch (error) {
                if (panel.isConnected) results.querySelector('[role=alert]').textContent = bookingMessage(error);
            } finally {
                panel.inert = false;
                workerSaving = false;
            }
        };
    } catch (error) {
        if (panel.isConnected) {
            panel.textContent = bookingMessage(error);
            const retry = document.createElement('button');
            retry.textContent = '다시 조회';
            retry.onclick = render;
            panel.append(retry);
        }
    }
}
