# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

Only the latest 0.1.x release receives security fixes.

## Reporting a vulnerability

Please do not open a public issue. Use the **Security** tab of this repository and choose **Report a vulnerability** to send a private report.

Include the affected version, steps to reproduce, the impact you expect, and any proof-of-concept or logs. Remove API keys and personal data first.

## Scope

Reports are especially useful for:

- Exposure of `LLM_API_KEY`, `.env` contents, or other secrets.
- Path traversal or unauthorized file access through image and static-file handling.
- Unsafe file handling when importing a share bundle.
- Risks from serving the app on a LAN with `--host 0.0.0.0`.
- Dependency supply-chain issues in the Python or GitHub Actions toolchain.

## Out of scope

- Correctness or quality of model-generated answers.
- Third-party model services you connect through `LLM_BASE_URL`; report those to their maintainers.
- Your own TTS service and its configuration.
- Inability to reach the app from another device when it was started without `--host 0.0.0.0`; that is expected local-only behavior.

## Response

This is a volunteer, local-first project, so response is best effort. We aim to acknowledge a report within 7 days and to announce the fix once a patched release is available. BoyMath runs on your machine and has no cloud account or hosted service; your data stays local.
