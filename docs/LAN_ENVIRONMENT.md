# LAN Environment

The dedicated LAN runtime host is:

```text
192.168.20.40
```

Main development happens on a separate machine. The normal workflow is:

```text
develop locally
commit/push
pull on 192.168.20.40
restart backend
test from LAN/mobile
```

`.env` should never be committed.

Plainly: .env should never be committed.

## Recommended LAN Values

```text
API_HOST=0.0.0.0
API_PORT=8000
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.20.40
PHOTOFLOW_API_KEY=<shared staging key>
ENVIRONMENT=lan
STORAGE_BACKEND=local
DATABASE_BACKEND=sqlite
AUTH_MODE=api-key
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp
MIN_FREE_DISK_MB=1024
APP_VERSION=0.5.0-lan
```

## Variables

`API_HOST`: Bind host for Uvicorn. Use `0.0.0.0` on the LAN host.

`API_PORT`: Uvicorn port. The LAN backend currently uses `8000`.

`DATABASE_URL`: SQLAlchemy database URL. Phase 5 still uses SQLite on LAN.

`UPLOAD_DIR`: Directory for uploaded files. On LAN, keep this outside the repo.

`LAN_IP`: Address shown in status/startup output for mobile-ready URLs.

`PHOTOFLOW_API_KEY`: Optional shared staging key for protected routes and admin
access. Do not commit or print the real value.

`ENVIRONMENT`: Runtime profile. Use `lan` on `192.168.20.40`.

`STORAGE_BACKEND`: Phase 6 supports only `local`. Other values fail clearly.

`DATABASE_BACKEND`: Phase 6 supports only `sqlite`. Other values fail clearly.

`AUTH_MODE`: Phase 6 supports only `api-key`. Other values fail clearly.

`MAX_UPLOAD_MB`: Maximum accepted upload size in megabytes.

`ALLOWED_UPLOAD_CONTENT_TYPES`: Comma-separated image content types accepted by
the upload endpoint.

`MIN_FREE_DISK_MB`: Warning threshold used by `/api/v1/status`.

`APP_VERSION`: Version label exposed in status/admin build metadata.

## Useful URLs

```text
API:    http://192.168.20.40:8000/api/v1
Status: http://192.168.20.40:8000/api/v1/status
Docs:   http://192.168.20.40:8000/docs
Admin:  http://192.168.20.40:8000/admin
```
