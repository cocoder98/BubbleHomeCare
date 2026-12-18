
const menus={customer:['홈','서비스 설명','예약','예약 목록','상담','작업 전후'],admin:['대시보드','예약 목록','작업 할당','상담 관리','챗봇 관리','녹음 파일 관리','AI 상담 분석','고객 관리','제품 관리','모델 매뉴얼','가격 정책','기사 관리','작업 관리','결제 관리','매출 분석','기사 정산','알림 및 설정'],worker:['기사 선택','오늘의 일정','내 일정','작업 상세','길 안내','제품 매뉴얼','작업 체크리스트','작업 사진','작업 보고서','결제 확인']};
const prices = {'벽걸이형': 70000, '스탠드형': 120000, '시스템형': 100000};
const pajuDemoAreas = [
    {code: 'GC', name: '금촌', locations: [
        [37.7702, 126.7747], [37.7628, 126.7798], [37.7587, 126.7671],
        [37.7514, 126.7724], [37.7483, 126.7807],
    ]},
    {code: 'UJ', name: '운정', locations: [
        [37.7360, 126.7510], [37.7305, 126.7594], [37.7256, 126.7671],
        [37.7250, 126.7490], [37.7212, 126.7561],
    ]},
    {code: 'YD', name: '야당', locations: [
        [37.7171, 126.7639], [37.7130, 126.7615], [37.7136, 126.7688],
        [37.7090, 126.7645], [37.7066, 126.7705],
    ]},
];
const pajuDemoAppointments = [
    {date: '2026-12-09', time: '09:00', type: '벽걸이형', qty: 1, status: '예약 확정', tech: '미배정'},
    {date: '2026-12-09', time: '11:00', type: '스탠드형', qty: 1, status: '배정 완료', tech: '박기사'},
    {date: '2026-12-09', time: '14:00', type: '시스템형', qty: 2, status: '배정 완료', tech: '최기사'},
    {date: '2026-12-10', time: '10:00', type: '벽걸이형', qty: 2, status: '접수', tech: '미배정'},
    {date: '2026-12-10', time: '15:00', type: '시스템형', qty: 1, status: '예약 확정', tech: '미배정'},
];
function makePajuDemoBooking(area, number, appointment, coordinates, dateCode = '') {
    const suffix = dateCode ? `${dateCode}-${number}` : `0${number}`;
    return {
        ...appointment,
        id: `BHC-${area.code}-${suffix}`,
        name: `${area.name} 테스트 ${number}`,
        phone: '010-0000-0000',
        address: `파주시 ${area.name} 테스트 방문지 ${number}`,
        coordinates,
        price: prices[appointment.type] * appointment.qty,
        pay: '미결제',
        note: '관리자 기사 배정 테스트용 예약',
        checks: [],
        photos: 0,
        report: '',
    };
}

const additionalDemoDays = [
    {date: '2026-12-05', times: ['09:00', '10:30', '12:00', '15:00', '16:30'], firstLocation: 0},
    {date: '2026-12-09', times: ['12:30', '16:00'], firstLocation: 3},
    {date: '2026-12-10', times: ['09:00', '10:30', '12:00', '13:30'], firstLocation: 0},
];
const pajuDemoBookings = pajuDemoAreas.flatMap((area, areaIndex) => [
    ...area.locations.map((coordinates, index) =>
        makePajuDemoBooking(area, index + 1, pajuDemoAppointments[index], coordinates)),
    ...additionalDemoDays.flatMap(({date, times, firstLocation}) => {
        // December 5 already has one confirmed visit outside these three areas.
        const count = date === '2026-12-05' && areaIndex === 2 ? times.length - 1 : times.length;
        return times.slice(0, count).map((time, index) => {
            const type = pajuDemoAppointments[index].type;
            const appointment = {date, time, type, qty: 1, status: '예약 확정', tech: '미배정'};
            return makePajuDemoBooking(area, index + 6, appointment,
                area.locations[firstLocation + index], date.slice(5).replace('-', ''));
        });
    }),
]);
const seed=[{id:'BHC-1001',name:'김고객',phone:'010-0000-0000',address:'파주시 예시로 10',type:'벽걸이형',qty:1,date:'2026-12-05',time:'10:00',price:70000,status:'접수',tech:'미배정',pay:'미결제',note:'',checks:[],photos:0,report:''},{id:'BHC-1002',name:'이고객',phone:'010-0000-0000',address:'고양시 예시로 20',type:'스탠드형',qty:1,date:'2026-12-05',time:'14:00',price:120000,status:'배정 완료',tech:'박기사',pay:'미결제',note:'',checks:[],photos:0,report:''}, ...pajuDemoBookings];
let data;
try {
    const savedBookings = JSON.parse(localStorage.getItem('bhc-demo'));
    if (Array.isArray(savedBookings)) {
        const savedIds = new Set(savedBookings.map(booking => booking.id));
        const missingBookings = pajuDemoBookings.filter(booking => !savedIds.has(booking.id));
        data = [...savedBookings, ...structuredClone(missingBookings)];
    } else {
        data = structuredClone(seed);
    }
} catch {
    data = structuredClone(seed);
}
let role='customer',page='홈',selected=data[0]?.id,selectedService='',records=[],settings={};const money=n=>Number(n||0).toLocaleString('ko-KR')+'원';const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const btn=(t,js,p=false)=>`<button class="${p?'primary':''}" onclick="${js}">${t}</button>`;const card=(t,b)=>`<section class="card"><h3>${t}</h3>${b}</section>`;const field=(l,id,v='',type='text')=>`<label for="${id}">${l}</label><input id="${id}" type="${type}" value="${esc(v)}">`;const select=(l,id,opts,v)=>`<label>${l}</label><select id="${id}">${opts.map(x=>`<option ${x===v?'selected':''}>${esc(x)}</option>`).join('')}</select>`;const val=id=>document.getElementById(id)?.value||'';const current=()=>data.find(x=>x.id===selected)||data[0];function save(bookings = data){try{localStorage.setItem('bhc-demo',JSON.stringify(bookings));return true}catch{return false}}function toast(t){let e=document.createElement('div');e.className='toast';e.textContent=t;document.body.append(e);setTimeout(()=>e.remove(),2400)}function go(p){if(bookingBusy||workerSaving)return;if(role==='worker' && moveWithinReport(p))return;if(role==='customer')leaveCustomerPage();page=p;render();window.scrollTo(0,0)}function switchRole(r){if(bookingBusy||workerSaving)return;if(role==='worker'){workerId='';workerReceipt=''}if(role==='customer')leaveCustomerPage();role=r;page=r==='customer'?'홈':r==='admin'?'대시보드':'오늘의 일정';render()}function resetDemo(){if(bookingBusy)return;if(confirm('가상 예약 데이터를 초기화할까요?')){data=structuredClone(seed);selectedService='';selected=data[0].id;records=[];resetCustomerDemo();save();switchRole('customer')}}function openJob(id, trigger){if(role==='admin'){openAdminBooking(id,trigger);return}selected=id;go('작업 상세')}function update(k,v){let r=current();if(!r)return;r[k]=v;save();render();toast('데모 상태가 저장되었습니다')}function table(rows){return `<div class="scroll"><table><thead><tr><th>예약번호</th><th>고객</th><th>제품</th><th>일정</th><th>상태</th><th>담당</th><th></th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.id)}</td><td>${esc(r.name)}</td><td>${esc(r.type)}</td><td>${esc(r.date)} ${esc(r.time)}</td><td><span class="tag">${esc(r.status)}</span></td><td>${esc(role === 'admin' ? storedDispatchTeam(r)?.name ?? '미배정' : r.tech)}</td><td><button type="button" data-booking="${esc(r.id)}" onclick="openJob(this.dataset.booking,this)">상세</button></td></tr>`).join('')}</tbody></table></div>`}function info(r){return r?`<p><span class="tag">${esc(r.status)}</span> ${esc(r.id)}</p><h2>${esc(r.name)} · ${esc(r.type)} ${r.qty}대</h2><p>${esc(r.address)} · ${esc(r.date)} ${esc(r.time)}</p><p>견적 ${money(r.price)} / ${esc(role === 'admin' ? storedDispatchTeam(r)?.name ?? '미배정' : r.tech)} / ${esc(r.pay)}</p><p>${esc(r.note)}</p>`:'예약이 없습니다'}

function manual(){return card('모델별 작업 매뉴얼',`{% include "shared/manual.html" %}`)}

function render(){document.getElementById('roles').innerHTML=Object.entries({customer:'고객 홈페이지',admin:'관리자 (데모)',worker:'기사 모바일 (데모)'}).map(([k,v])=>`<button class="${role===k?'active':''}" onclick="switchRole('${k}')">${v}</button>`).join(' ');let nav=menus[role].map(x=>`<button class="${page===x?'active':''}" ${page===x?'aria-current="page"':''} onclick="go('${x}')">${x}</button>`).join('');let content=role==='customer'?customer():role==='admin'?admin():worker();document.getElementById('app').innerHTML=role==='customer'?`<nav class="nav customer-nav" aria-label="고객 메뉴">${nav}</nav><main class="customer-main">${content}</main>`:`<div class="shell"><aside class="side">${nav}</aside><main class="${role==='worker'?'phone':''}"><div class="bar"><h1>${page}</h1>${role==='admin'&&['예약 목록','작업 할당','기사 관리','작업 관리','결제 관리','대시보드','매출 분석','고객 관리','기사 정산'].includes(page)?'':'<small>DEMO</small>'}</div>${content}</main></div>`;if(role==='admin'&&page==='작업 할당')loadOrders();if(role==='admin'&&page==='기사 관리')loadTechnicianDirectory();if(role==='admin'&&page==='예약 목록')loadAdminBookingDirectory()}
