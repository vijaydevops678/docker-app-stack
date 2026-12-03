.DEFAULT_GOAL := help
.PHONY: help secrets up down restart logs ps test smoke scale scan clean

N ?= 3

help: ## Show the available commands
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-9s %s\n", $$1, $$2}'

secrets: ## Create the database password file (once)
	@./scripts/create-secrets.sh

up: secrets ## Build images, start the stack and wait until healthy
	docker compose up -d --build --wait

down: ## Stop the stack (the database volume is kept)
	docker compose down

restart: ## Restart all services
	docker compose restart

logs: ## Follow the logs of all services
	docker compose logs -f

ps: ## Show containers and their health
	docker compose ps

test: ## Run the unit tests (no Docker needed)
	cd app && python3 -m pytest -q

smoke: ## Test the running stack end to end
	./scripts/smoke-test.sh

scale: ## Run N app containers behind Nginx, e.g. make scale N=3
	docker compose up -d --wait --scale app=$(N)
	docker compose restart nginx
	docker compose up -d --wait --scale app=$(N)

scan: ## Scan the app image for vulnerabilities (needs trivy)
	trivy image --severity HIGH,CRITICAL --ignore-unfixed tasks-api:local

clean: ## Stop everything and DELETE the database volume
	docker compose down -v --remove-orphans
