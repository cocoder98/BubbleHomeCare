const jobOutcomes = {DONE:'정상 완료', PARTIAL:'부분 완료', UNABLE:'작업 불가'};
const jobTime = value => value ? new Date(value).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}) : '진행 중';

function jobRecord(report, editable) {
    return `{% include "worker/jobs/report.html" %}`;
}

function jobImage(blob, label) {
    const image = new Image();
    image.alt = label;
    image.onload = image.onerror = () => URL.revokeObjectURL(image.src);
    image.src = URL.createObjectURL(blob);
    return image;
}

function bindJobPhotos(container, report, admin = false) {
    container.querySelectorAll('[data-job-photo]').forEach(button => button.onclick = async () => {
        if (button.nextElementSibling?.tagName === 'IMG') {
            button.nextElementSibling.remove();
            button.textContent = button.dataset.label;
            return;
        }
        button.dataset.label = button.textContent;
        button.disabled = true;
        const photo = button.dataset.jobPhoto;
        try {
            const response = admin
                ? await fetch('/api/admin/reports/' + encodeURIComponent(report.receipt) + '/photos/' + photo)
                : await fetch('/api/worker/job-photo', {method:'POST', headers:{'X-CSRFToken':dispatchCsrfToken()},
                    body:workerFields({receipt:report.receipt, photo})});
            if (!response.ok) throw new Error();
            const image = jobImage(await response.blob(), button.textContent);
            button.after(image);
            button.textContent = '사진 닫기';
        } catch {
            container.querySelector('[role=alert]').textContent = '사진을 열 수 없습니다.';
        } finally {
            button.disabled = false;
        }
    });
}

function moveWithinReport(destination) {
    const form = document.querySelector('#visits form');
    if (!form || !reportPages.includes(destination)) return false;
    const section = { '작업 체크리스트': '.job-checks', '작업 사진': '.job-images', '작업 보고서': '[name=notes]' };
    (form.querySelector(section[destination]) || form).scrollIntoView({block:'center'});
    page = destination;
    document.querySelector('.phone h1').textContent = page;
    document.querySelectorAll('.side button').forEach(button => {
        button.classList.toggle('active', button.textContent === page);
        if (button.textContent === page) button.setAttribute('aria-current','page');
        else button.removeAttribute('aria-current');
    });
    return true;
}

async function loadVisitReport(results, visit, leader) {
    const {report} = await postBooking('/api/worker/report', workerFields({receipt:visit.receiptNo}));
    if (!results.isConnected) return;
    const editable = leader && visit.status === 'IN_PROGRESS' && !report?.completed;
    results.innerHTML = btn('작업 상세로', "go('작업 상세')") +
        (report ? `<form class="card">${jobRecord(report, editable)}</form>` : '<p>작업을 시작하면 보고서를 작성할 수 있습니다.</p>');
    if (!report) return;
    const form = results.querySelector('form');
    bindJobPhotos(form, report);
    if (!editable) return;
    form.querySelectorAll('input[type=file]').forEach(input => input.onchange = () => {
        input.parentElement.querySelector('[data-preview]').replaceChildren(...Array.from(input.files, file => jobImage(file, file.name)));
    });
    if (page === '작업 사진') form.querySelector('.job-images')?.scrollIntoView();
    form.onsubmit = async event => {
        event.preventDefault();
        const finish = event.submitter?.hasAttribute('data-finish');
        if (workerSaving || (finish && !confirm('저장 후 작업을 종료할까요? 종료한 보고서는 수정할 수 없습니다.'))) return;
        const context = {receipt:visit.receiptNo, team:visit.team, version:visit.version};
        const body = workerFields({...context, revision:report.revision});
        for (const [key,value] of new FormData(form)) {
            if (value instanceof File && !value.name) continue;
            body.append(key,value);
        }
        workerSaving = true;
        const panel = results.closest('#visits');
        panel.inert = true;
        const status = form.querySelector('[role=alert]');
        status.textContent = '저장 중입니다.';
        try {
            const saved = await postBooking('/api/worker/save-report', body);
            report.revision = saved.revision;
            if (finish) {
                try {
                    await postBooking('/api/worker/status',workerFields({...context, revision:saved.revision, status:'COMPLETED'}));
                } catch (error) {
                    await loadVisitReport(results, visit, leader);
                    results.querySelector('[role=alert]').textContent = '임시 저장했습니다. ' + bookingMessage(error);
                    return;
                }
            }
            render();
            toast(finish ? '작업을 종료했습니다.' : '임시 저장했습니다.');
        } catch (error) {
            status.textContent = bookingMessage(error);
        } finally {
            workerSaving = false;
            panel.inert = false;
        }
    };
}

async function loadJobReports(number = 1) {
    const panel = document.getElementById('admin-reports');
    if (!panel) return;
    try {
        const response = await fetch('/api/admin/reports?page=' + number);
        const data = await response.json();
        if (!response.ok) throw new Error(data.message);
        if (!panel.isConnected) return;
        panel.innerHTML = '<button type="button" data-reload>새로고침</button>' +
            (data.reports.map(r => `<details><summary>${jobTime(r.started)} · ${esc(r.customer)} · ${esc(r.technician)} 기사 ·
                ${jobOutcomes[r.outcome] || (r.completed ? '작업 종료' : '작성 중')}</summary>
                <small>${esc(r.receipt)}</small>${jobRecord(r,false)}</details>`).join('') || '<p>등록된 보고서가 없습니다.</p>') +
            `<p><button data-prev ${data.page<=1?'disabled':''}>이전</button> ${data.page} / ${data.pages}
             <button data-next ${data.page>=data.pages?'disabled':''}>다음</button></p>`;
        panel.querySelector('[data-reload]').onclick = () => loadJobReports(data.page);
        panel.querySelector('[data-prev]').onclick = () => loadJobReports(data.page-1);
        panel.querySelector('[data-next]').onclick = () => loadJobReports(data.page+1);
        panel.querySelectorAll('details').forEach((element,i) => bindJobPhotos(element,data.reports[i],true));
    } catch (error) {
        panel.textContent = bookingMessage(error);
    }
}
