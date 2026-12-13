# Чек-лист по методичке

| Критерий | Файлы | Проверка и результат | Статус |
|---|---|---|---|
| Архитектура и модели (15) | `tours/models.py`, `tours/migrations/`, `ER_DIAGRAM.md` | Миграции применены в PostgreSQL 16.16. Тесты проверяют связи, ограничения и каскады. | PASS |
| Представления и формы (15) | `tours/views.py`, `tours/forms.py`, `tours/admin.py` | Проверены CRUD и права гида, валидаторы, отмена через POST и обработка защищённой связи. Каталог, карточка и 360° открыты в Chrome. | PASS |
| Аутентификация и безопасность (15) | `config/settings.py`, `tours/permissions.py`, `tours/tests/` | Проверены регистрация, вход, CSRF, подмена владельца, 404 на чужую бронь, скрытие черновиков, UUID и валидация файлов. Production `check --deploy` без предупреждений. | PASS |
| REST API (15) | `tours/api_views.py`, `tours/serializers.py`, `tours/api_urls.py` | APITestCase проверяет токен и сессии, пагинацию, данные PostgreSQL, сцены, CRUD и объектные права. Browsable API отдаёт HTML. | PASS |
| Тестирование и оптимизация (10) | `tours/tests/`, `benchmark_vr_catalog.py` | 21 из 21 теста пройден. Покрытие 88%. Карточки на трёх турах, 16 → 2 SQL. Полный каталог, 6 SQL на промахе и 5 при попадании. | PASS |
| Docker и CI (15) | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Проверены конфигурация Compose и синтаксис workflow. Фактическая сборка, запуск четырёх контейнеров и выполнение GitHub Actions требуют Docker Engine и удалённого репозитория. | NOT VERIFIED |
| Спецфокус (10) | `services.py`, `signals.py`, `tasks.py` | Redis 7.4.11, TTL 300 с, сброс и повторное заполнение. Отдельный Celery Worker подтвердил бронь из Redis DB 1, код и письмо подтверждены. | PASS |
| Защита (5) | `DEFENSE_GUIDE.md`, `TEAM_RESPONSIBILITIES.md` | Сценарий и обязанности готовы, выступление команды и его хронометраж ещё предстоит проверить. | NOT VERIFIED |

В журнале [services.txt](evidence/services.txt) зафиксированы интеграционные проверки. Тему VR-Travel как самостоятельную адаптацию заданий и формат показа нужно подтвердить с преподавателем.
