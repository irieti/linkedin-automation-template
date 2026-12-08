# LinkedIn Automation Template

## Скопировать готовый репозиторий

На GitHub нажми **Use this template → Create a new repository**. Выбери
**Private** для своей копии. В копии открой **Settings → Secrets and variables
→ Actions**. В разделе 3 ниже перечислены два секрета и три переменные.
Секреты GitHub и переменные настраиваются в каждой копии отдельно.
Если ты уже подключила Google и LinkedIn, переходи сразу к разделу 3.

ChatGPT сохраняет план в Google Doc и добавляет черновики в очередь Google
Sheets. Ты проверяешь записи и ставишь READY. GitHub Actions проверяет очередь
в облаке и отправляет один готовый пост в личный профиль. Ноутбук можно
выключить. Посты могут быть текстовыми или с картинкой.

## 1. Подготовить очередь

В папке Google Drive `linkedIn/content` создай Google-таблицу. Импортируй
`queue-template.csv` и назови вкладку `Queue`. Колонка `publish_at` должна
быть в формате **Обычный текст**. Используй время со смещением, например
`2026-12-15T09:00:00-03:00`. Сохрани порядок колонок и не сортируй очередь
во время выполнения workflow.

Добавь содержимое `scheduled-prompt-addendum.txt` к текущему промпту
ChatGPT Scheduled и подставь ссылку на таблицу. Проверь, что запись в Sheets
доступна именно запланированной задаче. Если она требует подтверждения,
черновики можно переносить из плана в очередь вручную.

В Google Cloud включи **Google Sheets API**, создай сервисный аккаунт и выдай
ему доступ **Редактор** только к этой таблице через кнопку Share. JSON-ключ
этого аккаунта понадобится в GitHub. В организации создание JSON-ключей
может быть отключено. В таком случае нужно настроить Workload Identity
Federation и изменить способ авторизации в workflow.

## 2. Подготовить доступ LinkedIn

В приложении **Post Automation** проверь продукты **Share on LinkedIn** и
**Sign In with LinkedIn using OpenID Connect**. В генераторе токенов выбери
**3-legged OAuth** и разрешения `w_member_social`, `openid`, `profile`.
Подтверди доступ, войдя в личный профиль. Для определения автора вызови
`GET https://api.linkedin.com/v2/userinfo` с этим Bearer-токеном. Из поля
`sub` составь `urn:li:person:<sub>`. Срок действия токена проверь в генераторе.
Токен нужно заменять до истечения срока.

## 3. Настроить GitHub Actions

Загрузи **содержимое архива** в корень приватного репозитория в основную
ветку. Убедись, что GitHub видит файл `.github/workflows/publish.yml`,
включая скрытую папку `.github`.

В репозитории открой **Settings → Secrets and variables → Actions**.

| Вкладка | Имя | Значение |
| --- | --- | --- |
| Secrets | `GOOGLE_SERVICE_ACCOUNT_JSON` | Полное содержимое JSON-ключа сервисного аккаунта |
| Secrets | `LINKEDIN_ACCESS_TOKEN` | OAuth-токен LinkedIn |
| Variables | `GOOGLE_SHEET_ID` | Фрагмент URL таблицы между `/d/` и `/edit` |
| Variables | `LINKEDIN_AUTHOR_URN` | `urn:li:person:<sub>` |
| Variables | `LINKEDIN_VERSION` | Необязательно. По умолчанию `202611`. При необходимости задай поддерживаемую версию YYYYMM |
| Variables | `PUBLISH_ENABLED` | Поставь `true` после ручного теста для ежедневных запусков |

Для текстовых постов оставляй `image_prompt` и `alt_text` пустыми. Для
генерации картинок заполни оба поля, добавь секрет `OPENAI_API_KEY` и
переменную `OPENAI_IMAGE_MODEL` с доступной моделью Images Edits, например
`gpt-image-2.5-sunburst`. Отредактируй `brand/style.md` и положи до четырёх
одобренных PNG в `brand/references/`. OpenAI получает эти файлы как
референсы при генерации. При фактической публикации картинка генерируется
заново, поэтому результат может отличаться от предпросмотра.

## 4. Провести первый запуск

1. Открой **Actions → LinkedIn publisher → Run workflow** и выбери **check**.
   Workflow проверит очередь без отправки в LinkedIn.
2. Для поста с картинкой можешь отдельно запустить **preview**. Workflow
   сгенерирует файл `preview.png` и приложит его к запуску без публикации.
3. Для реального теста поставь одному посту `READY` и укажи время, которое
   уже наступило. Выбери **publish**. Пост будет публичным. После успешного
   вызова скрипт запишет `PUBLISHED` и его LinkedIn URN в таблицу.
4. Добавь переменную `PUBLISH_ENABLED=true`. GitHub будет проверять очередь
   каждый день в **09:17 по Сан-Паулу**. Это время проверки, а не точное
   время из каждой строки. Если время поста наступило позже проверки,
   он попадёт в следующий запуск. Cron можно изменить в `publish.yml`.

Если LinkedIn явно отклонил запрос, строка помечается `FAILED`. После
исправления ошибки верни её в `READY`. Если строка осталась `SENDING`,
сначала проверь профиль. При неизвестном результате автоматическая
отправка этой строки пропускается, чтобы избежать дубля.

- [GitHub Actions Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [Расписание GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule)
- [Авторизация LinkedIn](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2)
- [LinkedIn Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api)
