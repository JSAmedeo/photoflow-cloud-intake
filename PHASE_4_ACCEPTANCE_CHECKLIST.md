# Phase 4 Acceptance Checklist

- [ ] `/admin` is available on LAN host
- [ ] admin routes require auth when API key guard is enabled
- [ ] admin home displays status summary
- [ ] status page displays diagnostics
- [ ] recent uploads page displays uploaded photos
- [ ] recent sessions page displays sessions
- [ ] session detail page displays manifest-style barcode view
- [ ] devices page displays registered devices
- [ ] device detail page displays recent device activity
- [ ] photo detail page displays image metadata and preview
- [ ] search by `session_key` works
- [ ] no destructive actions are exposed
- [ ] API key is not exposed in rendered pages
- [ ] full pytest suite passes locally
- [ ] full pytest suite passes on LAN host
- [ ] admin pages validate correctly at `http://192.168.20.40:8000/admin`
