# AgroCare Project Audit

## Audit date

20 November 2026

## Repository status

- `main` branch
- Existing implementation is a Flask + SQLite + HTML/CSS/JavaScript application.
- Baseline: 21 backend unit tests passed.
- No trained disease or pest checkpoint was present.
- No dataset was present at audit time.

## Existing features

- Responsive single-page frontend for dashboard, detection, disease library and history.
- English and Tamil interface controls.
- Flask API and SQLite catalogue.
- 13 crop/group records and 20 disease guides.
- Database-backed crop search, aliases, scientific names and pagination.
- Disease search and crop-linked symptom guidance.
- Secure in-memory image validation for JPG, JPEG, PNG and WEBP uploads.
- Optional user-supplied PyTorch MobileNetV2 inference adapter.
- Crop-scoped confidence handling and uncertainty results.
- Optional saved detection images and detection-history deletion.
- PDF report generation.
- Dashboard totals and recent history.
- Non-destructive database initialization and legacy database migration.
- JSON-based crop and disease import with validation.

## Incomplete features

- AI disease model is not trained or configured with a real checkpoint.
- Pest classification pipeline and pest catalogue are absent.
- Grad-CAM is absent.
- User registration, login and role-based access are absent.
- Administrator and expert validation dashboards are absent.
- Weather/Open-Meteo and transparent risk alerts are absent.
- Leaflet district reporting and outbreak monitoring are absent.
- Notifications and expert review are absent.
- Dataset acquisition and preprocessing automation is absent.
- Model evaluation reports and training history are absent.
- Deployment configuration is incomplete.

## Broken or fragile areas

- No runtime model is configured, so image diagnosis correctly returns HTTP 503.
- The frontend catalogue initially uses browser fallback data; database-backed content requires the server.
- Image dimension validation is currently minimal and does not test field-leaf relevance.
- History is not associated with a user or crop survey/episode.
- Database reference metadata is incomplete for existing seed records.
- Some frontend controls and catalogue content are not fully translated.
- No CSRF protection, rate limiting or account/session management is implemented.
- The current upload response can expose only opt-in image URLs, which is a good privacy baseline but no access control is implemented.

## Existing AI/ML status

- PyTorch MobileNetV2 loading is implemented lazily.
- Strict state-dictionary loading, crop-scoped class filtering and top-three predictions are implemented.
- A calibrated confidence threshold is mandatory for model configuration.
- Health status distinguishes `not_configured`, `unavailable` and `ready`.
- No real model checkpoint, dataset, held-out evaluation or calibration result exists.
- No pest model or explainability module exists.

## Database issues

- SQLite is suitable for local use but needs migrations for users, roles, pests, weather records, risk alerts and reports.
- Existing catalogue, history and symptom-query tables are functional.
- Foreign keys are enabled for new connections.
- There is no database backup or retention command.
- No per-user isolation exists.
- The reference schema should remain a migration reference, not the only source of runtime schema changes.

## Frontend and UX problems

- The visual system is usable but needs a fuller responsive redesign.
- Navigation and core forms work, but weather, pest, profile, login and admin surfaces do not exist.
- Tamil coverage is partial for catalogue content.
- Offline guide storage is absent.
- Camera support depends on browser capabilities and is not accompanied by pest/history surfaces.

## Security issues

- Authentication and authorization are absent.
- CSRF protection is absent.
- No rate limiting is present.
- No secrets are currently hardcoded in source.
- The app currently has no production server configuration.
- Public deployment is not safe until authentication, private-record access controls and cookies are implemented.

## Missing functionality

- Pest identification, Grad-CAM, dataset scripts, training pipelines, model evaluation, authentication, roles, weather risk, geospatial reports, notifications, expert validation and deployment assets.

## Recommended implementation plan

1. Preserve the existing API and catalogue behavior.
2. Add reproducible dataset download, validation and split scripts.
3. Add complete model training/evaluation scripts and Colab fallback instructions.
4. Add modular AI services and Grad-CAM support only after real model files exist.
5. Add pest endpoints as explicitly unavailable until a real pest checkpoint exists.
6. Add weather and advisory endpoints using sourced, transparent rules.
7. Add migrations and authentication incrementally.
8. Expand tests and deployment documentation.

