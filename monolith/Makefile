STACK_NAME   := sportsmate
COMPOSE_FILE := docker-compose.yml
COMPOSE      := docker compose -p $(STACK_NAME) -f $(COMPOSE_FILE)

.DEFAULT_GOAL := help

# JWT secrets

-include .env
export JWT_SECRET REFRESH_SECRET

.env: # Generate random JWT secrets on first use
	@printf 'JWT_SECRET=%s\nREFRESH_SECRET=%s\n' "$$(openssl rand -hex 32)" "$$(openssl rand -hex 32)" > $@
	@echo "created .env with random JWT secrets"

.PHONY: help build up down restart ps logs \
        swarm-init swarm-up swarm-down swarm-ps swarm-logs

help: # Show the available targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  %-12s %s\n", $$1, $$2}'

# Local (Docker Compose)

build: # Build all service images
	$(COMPOSE) build

up: # Build (if needed) and start the whole stack in the background
	$(COMPOSE) up -d --build

down: # Stop and remove the stack's containers (volumes / DB data are kept)
	$(COMPOSE) down

restart: down up # Stop, then start the stack again

ps: # List the stack's containers
	$(COMPOSE) ps

logs: # Follow logs (all services, or one: make logs svc=kong)
	$(COMPOSE) logs -f $(svc)

# Docker Swarm

swarm-init: # Init a single-node Swarm and label this node for every placement constraint
	@state=$$(docker info --format '{{.Swarm.LocalNodeState}}'); \
	if [ "$$state" = "error" ]; then \
		echo "Swarm is in an error state (e.g. expired certificates) - leaving it first"; \
		docker swarm leave --force; \
		state=inactive; \
	fi; \
	if [ "$$state" != "active" ]; then docker swarm init; fi
	docker node update \
		--label-add manager=true \
		--label-add worker1=true \
		--label-add worker2=true \
		$$(docker info --format '{{.Swarm.NodeID}}')

swarm-up: build # Build the images and deploy the stack to Swarm
	docker stack deploy -c $(COMPOSE_FILE) $(STACK_NAME)

swarm-down: # Remove the stack from Swarm
	docker stack rm $(STACK_NAME)

swarm-ps: # List the stack's Swarm services
	docker stack services $(STACK_NAME)

swarm-logs: # Follow one Swarm service's logs (usage: make swarm-logs svc=kong)
	@test -n "$(svc)" || { echo "usage: make swarm-logs svc=<service>"; exit 1; }
	docker service logs -f $(STACK_NAME)_$(svc)
