# SportsMate -> "Organise. Play. Connect."

> A microservices platform for local sports events.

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
├── services/
│   ├── io-service/                    # Data-access layer
│   ├── auth-service/                  # Authentication + JWT
│   ├── event-service/                 # Event business logic
│   ├── trust-service/                 # Trust scoring engine
│   └── social-service/                # Friends & chat
└── frontend/                          # React app (nginx-served)
```

### Service Links

| Service            | URL                     | Description           |
|--------------------|-------------------------|-----------------------|
| **Kong Gateway**   | `http://localhost:8000` | API Gateway (proxy)   |
| **Kong Admin**     | not published           | Kong admin API        |
| **PostgreSQL**     | `http://localhost:5432` | Database (internal)   |
| **Adminer**        | `http://localhost:8080` | Database web UI       |
| **Loki**           | `http://localhost:3100` | Log aggregation       |
| **Grafana**        | `http://localhost:3000` | Monitoring dashboards |
| **Portainer**      | `http://localhost:9000` | Docker management UI  |
| **io-service**     | `http://localhost:5000` | Data-access layer     |
| **auth-service**   | `http://localhost:5000` | Authentication + JWT  |
| **event-service**  | `http://localhost:5000` | Event business logic  |
| **trust-service**  | `http://localhost:5000` | Trust scoring engine  |
| **social-service** | `http://localhost:5000` | Friends & chat        |
| **Frontend**       | `http://localhost:80`   | Web UI (nginx)        |
