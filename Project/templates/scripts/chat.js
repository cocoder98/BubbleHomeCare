async function chatRequest(url, data) {
    const options = data ? {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': dispatchCsrfToken() || ''},
        body: JSON.stringify(data)
    } : {};
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || '상담 서버에 연결할 수 없습니다.');
    return result;
}

const chatApi = '{% url "chat" %}';
const chatAdminApi = '{% url "chat_admin" %}';

async function chatChoose(topic, selection = {}) {
    const panel = document.getElementById('chat-picker');
    const status = document.getElementById('chat-status');
    if (!panel) return;
    status.textContent = '서비스를 불러오는 중입니다.';
    try {
        const data = await chatRequest(chatApi);
        if (!panel.isConnected) return;
        const choices = data.services.map(item => '<option value="' + esc(item.code) + '">' + esc(item.name) + '</option>').join('');
        panel.innerHTML = '<form class="chat-picker-form" data-topic="' + topic + '" onsubmit="submitChatChoice(event)">' +
            '<label>제품 유형<select name="serviceCode" required><option value="">선택해 주세요</option>' + choices + '</select></label>' +
            (topic === 'estimate' ? '<label hidden>세부 유형<select name="priceVariant"></select></label><label>수량<input type="number" name="quantity" min="1" max="20" value="1" required></label>' : '') +
            '<button class="primary">확인</button></form>';
        const form = panel.querySelector('form');
        form.elements.serviceCode.value = selection.serviceCode || '';
        if (topic === 'estimate') {
            const variantSelect = form.elements.priceVariant;
            const updateVariants = () => {
                const guide = data.guides.find(item => item.code === form.elements.serviceCode.value);
                const variants = guide?.priceVariants ?? [];
                variantSelect.disabled = !variants.length;
                variantSelect.closest('label').hidden = !variants.length;
                variantSelect.innerHTML = '<option value="">유형 미지정</option>' + variants.map(item =>
                    '<option value="' + esc(item.label) + '">' + esc(item.label) + '</option>').join('');
            };
            form.elements.quantity.value = selection.quantity || 1;
            form.elements.serviceCode.addEventListener('change', updateVariants);
            updateVariants();
        }
        (form.elements.priceVariant && !form.elements.priceVariant.disabled ? form.elements.priceVariant : form.elements.serviceCode).focus();
        status.textContent = '';
    } catch (error) {
        status.textContent = error.message;
    }
}

function submitChatChoice(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const selected = form.elements.serviceCode.selectedOptions[0];
    const topic = form.dataset.topic;
    const quantity = Number(form.elements.quantity?.value || 1);
    const priceVariant = form.elements.priceVariant?.value || '';
    const question = (priceVariant || selected.textContent) + (topic === 'estimate' ? ' ' + quantity + '대 예상 비용' : ' 청소 범위·방문 준비');
    chatSend({question, topic, serviceCode: selected.value, priceVariant, quantity});
}

function sendChatMessage(event) {
    event.preventDefault();
    const input = event.currentTarget.elements.question;
    const question = input.value.trim();
    if (question) chatSend({question, topic: 'free'}, input);
}

function chatBubble(text, customer = false) {
    const bubble = document.createElement('p');
    bubble.className = customer ? 'chat-bubble chat-user' : 'chat-bubble';
    bubble.textContent = text;
    return bubble;
}

const chatRequestIds = new WeakMap();
let chatPageId;

function appendChatReply(log, question, reply) {
    const response = document.createElement('div');
    response.className = 'chat-response';
    response.append(chatBubble(reply.answer));
    if (reply.choose) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = '제품 선택';
        button.onclick = () => chatChoose(reply.choose, reply);
        response.append(button);
    }
    if (reply.action) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = reply.action === 'booking' ? '예약 신청 화면으로' : '내 예약 확인';
        button.onclick = () => {
            if (reply.action === 'booking') startBooking(reply.serviceCode, reply.quantity, reply.visit, reply.priceVariant);
            else go('예약 목록');
        };
        response.append(button);
    }
    if (reply.supportPhone) {
        const link = document.createElement('a');
        link.className = 'chat-support-call';
        link.href = 'tel:' + reply.supportPhone;
        link.textContent = '상담사에게 전화하기';
        response.append(link);
    }
    if (question) log.append(chatBubble(question, true));
    log.append(response);
}

function loadChatHistory() {
    const panel = document.querySelector('.chat-panel');
    if (!panel) return;
    chatPageId ??= crypto.randomUUID();
    const log = panel.querySelector('#chat-log');
    panel.historyReady = chatRequest(chatApi + '?history=1&pageId=' + chatPageId).then(data => {
        if (!panel.isConnected) return;
        for (const message of data.messages) appendChatReply(log, message.question, message.reply);
    }).catch(() => {
        if (panel.isConnected) panel.querySelector('#chat-status').textContent = '이전 대화를 불러오지 못했습니다.';
    });
}

async function chatSend(data, input, openBooking = false) {
    const panel = document.querySelector('.chat-panel');
    const log = document.getElementById('chat-log');
    const status = document.getElementById('chat-status');
    if (!panel || panel.dataset.busy) return;
    const signature = JSON.stringify(data);
    const pending = chatRequestIds.get(panel);
    const requestId = pending?.signature === signature ? pending.id : crypto.randomUUID();
    chatRequestIds.set(panel, {signature, id: requestId});
    panel.dataset.busy = 'true';
    const userBubble = chatBubble(data.question, true);
    try {
        await panel.historyReady;
        if (!panel.isConnected) return;
        log.append(userBubble);
        if (input) input.value = '';
        status.textContent = '버블홈케어가 답변을 확인하고 있어요…';
        const reply = await chatRequest(chatApi, {...data, requestId, pageId: chatPageId});
        if (!panel.isConnected) return;
        chatRequestIds.delete(panel);
        if (openBooking && reply.action === 'booking') {
            startBooking(reply.serviceCode, reply.quantity, reply.visit, reply.priceVariant);
            return;
        }
        appendChatReply(log, '', reply);
        document.getElementById('chat-picker').replaceChildren();
        status.textContent = '';
    } catch (error) {
        userBubble.remove();
        if (input && !input.value) input.value = data.question;
        status.textContent = error.message + ' 다시 시도해 주세요.';
    } finally {
        delete panel.dataset.busy;
    }
}

let chatAdminData;
let chatAdminTab = 'unanswered';

async function loadChatAdmin() {
    const shell = document.querySelector('.chat-admin');
    if (!shell) return;
    const status = shell.querySelector('#chat-admin-status');
    try {
        const data = await chatRequest(chatAdminApi);
        if (!shell.isConnected) return;
        chatAdminData = data;
        shell.querySelector('#chat-provider').textContent = data.openaiConfigured
            ? 'OpenAI 설정됨 · 자연어 답변'
            : '로컬 규칙 모드 · OpenAI 키 미설정';
        showChatAdmin(chatAdminTab);
        status.textContent = '';
    } catch (error) {
        status.textContent = error.message;
    }
}

function chatAdminItem(text, detail, button) {
    return '<div class="chat-admin-item"><div><strong>' + esc(text) + '</strong><br><small>' + esc(detail) + '</small></div>' + button + '</div>';
}

function showChatAdmin(tab) {
    if (!chatAdminData) return;
    chatAdminTab = tab;
    document.querySelectorAll('.chat-admin-tabs button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.tab === tab)));
    const target = document.getElementById('chat-admin-content');
    if (tab === 'questions') {
        const rows = chatAdminData.conversations.map(item => {
            const id = item.conversation_id ?? 'legacy';
            const title = item.conversation_id ? '고객 대화 #' + item.conversation_id : '이전 질문 기록';
            return chatAdminItem(title, item.count + '건 · ' + chatTimestamp(item.latest),
                '<button type="button" data-conversation="' + esc(id) + '" onclick="openChatConversation(this.dataset.conversation)">대화 보기</button>');
        }).join('');
        target.innerHTML = '<div class="chat-admin-grid"><section class="card"><h2>고객별 대화</h2>' +
            (rows || '<p>아직 기록된 대화가 없습니다.</p>') +
            '</section><section class="card" id="chat-conversation-detail"><p>대화를 선택해 주세요.</p></section></div>';
        return;
    }
    if (tab === 'guides') {
        target.innerHTML = '<div class="chat-admin-grid">' + chatAdminData.guides.map(item =>
            '<form class="card" data-code="' + esc(item.code) + '" onsubmit="saveChatGuide(event)"><h2>' + esc(item.name) + '</h2>' +
            '<label>청소 범위<textarea name="scope" maxlength="1000" required>' + esc(item.scope) + '</textarea></label>' +
            '<label>방문 준비<textarea name="preparation" maxlength="1000" required>' + esc(item.preparation) + '</textarea></label>' +
            '<label>기본 단가 (원, 미정이면 비워두세요)<input name="basePrice" inputmode="numeric" pattern="[0-9]*" maxlength="8" value="' + esc(item.basePrice) + '"></label>' +
            '<label>1대당 시작가 (원)<input name="startingPrice" inputmode="numeric" pattern="[0-9]*" maxlength="8" value="' + esc(item.startingPrice) + '"></label>' +
            '<label>시작가 적용 조건<input name="startingPriceCondition" maxlength="100" placeholder="예: 10평 이하" value="' + esc(item.startingPriceCondition) + '"></label>' +
            '<label>기존 사이트 참고 요금<textarea name="referencePrice" maxlength="1000">' + esc(item.referencePrice) + '</textarea></label>' +
            '<div class="chat-variants">' + item.priceVariants.map(chatVariantFields).join('') + '</div>' +
            '<button type="button" onclick="this.form.querySelector(\'.chat-variants\').insertAdjacentHTML(\'beforeend\',chatVariantFields())">세부 요금 추가</button> ' +
            '<button class="primary">저장</button><p role="status"></p></form>').join('') + '</div>';
        return;
    }
    const list = tab === 'faqs'
        ? chatAdminData.faqs.map((item, index) => chatAdminItem(item.question, item.published ? '게시 중' : '비공개',
            '<button type="button" onclick="editChatFAQ(chatAdminData.faqs[' + index + '])">편집</button>'))
        : chatAdminData.unanswered.map((item, index) => chatAdminItem(item.question, item.count + '건 · ' +
            item.latest.replace('T', ' ').slice(0, 16) + (item.faq ? ' · FAQ 반영 완료' : ' · 검토 대기'),
            '<button type="button" onclick="openUnansweredFAQ(' + index + ')">' + (item.faq ? 'FAQ 보기' : 'FAQ 만들기') + '</button>'));
    target.innerHTML = '<div class="chat-admin-grid"><section class="card"><h2>' +
        (tab === 'faqs' ? 'FAQ 목록' : '미답변 질문') + '</h2>' + (tab === 'faqs' ? '<button type="button" onclick="editChatFAQ()">새 FAQ</button>' : '') +
        (list.join('') || '<p>표시할 항목이 없습니다.</p>') + '</section><div id="chat-faq-editor"></div></div>' +
        '<form class="card" onsubmit="previewChatFAQ(event)"><h2>게시 답변 테스트</h2>' +
        '<label>테스트 질문<input name="question" maxlength="500" required></label>' +
        '<button>답변 확인</button><p class="chat-preview" role="status"></p></form>';
    if (tab === 'faqs') editChatFAQ();
}

function chatVariantFields(item = {}) {
    return '<fieldset class="chat-variant"><legend>세부 요금</legend>' +
        '<label>세부 유형<input class="variant-label" maxlength="80" required value="' + esc(item.label) + '"></label>' +
        '<label>유사 표현 (쉼표로 구분)<input class="variant-aliases" maxlength="300" value="' + esc(item.aliases?.join(', ')) + '"></label>' +
        '<label>최저가 (원)<input class="variant-minimum" type="number" min="0" max="99999999" required value="' + esc(item.minimum) + '"></label>' +
        '<label>최고가 (같으면 정액, 비우면 시작가)<input class="variant-maximum" type="number" min="0" max="99999999" value="' + esc(item.maximum) + '"></label>' +
        '<label>적용 조건<input class="variant-condition" maxlength="100" value="' + esc(item.condition) + '"></label>' +
        '<button type="button" onclick="this.closest(\'.chat-variant\').remove()">세부 요금 제거</button></fieldset>';
}

function chatTimestamp(value) {
    return value.replace('T', ' ').slice(0, 16);
}

async function openChatConversation(id) {
    const target = document.getElementById('chat-conversation-detail');
    target.dataset.current = id;
    target.textContent = '대화 내역을 불러오는 중입니다.';
    try {
        const data = await chatRequest(chatAdminApi + '?conversation=' + encodeURIComponent(id));
        if (!target.isConnected || target.dataset.current !== id) return;
        const heading = id === 'legacy' ? '이전 질문 기록' : '고객 대화 #' + id;
        target.innerHTML = '<h2>' + esc(heading) + '</h2>' + data.questions.map(item => {
            const status = item.result === 'answered' ? '답변 완료' : '미답변 · 상담 안내';
            const answer = item.reply.answer || '이전에 저장된 질문으로 답변 원문이 없습니다.';
            return '<details class="chat-question-detail"><summary><strong>' + esc(item.question) +
                '</strong><small>' + esc(status) + ' · ' + esc(chatTimestamp(item.created_at)) +
                '</small></summary><p class="chat-preview">' + esc(answer) + '</p></details>';
        }).join('');
    } catch (error) {
        if (target.dataset.current === id) target.textContent = error.message;
    }
}

function openUnansweredFAQ(index) {
    const item = chatAdminData.unanswered[index];
    editChatFAQ(chatAdminData.faqs.find(faq => faq.id === item.faq) || {question: item.question});
}

function editChatFAQ(item = {}) {
    const editor = document.getElementById('chat-faq-editor');
    editor.innerHTML = '<form class="card" data-id="' + (item.id || '') + '" onsubmit="saveChatFAQ(event)">' +
        '<h2>' + (item.id ? 'FAQ 수정' : 'FAQ 작성') + '</h2>' +
        '<label>대표 질문<input name="question" maxlength="200" required value="' + esc(item.question) + '"></label>' +
        '<label>유사 표현 (한 줄에 하나)<textarea name="alternatives" maxlength="1000">' + esc(item.alternatives) + '</textarea></label>' +
        '<label>답변<textarea name="answer" maxlength="2000" required>' + esc(item.answer) + '</textarea></label>' +
        '<div class="chat-admin-actions"><button value="draft">' + (item.published ? '저장 및 숨기기' : '초안 저장') +
        '</button><button class="primary" value="published">저장 및 게시</button></div><p role="status"></p></form>';
}

async function saveChatFAQ(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = form.querySelector('[role="status"]');
    const buttons = [...form.querySelectorAll('button')];
    const published = event.submitter?.value === 'published';
    buttons.forEach(button => button.disabled = true);
    try {
        const result = await chatRequest(chatAdminApi, {
            ...Object.fromEntries(new FormData(form)), action: 'faq',
            id: Number(form.dataset.id) || null, published
        });
        if (!form.isConnected) return;
        form.dataset.id = result.id;
        chatAdminTab = 'faqs';
        await loadChatAdmin();
        if (document.getElementById('chat-faq-editor')) editChatFAQ(result);
        const banner = document.getElementById('chat-admin-status');
        if (banner) banner.textContent = published ? '게시했습니다. 다음 관련 질문부터 반영됩니다.' : '비공개로 저장했습니다.';
    } catch (error) {
        status.textContent = error.message;
    } finally {
        buttons.forEach(button => button.disabled = false);
    }
}

async function saveChatGuide(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = form.querySelector('[role="status"]');
    const button = form.querySelector('button.primary');
    button.disabled = true;
    try {
        const priceVariants = [...form.querySelectorAll('.chat-variant')].map(row => {
            const maximum = row.querySelector('.variant-maximum').value;
            return {
                label: row.querySelector('.variant-label').value,
                aliases: row.querySelector('.variant-aliases').value,
                minimum: Number(row.querySelector('.variant-minimum').value),
                maximum: maximum === '' ? null : Number(maximum),
                condition: row.querySelector('.variant-condition').value
            };
        });
        const result = await chatRequest(chatAdminApi, {
            ...Object.fromEntries(new FormData(form)), action: 'guide', serviceCode: form.dataset.code, priceVariants
        });
        applyChatGuides([result]);
        chatAdminData.guides = chatAdminData.guides.map(item => item.code === result.code ? result : item);
        status.textContent = '저장했습니다.';
    } catch (error) {
        status.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}

async function previewChatFAQ(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const status = form.querySelector('[role="status"]');
    try {
        const reply = await chatRequest(chatAdminApi, {action:'preview', question:form.elements.question.value});
        const faq = chatAdminData.faqs.find(item => item.id === reply.faqId);
        status.textContent = reply.answer + (faq ? '\n참조 FAQ · ' + faq.question : '') +
            (reply.source === 'openai' ? '\n처리 방식 · OpenAI' : '\n처리 방식 · 로컬 조회');
    } catch (error) {
        status.textContent = error.message;
    }
}
