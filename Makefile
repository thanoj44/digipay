PYTHON ?= python
DC = docker compose
.PHONY: up test down logs admin demo check
up:
	$(PYTHON) bootstrap.py
	$(DC) up -d --build --wait
test: up
	$(DC) exec -T web python manage.py test
down:
	$(DC) down
logs:
	$(DC) logs -f web
admin:
	$(DC) exec web python manage.py createsuperuser
demo: up
	$(DC) exec -T web python manage.py demo
check:
	$(DC) exec -T web python manage.py makemigrations --check --dry-run
