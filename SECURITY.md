# Security

## Secrets

- Never commit `.env`; it is ignored.
- `LLM_API_KEY`, `DATABASE_URL` password and `ADMIN_TOKEN` must be injected via platform secrets.
- `/api/models` never returns key material; `LLM_EXTRA_MODELS` should use `api_key_env`, not inline `api_key`.
- If a key was ever pasted into chat/screenshot/log, rotate it in the provider console.

## Roles and data access

The demo lets the browser choose `role` (师生用户/部门编辑/审核人/管理员) so the filtering logic is visible.  
**In production, do not trust that field.** Put the app behind SSO/API gateway and derive the role server-side; otherwise a user can select 部门编辑 and query restricted content.

## Admin endpoints

Set a strong `ADMIN_TOKEN` in production. `POST /api/knowledge/reindex` is guarded when the token is non-empty. Consider restricting `/docs`, `/openapi.json`, `/api/admin/*` at the reverse proxy.

## Data

The bundled campus documents are **sample data** (each file says it is not an official regulation). Do not use them as real policy. Replace with reviewed, officially published files and maintain version/audit records.

## Reporting

For a course/demo deployment, open a GitHub issue. For a real campus deployment, follow the university's security incident process.
