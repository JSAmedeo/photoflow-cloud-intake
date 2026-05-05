# Phase 5 Acceptance Checklist

- [ ] Alembic installed and configured
- [ ] Initial migration exists
- [ ] Existing LAN SQLite database is preserved
- [ ] Migrations run locally
- [ ] Migrations run on 192.168.20.40
- [ ] `migrate-lan.ps1` works
- [ ] `deploy-lan.ps1` works or clearly documents manual restart
- [ ] restore verification script works without touching live data
- [ ] `/api/v1/status` includes build metadata
- [ ] `/admin/status` includes build metadata
- [ ] startup output shows commit/branch and LAN URLs
- [ ] `.env.example` is accurate
- [ ] LAN environment documentation is accurate
- [ ] API key is not exposed in status/admin pages
- [ ] full pytest suite passes locally
- [ ] full pytest suite passes on 192.168.20.40
- [ ] LAN smoke test still passes
