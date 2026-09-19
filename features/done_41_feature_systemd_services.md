# Feature 41: Systemd User Services (backend + frontend)

Install the karaoke backend and frontend as systemd **user** services so they
run continuously and start automatically at boot (user lingering is enabled).

## Installed units

`~/.config/systemd/user/karaoke-backend.service`

```ini
[Unit]
Description=Karaoke backend (FastAPI)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/tom/dev/karaoke/server
Environment=PORT=8001
Environment=DATA_DIR=/home/tom/dev/karaoke/data
Environment=PYTHONUNBUFFERED=1
ExecStart=/home/tom/dev/karaoke/server/.venv/bin/python main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

`~/.config/systemd/user/karaoke-frontend.service`

```ini
[Unit]
Description=Karaoke frontend (Next.js)
After=network-online.target karaoke-backend.service
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/tom/dev/karaoke
Environment=NODE_ENV=production
Environment=PORT=3002
ExecStart=/home/tom/.nvm/versions/node/v22.20.0/bin/node /home/tom/dev/karaoke/node_modules/next/dist/bin/next start -p 3002 -H 0.0.0.0
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

## Setup performed

- Backend venv created at `server/.venv` with Python 3.13 (torch/Demucs wheels
  are not available for the system Python 3.14), deps from
  `server/requirements.txt`.
- Frontend deps installed (`npm install`) and production bundle built
  (`npm run build`).
- Units enabled with `systemctl --user enable --now`.

The frontend must use the nvm Node v22 binary (`/usr/bin/node` is v18, below
Next.js 16's minimum). `NEXT_PUBLIC_API_URL` is inlined at build time and
defaults to `http://localhost:8001`.

## Management

```bash
systemctl --user status  karaoke-backend karaoke-frontend
systemctl --user restart karaoke-backend karaoke-frontend
journalctl --user -u karaoke-backend -f
```

After frontend changes, rebuild before restarting:
`npm run build && systemctl --user restart karaoke-frontend`.

## Verification

- `GET http://localhost:8001/api/health` → `{"status":"ok",...}`
- `GET http://localhost:3002/` → HTTP 200
