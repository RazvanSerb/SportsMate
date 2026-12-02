# SportsMate -> "Organise. Play. Connect."

> A monolith platform for local sports events. The React app enters through Kong. One Flask process owns auth, events, trust, social and database access.

### What changed from the microservices

The previous version ran five containers: auth, events, trust, social and an io-service. Kong sent the browser to one of the four public containers. That container could not call a function in the io-service, so it sent a second HTTP request. The io-service was the only container that ran SQL.

Those five programs are now one container, built from `services/`. Kong is unchanged and still exposes the same `/api/...` paths. Each path is served by a Flask blueprint in this process:

| Public route | Blueprint |
|---|---|
| `/api/auth` | `auth_service.py` |
| `/api/events` | `event_service.py` |
| `/api/trust-scores` | `trust_service.py` |
| `/api/friendships`, `/api/messages` | `social_service.py` |
| `/api/io` (`/users`) | `data/users.py` |

Behind those routes there is no second request. A blueprint calls a function in `services/data/`. That package is the old io-service: the same tables and the same checks, as ordinary functions instead of a separate server. `register` calls `users.create_user(...)`. Creating an event calls `events.create_event(...)`. The SQL stays in `services/data/` and is not copied into the routes.

`users` is the one database module that is also a blueprint, because Kong still reaches `/api/io/users` over HTTP. Events, participants, friendships, messages and feedback are only called from the other blueprints.

### Project Structure

```
idp-sportsmate/
├── docker-compose.yml              
├── Makefile                        
├── infrastructure/
│   ├── kong/kong.yml                  # Kong API Gateway declarative config
│   ├── loki/loki-config.yaml          # Loki log aggregation config
│   ├── promtail/promtail-config.yaml  # Promtail log collector config
│   └── grafana/provisioning/          # Grafana datasource auto-provision
├── services/                          # Flask monolith: auth, events, trust, social, data access
└── frontend/                          # React app (nginx-served)
```

### Service Links

| Service            | URL                     | Description           |
|--------------------|-------------------------|-----------------------|
| **Kong Gateway**   | `http://localhost:8000` | API Gateway (proxy)   |
| **Kong Admin**     | `http://localhost:8001` | Kong admin API        |
| **PostgreSQL**     | `http://localhost:5432` | Database (internal)   |
| **Adminer**        | `http://localhost:8080` | Database web UI       |
| **Loki**           | `http://localhost:3100` | Log aggregation       |
| **Grafana**        | `http://localhost:3000` | Monitoring dashboards |
| **Portainer**      | `http://localhost:9000` | Docker management UI  |
| **Monolith**       | `http://localhost:5000` | Auth, events, trust, social, data access |
| **Frontend**       | `http://localhost:80`   | Web UI (nginx)        |
