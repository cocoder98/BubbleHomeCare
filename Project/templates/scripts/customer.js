function customer() {
    switch (page) {
        case '홈':
            return `{% include "customer/home.html" %}`;
        case '서비스 안내':
        case '가격 안내':
            return serviceCards();
        case 'AI 모델 찾기':
            return card('본체 사진으로 모델 찾기', `{% include "customer/catalog/model-finder.html" %}`);
        case '견적 신청':
            return card('예상 견적 계산',estimateForm());
        case '예약 신청':
            return card('방문 예약 신청',bookingForm());
        case '신청 완료':
            return card('예약 신청이 접수되었습니다', `{% include "customer/booking/confirmation.html" %}`);
        case '예약 조회':
            if(location.protocol==='file:')return card('예약 조회',unavailableServices());
            return card('예약 조회', `{% include "customer/booking/lookup.html" %}`);
        case '상담':
            return card('상담 챗봇 (규칙 기반 시연)', `{% include "customer/support/chat.html" %}`);
        case '작업 안내':
            return card('청소 과정', `{% include "customer/support/work-guide.html" %}`);
        default:
            return card('고객센터', `{% include "customer/support/help-center.html" %}`);
    }
}

function chatSend(){let m=val('message');if(!m)return;chat.push('고객: '+m,'버블홈케어: 가격은 가격 안내에서 확인하고 예약 신청을 진행할 수 있습니다.');render()}

function preview(el,id){let target=document.getElementById(id);target.innerHTML='';if(el.files[0]){let img=document.createElement('img');img.src=URL.createObjectURL(el.files[0]);img.style.cssText='max-width:100%;max-height:180px;border-radius:10px;margin:12px 0';target.append(img)}}

function showCandidates(){document.getElementById('candidates').innerHTML=['예시 모델 A','예시 모델 B','예시 모델 C'].map(x=>btn(x,`document.getElementById('model').value='${x}'`)).join(' ')}
