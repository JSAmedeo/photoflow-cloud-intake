# Phase 3 Acceptance Checklist

- [ ] Multi-device simulation script passes against 192.168.20.40
- [ ] Retry/failure simulation script passes against 192.168.20.40
- [ ] Long-run validation script runs successfully
- [ ] Debug endpoints are protected by API-key guard
- [ ] Recent uploads endpoint returns useful data
- [ ] Recent sessions endpoint returns useful data
- [ ] Debug session endpoint returns barcode/session inspection data
- [ ] Debug device endpoint returns recent device activity
- [ ] Request IDs appear in upload lifecycle logs
- [ ] Manifest counts remain correct under multi-device upload
- [ ] Duplicate-safe retries do not create duplicate photos
- [ ] Full pytest suite passes locally
- [ ] Full pytest suite passes on LAN host
