# Security

## Secrets

- Every secret resolves from Vault at startup.
- `.env` is limited to local bootstrap values such as Vault address/token and ports.
- App code must not call `os.getenv` outside the settings adapter.
- The API refuses to boot in strict mode if Vault or required secrets are unavailable.
- MinIO credentials are server-side only. Colab and frontend clients talk to MLflow/API services, never directly to MinIO.

## Authentication

- JWT access tokens are sent as `Authorization: Bearer <token>`.
- JWT payloads must not contain secrets or sensitive user data.
- `401` means unauthenticated: missing token, expired token, or bad signature.
- `403` means authenticated but not authorized.
- Roles: `user` and `admin`.

## Redaction

Redaction runs before logs, traces, or memory writes leave a service boundary. Initial patterns:

- GitHub tokens.
- OpenAI/Azure OpenAI keys.
- Generic API keys and bearer tokens.
- Password-like fields.
- Private keys.
- Email addresses in logs where not needed for debugging.

## Widget Origin Allowlisting

- Allowed origins are stored per widget in Postgres.
- CORS and `Content-Security-Policy: frame-ancestors` are derived from widget config, not hardcoded env vars.
- The Friday demo must show an allowed host working and a blocked host failing in the browser.

## Model Artifacts

- Training notebooks log artifacts through the MLflow Tracking Server.
- MLflow stores artifacts in MinIO using server-side S3-compatible credentials.
- Backend services load models through MLflow registry URIs, not hardcoded MinIO object paths.
