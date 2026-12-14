# 버블홈케어 챗봇 ERD

챗봇은 기존 `services`의 기본 단가를 참조합니다. 서비스별 작업 안내와 참고 요금은 별도 테이블에 두고, 고객 대화와 답변 이력은 브라우저 페이지 세션 단위로 저장합니다.

```mermaid
erDiagram
    services ||--o| operations_chatserviceguide : "작업 안내와 참고 요금"
    operations_chatconversation o|--o{ operations_chatquestion : "질문과 당시 답변"

    services {
        bigint id PK
        varchar code UK
        varchar name
        int base_price "기본 단가, 미정이면 NULL"
        boolean is_active
    }
    operations_chatserviceguide {
        bigint id PK
        bigint service_id FK, UK
        text scope
        text preparation
        text reference_price
        int starting_price "1대당 시작가"
        varchar starting_price_condition
        json price_variants "세부 유형별 최저가, 최고가, 조건"
    }
    operations_chatconversation {
        bigint id PK
        char token UK "서버에서 관리하는 UUID"
        datetime created_at
    }
    operations_chatquestion {
        bigint id PK
        char request_id UK "재시도 식별 UUID"
        bigint conversation_id FK "이전 기록은 NULL"
        varchar question
        varchar topic
        varchar result
        json reply "고객에게 보낸 답변과 처리 결과"
        datetime created_at
    }
    operations_chatfaq {
        bigint id PK
        varchar question
        text alternatives
        text answer
        boolean is_published
        datetime updated_at
    }
```

게시 FAQ는 질문을 처리할 때 조회합니다. 답변에 사용한 FAQ 번호는 질문의 `reply`에 저장될 수 있고, 당시 답변 문장도 함께 저장됩니다. 미답변 목록은 질문 기록에서 집계합니다.

[공유 ERDCloud](https://www.erdcloud.com/d/WN8byJHx7ujWXREDS)에는 챗봇 테이블 4개와 대화–질문 관계가 반영되어 있습니다. 기존 `services`로 이어지는 챗봇 안내 외래 키는 이 문서와 [MySQL 스키마](erdcloud-mysql.sql)에서 확인할 수 있습니다. 초기 서비스 안내·시작가·세부 요금은 Django 운영 마이그레이션 `0006`부터 `0009`까지 적용하면 등록됩니다. [DB 테이블 안내](table-guide.md)
