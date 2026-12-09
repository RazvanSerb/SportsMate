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
| `/api/friendships`, `/api/messages`, `/api/users` | `social_service.py` |

Behind those routes there is no second request. A blueprint calls a function in `services/data/`. That package is the old io-service: the same tables and the same checks, as ordinary functions instead of a separate server. `register` calls `users.create_user(...)`. Creating an event calls `events.create_event(...)`. The SQL stays in `services/data/` and is not copied into the routes.

No database module is a blueprint. Users, events, participants, friendships, messages and feedback are only called from the other blueprints, which check who is asking: `/api/users` shows a profile only to the user and their friends.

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
| **Kong Admin**     | not published           | Kong admin API (inside the kong container only) |
| **PostgreSQL**     | `http://localhost:5432` | Database (internal)   |
| **Adminer**        | `http://localhost:8080` | Database web UI       |
| **Loki**           | `http://localhost:3100` | Log aggregation       |
| **Grafana**        | `http://localhost:3000` | Monitoring dashboards |
| **Portainer**      | `http://localhost:9000` | Docker management UI  |
| **Monolith**       | `http://localhost:5000` | Auth, events, trust, social, data access |
| **Frontend**       | `http://localhost:80`   | Web UI (nginx)        |

### Secrets

The JWT signing secrets are not stored in the repository. `make up` / `make swarm-up`
create a git-ignored `.env` with random `JWT_SECRET` and `REFRESH_SECRET` values on
first use, and Kong and the monolith read them from there. Without `make`, export both
variables before running `docker compose` or `docker stack deploy`.
