# Phase 2 Acceptance Checklist

- [ ] `/api/v1/status` returns useful diagnostics
- [ ] status endpoint respects API-key guard
- [ ] disk free space is reported
- [ ] upload directory existence/writability is reported
- [ ] backend counts are reported
- [ ] last activity timestamps are reported
- [ ] upload size limit works
- [ ] unsupported content types are rejected
- [ ] upload error messages are mobile-friendly
- [ ] structured logs are readable
- [ ] startup output is clear
- [ ] backup verification script works
- [ ] cleanup script supports dry-run
- [ ] cleanup script requires explicit execute flag
- [ ] LAN smoke test passes
- [ ] full pytest suite passes
