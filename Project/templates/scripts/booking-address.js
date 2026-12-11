function initBookingAddressSearch() {
    const addressDialog = document.getElementById('booking-address-dialog');
    let open;
    const searchForm = addressDialog.querySelector('form');
    const queryInput = addressDialog.querySelector('[data-address-query]');
    const search = addressDialog.querySelector('[data-address-search]');
    const status = addressDialog.querySelector('[data-address-status]');
    const results = addressDialog.querySelector('[data-address-results]');
    let pending;

    function clearResults() {
        pending?.abort();
        pending = undefined;
        search.disabled = false;
        results.replaceChildren();
        results.hidden = true;
        status.textContent = '';
    }

    async function lookupAddress() {
        clearResults();
        const query = queryInput.value.trim();
        if (query.length < 2 || query.length > 150) {
            status.textContent = '검색할 주소를 2~150자로 입력해 주세요.';
            queryInput.focus();
            return;
        }
        const token = dispatchCsrfToken();
        if (!token) {
            status.textContent = '페이지를 새로고침한 뒤 다시 검색해 주세요.';
            return;
        }
        const controller = new AbortController();
        pending = controller;
        search.disabled = true;
        status.textContent = 'TMAP에서 주소를 검색하는 중입니다.';
        try {
            const response = await fetch(open.dataset.addressOpen, {
                method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-CSRFToken': token},
                body: JSON.stringify({query}),
                signal: controller.signal,
            });
            const data = await response.json();
            if (pending !== controller) return;
            if (!response.ok) {
                status.textContent = data.message;
                return;
            }
            for (const result of data.results) {
                const item = document.createElement('li');
                const option = document.createElement('button');
                option.type = 'button';
                option.textContent = result.building ? `${result.address} · ${result.building}` : result.address;
                option.onclick = () => {
                    const form = open.form;
                    form.elements.visitAddress.value = result.address;
                    form.elements.addressSelectionToken.value = result.selectionToken;
                    addressDialog.close();
                    form.elements.visitAddressDetail.focus();
                };
                item.append(option);
                results.append(item);
            }
            results.hidden = data.results.length === 0;
            status.textContent = data.results.length ? '방문 주소를 선택해 주세요.'
                : '검색 결과가 없습니다. 도로명과 건물번호로 다시 검색해 주세요.';
        } catch {
            if (pending === controller) status.textContent = '주소 검색에 실패했습니다. 다시 검색해 주세요.';
        } finally {
            if (pending === controller) {
                pending = undefined;
                search.disabled = false;
            }
        }
    }

    document.addEventListener('click', event => {
        const trigger = event.target.closest('[data-address-open]');
        if (!trigger || addressDialog.open) return;
        open = trigger;
        searchForm.reset();
        clearResults();
        addressDialog.showModal();
    });
    addressDialog.querySelector('[data-address-close]').onclick = () => addressDialog.close();
    searchForm.onsubmit = event => {
        event.preventDefault();
        if (!search.disabled) lookupAddress();
    };
    queryInput.addEventListener('input', clearResults);
    addressDialog.addEventListener('close', clearResults);
}
