# SportsMate -> "Organise. Play. Connect."

> A monolith platform for local sports events. The React app still enters through Kong. One Flask process owns auth, events, trust, social and database access.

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
