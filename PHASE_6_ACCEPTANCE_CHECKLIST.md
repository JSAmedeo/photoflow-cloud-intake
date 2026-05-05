# Phase 6 Acceptance Checklist

- [x] StorageService abstraction exists
- [x] LocalDiskStorageService preserves existing upload paths
- [x] Photo file retrieval still works by photo_uid
- [x] Repository layer exists for core entities
- [x] Service layer exists for core workflows
- [x] Photo upload route delegates to PhotoUploadService
- [x] Idempotency behavior unchanged
- [x] Manifest aggregation behavior unchanged
- [x] API key auth behavior unchanged
- [x] Admin auth behavior unchanged
- [x] Config profiles added
- [x] Unsupported backend config fails clearly
- [x] /api/v1/status shows runtime profile info
- [x] /admin/status shows runtime profile info
- [x] CLOUD_READINESS.md created
- [x] Full pytest suite passes locally
- [ ] Full pytest suite passes on 192.168.20.40
- [ ] LAN smoke test passes
- [ ] Multi-device simulation still passes
- [ ] Retry/failure simulation still passes

