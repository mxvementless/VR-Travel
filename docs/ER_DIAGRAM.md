# Модель данных VR-Travel

```mermaid
erDiagram
    USER ||--o{ VR_TOUR : "ведёт"
    USER ||--o{ BOOKING : "оформляет"
    USER ||--o{ REVIEW : "пишет"
    DESTINATION ||--o{ VR_TOUR : "содержит"
    VR_TOUR ||--o{ PANORAMA_SCENE : "состоит из"
    VR_TOUR ||--o{ BOOKING : "бронируется"
    VR_TOUR ||--o{ REVIEW : "оценивается"
    VR_TOUR ||--o{ TOUR_TAG : "включает"
    TAG ||--o{ TOUR_TAG : "описывает"
    DESTINATION {
        bigint id PK
        string name
        string country
        string region
        decimal latitude
        decimal longitude
        string cover
    }
    USER {
        int id PK
        string username UK
    }
    VR_TOUR {
        bigint id PK
        bigint destination_id FK
        int guide_id FK
        string slug UK
        int duration_minutes
        decimal price
        bool is_published
    }
    TAG {
        bigint id PK
        string slug UK
    }
    TOUR_TAG {
        bigint tour_id FK
        bigint tag_id FK
    }
    PANORAMA_SCENE {
        bigint id PK
        bigint tour_id FK
        int order
        string panorama_url
        string image
        json hotspots
    }
    BOOKING {
        bigint id PK
        int user_id FK
        bigint tour_id FK
        datetime scheduled_at
        string status
        string vr_code UK
        datetime notified_at
    }
    REVIEW {
        bigint id PK
        int user_id FK
        bigint tour_id FK
        int rating
        string comment
    }
```

- `TOUR_TAG` — автоматически созданная связующая таблица поля ManyToMany.
- Пара «тур, порядок» уникальна для сцен. Пара «пользователь, тур» уникальна для отзывов.
- `PROTECT` сохраняет локации и гидов, связанные с турами, и туры с бронированиями. При удалении свободного тура его сцены и отзывы удаляются каскадно.
- Отмена сохраняет запись бронирования. Сервер перестаёт показывать отменённый код, а задача подтверждения пропускает такую запись.
