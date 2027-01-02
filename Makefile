# Run from the repository root. CI selects one service per runner.
PYTHON ?= $(CURDIR)/.venv/bin/python
GOA_CHECK_DATABASE_URL ?= postgresql:///postgres
SERVICES := account discovery social messaging

# Local checks share a PostgreSQL server and Django's temporary test database name.
.NOTPARALLEL:
.PHONY: check backend web $(SERVICES)

check: backend web

backend: $(SERVICES)

# Keep local runtime settings and hosted credentials out of backend checks.
GOA_TEST_REDIS_URL ?= redis://127.0.0.1:6379/0
$(SERVICES): export GOA_TEST_REDIS_URL := $(GOA_TEST_REDIS_URL)
$(SERVICES): export RATE_LIMIT_REDIS_URL := $(GOA_TEST_REDIS_URL)
$(SERVICES): export RATE_LIMIT_NAMESPACE := goa-check-$(shell date +%s)-$(shell echo $$$$)
$(SERVICES): export PYTHON_DOTENV_DISABLED := 1
$(SERVICES): export DATABASE_URL := $(GOA_CHECK_DATABASE_URL)
$(SERVICES): export DJANGO_SECRET_KEY := check-only-secret
$(SERVICES): export DJANGO_DEBUG := false
$(SERVICES): export DJANGO_ALLOWED_HOSTS := localhost,127.0.0.1
$(SERVICES): export SUPABASE_URL := https://ci.example.invalid
$(SERVICES): export SUPABASE_JWT_AUDIENCE := authenticated
$(SERVICES): export ALLOW_DEV_AUTH_HEADER := false
$(SERVICES): export ENABLE_API_DOCS := true
$(SERVICES): export ACCOUNT_SERVICE_URL := https://account.example.invalid
$(SERVICES): export DISCOVERY_SERVICE_URL := https://discovery.example.invalid
$(SERVICES): export SOCIAL_SERVICE_URL := https://social.example.invalid
$(SERVICES): export SOCIAL_MESSAGING_KEY := check-only-key
$(SERVICES): export NOTIFICATION_INGEST_KEY := check-only-notice-key

$(SERVICES):
	"$(PYTHON)" -m black --check services/$@ services/goa_runtime
	cd services/$@ && "$(PYTHON)" manage.py check
	cd services/$@ && "$(PYTHON)" $(if $(filter messaging,$@),-c "import config.asgi",-m gunicorn --check-config config.wsgi:application)
	cd services/$@ && "$(PYTHON)" manage.py makemigrations --check --dry-run
	cd services/$@ && "$(PYTHON)" manage.py spectacular --validate --fail-on-warn --file /dev/null
	cd services/$@ && "$(PYTHON)" manage.py test < /dev/null

web:
	npm --prefix frontend test
	npm --prefix frontend run build
