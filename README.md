# LinkedIn Automation Template

[Create your private copy](https://github.com/irieti/linkedin-automation-template/generate)

ChatGPT reads your knowledge base and brand guide, writes the post, generates
the image and saves the finished file on Google Drive. Google Sheets holds the
post text and the private Drive link. GitHub Actions downloads that exact
image and publishes both in one LinkedIn post.

## 1. Prepare Google Drive

Create a folder called `LinkedIn` with `knowledge`, `brand`, and `content`.
Keep company facts and approved source material in `knowledge`. Put the brand
guide and visual references in `brand`. In `content`, create an `images`
folder for finished files and a Google Sheet called **LinkedIn Queue**.

Import `queue-template.csv` into the Sheet and name the tab `Queue`. Keep
the first row intact and format the `publish_at` column as plain text. If you
used the previous seven-column template, add `image_drive_id` in **H1**.
Old posts without a finished image will not publish with this version.

In Google Cloud, enable **Google Sheets API** and **Google Drive API**. Create
a service account and download its JSON key. In Google Drive, share the
spreadsheet with the service-account email as **Editor**. Share the `images`
folder with the same email as **Viewer**. Keep the files private.

## 2. Configure ChatGPT Scheduled

Connect Google Drive in ChatGPT and give the scheduled task access to your
source folders, the image folder and the spreadsheet. Paste
`scheduled-prompt-addendum.txt` into the task and replace the bracketed
placeholders with your links. The prompt makes ChatGPT generate the final
visual, upload it to Drive and record its real private link with the post.
For approval first, change the instruction to set completed rows to
`DRAFT`, then change an approved row to `READY` in Sheets.

This setup depends on the scheduled run having both image generation and a
Drive action that can upload the actual PNG or JPEG. Capabilities and
approvals vary by plan, model, connected app and workspace. If a scheduled
run cannot perform either step, it must report the blocker and leave the row
out of `READY`. For Business and Enterprise workspaces, Workspace Agents
document image generation as an available tool. Verify the Drive upload action
for your chosen connection before relying on that schedule as well.

## 3. Authorize LinkedIn

In LinkedIn Developer Portal, add **Share on LinkedIn** and **Sign In with
LinkedIn using OpenID Connect** to your app. In **OAuth Token Generator**
choose three-legged OAuth and request `w_member_social`, `openid`, and
`profile`. Sign in as the person who should publish. Use the token to call
`GET https://api.linkedin.com/v2/userinfo`; prefix its `sub` with
`urn:li:person:` to get the author URN. Renew the token when it expires.

## 4. Configure GitHub Actions

In your private copy, go to **Settings → Secrets and variables → Actions**.

| Where | Name | Value |
| --- | --- | --- |
| Secrets | `GOOGLE_SERVICE_ACCOUNT_JSON` | Complete service account JSON |
| Secrets | `LINKEDIN_ACCESS_TOKEN` | OAuth access token |
| Variables | `GOOGLE_SHEET_ID` | Part of the sheet URL between `/d/` and `/edit` |
| Variables | `LINKEDIN_AUTHOR_URN` | `urn:li:person:<sub>` |
| Variables | `PUBLISH_ENABLED` | Set to `true` when ready to enable the daily schedule |
| Variables | `LINKEDIN_VERSION` | Optional supported API version, default `202611` |

GitHub does not generate images or need an OpenAI API key. It checks the
queue daily at **09:17 São Paulo time** and processes one due READY row. It
downloads the linked PNG/JPEG, uploads it to LinkedIn, and creates one post
with the image and text. Then it marks the row PUBLISHED and saves its ID.
Do not reorder queue rows while the publisher is running.

Optional: in **Actions → LinkedIn publisher → Run workflow**, use `check`
to verify readability, or `preview` to save a copy of the exact Drive image
as an artifact. Neither mode publishes. If a publication is left in
`SENDING`, check your LinkedIn profile before retrying it.

- [Google Drive in ChatGPT](https://help.openai.com/en/articles/10929079-google-drive-app-and-setup-in-chatgpt)
- [ChatGPT Workspace Agents](https://help.openai.com/en/articles/20001143-chatgpt-workspace-agents-for-enterprise-and-business)
- [LinkedIn OAuth Token Generator](https://www.linkedin.com/developers/tools/oauth/token-generator)
- [GitHub Actions Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
