# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lối vào chính để dựng, kiểm tra và vận hành lõi. CI gọi các target này, trừ vài bước phát hành gọi thẳng
# script (.github/workflows/release.yml), nên `make check-fast` xanh ở máy thì CI cũng xanh.

SHELL := /bin/sh
# Môi trường ảo Python đặt ngoài repo, mỗi dịch vụ một thư mục: REUSE 4.0.3 quét cả .venv
# lồng trong repo dù git đã bỏ qua nó, và hai dịch vụ dùng chung một môi trường thì mỗi lần
# chạy uv lại gỡ phụ thuộc của dịch vụ kia.
export MORTISE_VENVS ?= $(HOME)/.cache/mortise-dx

.PHONY: help env up down reset ps logs seed smoke migrate-new migrate-status backup restore lint test contracts \
  check-fast deps-check web-check overrides-check e2e audit-verify seal-verify backup-under-load files-verify hooks heal-check restore-drill app-install app-check app-uninstall app-status app-smoke otp device-add device-remove simulate archive cold-query cold-verify seed-demo ai-up assistant-eval assistant-eval-intents basemap install preset-export assistant-embed assistant-embed-compare knowledge-fetch knowledge-find knowledge-check cold-run lake-build \
  model-gen model-check obs-up obs-down obs-check tenant-login mail-up ocr-up secrets-scan vuln-scan users-sync docs-screens setup-code

help: ## Liệt kê các lệnh
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-15s %s\n", $$1, $$2}'

env: ## Tạo .env với bí mật ngẫu nhiên (chỉ khi chưa có)
	@scripts/make-env.sh

up: env ## Dựng lõi, áp migration chưa chạy, chờ tới khi mọi dịch vụ sẵn sàng
	scripts/compose.sh up -d --wait

# `down` không có profile bỏ sót container và volume của profile chưa bật, nên nêu `observability`, `mail`, `ocr` và
# `simulator-control` để dừng và xóa cả phần giám sát, hộp thư demo, dịch vụ nhận dạng chữ và bộ giả lập chạy lâu.
# Không nêu `ai`: xóa volume `ollama` thì lần sau phải tải lại mô hình.
down: ## Dừng lõi và giám sát, giữ dữ liệu
	docker compose --profile observability --profile mail --profile ocr --profile simulator-control down

reset: ## Dừng lõi và giám sát, XÓA toàn bộ dữ liệu (trừ mô hình của profile ai)
	docker compose --profile observability --profile mail --profile ocr --profile simulator-control down -v

ps: ## Trạng thái các dịch vụ
	docker compose ps

logs: ## Theo dõi log
	docker compose logs -f --tail=100

install: ## Dựng bản cài theo mẫu presets/<mẫu>: env, up, seed, cài gói, dữ liệu demo, thương hiệu: make install PRESET=<mẫu> [CONFIRM=yes] [AI=off]
	@CONFIRM="$(CONFIRM)" DEMO_ACCOUNTS="$(DEMO_ACCOUNTS)" AI="$(AI)" scripts/install.sh "$(PRESET)"

# Mã thiết lập mới cho trang /setup của bản cài chờ thiết lập (mẫu `blank`, ADR 0109), khi mã cũ hết hạn hay bị
# mất; mã cũ hết dùng được. Nhập sai nhiều lần chỉ khóa tạm vài phút, không cần mã mới.
setup-code: ## Cấp lại mã thiết lập dùng một lần cho trang /setup (bản cài theo mẫu blank, chưa thiết lập xong)
	@scripts/setup-code.sh

# Ghi vào preset.yaml của thư mục OUT phần chỉnh cấu hình, định nghĩa trường tùy chỉnh và gói bật tắt của một tenant
# gốc trên bản cài đang chạy (ADR 0075); giữ nguyên các khóa khác của tệp.
preset-export: ## Xuất cấu hình giao diện và thương hiệu đã chỉnh của một org đang chạy vào mẫu cài: make preset-export TENANT=<tenant gốc> OUT=presets/<mẫu>
	@test -n "$(TENANT)" && test -n "$(OUT)" || { echo "Cách dùng: make preset-export TENANT=<tenant gốc> OUT=presets/<mẫu>" >&2; exit 2; }
	@MORTISE_BRANDING_DIR="$$(sed -n 's/^MORTISE_BRANDING_DIR=//p' .env 2>/dev/null | tail -1)" \
	  MORTISE_PUBLIC_URL="$$(sed -n 's/^MORTISE_PUBLIC_URL=//p' .env 2>/dev/null | tail -1)" \
	  uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/preset-config.py export "$(TENANT)" "$(OUT)"

seed: env ## Nạp tài khoản demo, metadata Hasura và quy trình mẫu
	@scripts/seed.sh

otp: ## In mã OTP hiện tại của các tài khoản demo phải nhập OTP và khóa để nhập vào ứng dụng OTP
	@uv run --quiet --no-project python scripts/otp.py show

tenant-login: ## Đặt chính sách đăng nhập của một tenant: make tenant-login TENANT=<tenant> POLICY=otp|default|passkey|no-passkey
	@scripts/tenant-login.sh "$(TENANT)" "$(POLICY)"

users-sync: ## Đồng bộ lại danh bạ core.users từ tài khoản trên Keycloak (make seed tự chạy; cần lõi đang chạy)
	@docker compose exec -T workflow-api python -m app.users_sync

smoke: ## Kiểm tra đầu-cuối qua cổng (cần lõi đang chạy và đã seed)
	@scripts/smoke.sh

heal-check: ## Làm tiến trình chính của một dịch vụ thoát, kiểm nó tự lên lại rồi smoke: make heal-check [SERVICE=workflow-api]
	@scripts/heal-check.sh "$(or $(SERVICE),workflow-api)"

migrate-new: ## Tạo tệp migration mới cho lõi: make migrate-new NAME=<ten_ngan>
	@scripts/migration-new.sh "$(NAME)"

migrate-status: ## Migration nào của lõi đã áp, nào còn chờ (cần lõi đang chạy)
	docker compose run --rm --no-deps migrate status

audit-verify: ## Kiểm nhật ký thay đổi không bị sửa lén; ANCHOR=<thư mục sao lưu> để đối chiếu băm lúc sao lưu
	@scripts/audit-verify.sh "$(ANCHOR)"

seal-verify: ## Dựng lại hồ sơ đã niêm phong từ lịch sử Flowable, so băm; in hồ sơ bị sửa lén (cần lõi đang chạy)
	@scripts/seal-verify.sh

backup: ## Sao lưu CSDL, tệp và .env ra ngoài repo (BACKUP_DIR để đổi nơi lưu), mã hóa bằng ~/.config/mortise-dx/backup.key (MORTISE_BACKUP_KEY để đổi); dịch vụ ghi dữ liệu dừng trong lúc sao lưu
	@scripts/backup.sh

backup-under-load: ## Sao lưu trong khi tải tệp lên liên tục qua cổng; khôi phục bản này để kiểm core.files khớp kho tệp
	@scripts/backup-under-load.sh

files-verify: ## Kiểm mỗi dòng core.files có đúng một đối tượng trong kho tệp, không có đối tượng mồ côi (cần lõi đang chạy)
	@scripts/files-verify.sh

simulate: ## Chạy bộ giả lập thiết bị demo, gửi số đo mỗi 5 giây; thêm ARGS="--set xa-a/archive-01:humidity=78"
	scripts/compose.sh run simulator simulator $(ARGS)

ai-up: env ## Chạy Ollama (profile ai), tải mô hình ghim trong core/ollama/models.txt và kiểm digest; lần đầu cần mạng
	@scripts/ai.sh

# Véc-tơ cho tìm theo nghĩa (ADR 0080): cài gói và seed đã tự tính khi mô hình sẵn sàng; lệnh này tính phần còn thiếu
# hay lỗi thời, sau make ai-up hay sau khi đổi ASSISTANT_EMBED_MODEL.
assistant-embed: env ## Tính véc-tơ còn thiếu của mọi đoạn văn bản bằng mô hình embedding đang cấu hình; cần make ai-up
	@uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py embed

# So mô hình embedding ở riêng bước tìm đoạn, không gọi mô hình sinh (docs/assistant-eval.md). Mô hình st: chạy
# sentence-transformers trên máy chạy lệnh, bản PyTorch chỉ CPU; mô hình ollama: cần lõi đang chạy và make ai-up.
EMBED_MODELS ?= ollama:bge-m3:567m
assistant-embed-compare: ## So mô hình embedding ở bước tìm đoạn: make assistant-embed-compare [EMBED_MODELS="ollama:bge-m3:567m st:<mô hình>[+pyvi][+e5]"]
	@uv run --quiet --no-project --with pyyaml==6.0.3 \
	  $(if $(findstring st:,$(EMBED_MODELS)),--index https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match --with torch==2.15.0+cpu --with sentence-transformers==6.3.0 --with pyvi==0.1.1) \
	  python scripts/assistant-embed-compare.py $(EMBED_MODELS)

# Đo trợ lý hỏi văn bản bằng bộ câu hỏi có đáp án của gói (docs/assistant-eval.md); câu tới mô hình chờ từng câu một.
# ONLY=<mã,...> chạy một phần, kết quả ghi là không đủ bộ.
assistant-eval: ## Đo trợ lý hỏi văn bản trên lõi đang chạy: make assistant-eval [APP=facilities-commune] [ONLY=<mã câu,...>] [OUT=<thư mục>]
	@uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/assistant-eval.py \
	  apps/$(or $(APP),facilities-commune)/tests/assistant-questions.yaml $(if $(ONLY),--only "$(ONLY)") $(if $(OUT),--out "$(OUT)")

# Đo trợ lý hỏi dữ liệu theo ý định theo vai trò (#315, docs/assistant-eval.md): cần ASSISTANT_DATA_MODE=intents trên lõi
# đang chạy. REPEAT lặp cả bộ, DELAY là số giây chờ sau mỗi lần gọi; ONLY=<vai trò/mã,...> chạy một phần.
assistant-eval-intents: ## Đo trợ lý hỏi dữ liệu theo vai trò: make assistant-eval-intents [APP=facilities-commune] [ONLY=<vai trò/mã,...>] [REPEAT=1] [DELAY=3] [OUT=<thư mục>]
	@uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/assistant-eval-intents.py \
	  apps/$(or $(APP),facilities-commune) $(if $(ONLY),--only "$(ONLY)") $(if $(REPEAT),--repeat "$(REPEAT)") \
	  $(if $(DELAY),--delay "$(DELAY)") $(if $(OUT),--out "$(OUT)")

# Văn bản pháp luật cho trợ lý từ nguồn chính thức (ADR 0082). fetch ghi bản nháp phải soát; find và check chỉ in
# địa chỉ gợi ý, cần GEMINI_API_KEY trong .env. Trợ lý vẫn chỉ trả lời từ kho đã nạp.
knowledge-fetch: ## Tải văn bản từ nguồn chính thức thành bản nháp: make knowledge-fetch APP=<gói> URL=<địa chỉ> ID=<mã> [TITLE=...] [OUT=<tệp>] [FORCE=yes]
	@uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/knowledge-fetch.py --app "$(APP)" --url "$(URL)" \
	  --id "$(ID)" --title "$(TITLE)" $(if $(OUT),--out "$(OUT)") $(if $(filter yes,$(FORCE)),--force)

knowledge-find: ## Tìm địa chỉ chính thức của một văn bản qua Gemini, in lệnh tải: make knowledge-find QUERY="<tên hay số hiệu>" [APP=<gói>]
	@python3 scripts/knowledge-find.py --query "$(QUERY)" $(if $(APP),--app "$(APP)")

knowledge-check: ## Tìm văn bản sửa đổi các văn bản của gói qua Gemini; mã thoát 3 khi thấy văn bản mới: make knowledge-check [APP=facilities-commune]
	@uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/knowledge-check.py --app "$(or $(APP),facilities-commune)"

basemap: env ## Cắt nền bản đồ OpenStreetMap của vùng ghim (hay BBOX=...), kiểm SHA-256, đặt cho web; LABELS=on hiện chữ; lần đầu cần mạng
	@BBOX="$(BBOX)" MINZOOM="$(MINZOOM)" MAXZOOM="$(MAXZOOM)" SHA256="$(SHA256)" LABELS="$(LABELS)" scripts/basemap.sh

# Dịch vụ của profile `observability` (ADR 0037); obs-down chỉ gỡ chúng, lõi vẫn chạy.
OBS_SERVICES := grafana prometheus loki alloy docker-socket-proxy blackbox jaeger

obs-up: env ## Chạy giám sát (profile observability): Prometheus, Grafana (chỉ 127.0.0.1), Loki, Alloy; dựng cả lõi nếu chưa chạy
	COMPOSE_PROFILES=observability scripts/compose.sh up -d --wait

obs-check: ## Kiểm giám sát: Grafana, dashboard, đích của Prometheus, sức khỏe dịch vụ, log trong Loki
	@scripts/obs-check.sh

obs-down: ## Dừng giám sát, giữ số liệu và log; lõi vẫn chạy
	docker compose --profile observability rm --stop --force $(OBS_SERVICES)

# Hộp thư giả cho demo (ADR 0085): workflow-api chỉ gửi vào đó khi .env trỏ SMTP_HOST tới mailpit.
mail-up: env ## Chạy hộp thư demo Mailpit (profile mail) ở http://127.0.0.1:8025; cần SMTP_HOST=mailpit, SMTP_PORT=1025, SMTP_TLS=off trong .env
	@grep -qx 'SMTP_HOST=mailpit' .env || echo "Lưu ý: .env chưa có SMTP_HOST=mailpit; thư sẽ không vào Mailpit." >&2
	COMPOSE_PROFILES=mail scripts/compose.sh up -d --wait

# Nhận dạng chữ của ảnh và PDF scan đã tải lên (ADR 0092); lõi chạy đủ khi không bật.
ocr-up: env ## Chạy dịch vụ nhận dạng chữ (profile ocr, Tesseract tiếng Việt tại chỗ); tệp đã tải lên trước đó cũng được nhận dạng
	COMPOSE_PROFILES=ocr scripts/compose.sh up -d --wait

device-add: ## Cấp tài khoản MQTT cho thiết bị, in mật khẩu: make device-add TENANT=<tenant> DEVICE=<thiết bị>
	@scripts/device.sh add "$(TENANT)" "$(DEVICE)"

device-remove: ## Thu hồi tài khoản MQTT của thiết bị: make device-remove TENANT=<tenant> DEVICE=<thiết bị>
	@scripts/device.sh remove "$(TENANT)" "$(DEVICE)"
archive: ## Xuất nhật ký thay đổi cũ sang kho lạnh: make archive BEFORE=<ngày, ví dụ 2026-11-01>
	@test -n "$(BEFORE)" || { echo "Cách dùng: make archive BEFORE=2026-11-01" >&2; exit 1; }
	@scripts/compose.sh run tools cold-archive archive --before "$(BEFORE)"
cold-verify: ## Tính lại chuỗi băm của mọi đoạn nhật ký trong kho lạnh từ tệp; thêm ANCHOR=<id>:<băm> để đối chiếu neo
	@scripts/compose.sh run tools cold-archive verify $(if $(ANCHOR),--anchor "$(ANCHOR)")
cold-run: ## Chạy kho lạnh một lần như lịch đêm (nhật ký, dữ liệu đã đóng, số đo); thêm ARGS="--readings-days 7"
	@scripts/compose.sh run tools cold-archive run $(ARGS)
lake-build: ## Chỉ dựng lại bảng tổng hợp của kho dữ liệu (ADR 0095), không xuất hay xóa gì; lịch đêm tự dựng sau mỗi lần chạy
	@scripts/compose.sh run tools cold-archive lake
cold-query: ## Truy vấn gộp kho lạnh và CSDL bằng DuckDB (audit_all, closed_all, readings_all): make cold-query SQL="SELECT count(*) FROM audit_all"
	@test -n "$(SQL)" || { echo 'Cách dùng: make cold-query SQL="SELECT count(*) FROM audit_all"' >&2; exit 1; }
	@scripts/compose.sh run tools cold-archive query "$(SQL)"

# Gói có bộ nạp riêng (seed/load.py) thì chạy nó; gói chỉ có seed/demo.yaml thì nạp bằng bộ nạp chung
# scripts/app-seed.py (ADR 0022). APP=<gói> nạp riêng một gói, khi các gói khác có dữ liệu demo chưa được cài.
seed-demo: ## Nạp dữ liệu demo của các gói (hoặc APP=<gói>) qua cổng; cần gói đã cài và make seed
	@found=; for dir in $(if $(APP),apps/$(APP)/,apps/*/); do \
	  if [ -f "$${dir}seed/load.py" ]; then run="$${dir}seed/load.py"; \
	  elif [ -f "$${dir}seed/demo.yaml" ]; then run="scripts/app-seed.py $${dir%/}"; \
	  else continue; fi; \
	  found=1; \
	  DEMO_USER_PASSWORD="$$(sed -n 's/^DEMO_USER_PASSWORD=//p' .env)" \
	  MORTISE_PUBLIC_URL="$$(sed -n 's/^MORTISE_PUBLIC_URL=//p' .env)" \
	    uv run --quiet --no-project --with pyyaml==6.0.3 python $$run || exit 1; \
	done; \
	test -n "$$found" || { echo "Không gói nào có dữ liệu demo (seed/load.py hoặc seed/demo.yaml)." >&2; exit 1; }

app-install: ## Cài một gói Tầng 3 lên lõi đang chạy, kiểm gói trước như make check-fast: make app-install APP=<gói> [SETTINGS=tên=giá trị,...]
	@APP_SETTINGS="$(SETTINGS)" scripts/app.sh "$(APP)" install

app-check: ## Kiểm một gói như bước đầu của app-install, không đụng CSDL: make app-check APP=<gói>
	@scripts/app.sh "$(APP)" check

# Mô hình dữ liệu khai báo (ADR 0088): bộ sinh chỉ ghi tệp của gói; cài vẫn là make app-install.
MODEL_PY := uv run --quiet --no-project --with pyyaml==6.0.3 python

model-gen: ## Sinh migration, quyền, danh mục, biểu mẫu của gói từ apps/<gói>/model.yaml: make model-gen APP=<gói> [TIMESTAMP=YYYYMMDDHHMMSS] [PLAN=1 [CONFIRM=yes]]
	@test -f "apps/$(APP)/model.yaml" || { echo "Cách dùng: make model-gen APP=<gói có apps/<gói>/model.yaml>" >&2; exit 2; }
	@# Hợp đồng trước: bộ sinh chỉ kiểm luật chéo, coi dạng tệp đã đúng schema.
	@scripts/contracts.sh config model "apps/$(APP)/model.yaml" >/dev/null
	@# Thay đổi cần kế hoạch (ADR 0088): PLAN=1 chỉ xem trước, thêm CONFIRM=yes thì ghi.
	@$(MODEL_PY) scripts/model_gen.py write "apps/$(APP)" $(if $(TIMESTAMP),--timestamp "$(TIMESTAMP)") \
	  $(if $(PLAN),--plan) $(if $(filter yes,$(CONFIRM)),--confirm)

model-check: ## Sinh lại mọi gói có model.yaml và so từng byte, chạy bộ kiểm độc lập và kiểm thử ngược
	@$(MODEL_PY) scripts/model_gen.py check
	@$(MODEL_PY) scripts/check-model-package.py
	@$(MODEL_PY) scripts/test_model_check.py

app-uninstall: ## Gỡ gói, XÓA dữ liệu của gói ở mọi tenant: make app-uninstall APP=<gói> CONFIRM=yes
	@CONFIRM="$(CONFIRM)" scripts/app.sh "$(APP)" uninstall

app-status: ## Migration nào của gói đã áp: make app-status APP=<gói>
	@scripts/app.sh "$(APP)" status

app-smoke: ## Kiểm tra qua cổng của một gói đã cài: make app-smoke APP=<gói>
	@test -x "apps/$(APP)/tests/smoke.sh" || { echo "Gói '$(APP)' không có apps/$(APP)/tests/smoke.sh" >&2; exit 1; }
	@apps/$(APP)/tests/smoke.sh

restore: ## Khôi phục từ bản sao lưu, GHI ĐÈ dữ liệu: make restore FROM=<thư mục> CONFIRM=yes
	@scripts/restore.sh "$(FROM)"

restore-drill: ## Diễn tập khôi phục trên máy trắng, đo thời gian; XÓA dữ liệu, image và bộ đệm build: make restore-drill CONFIRM=yes [FROM=<thư mục>]
	@CONFIRM="$(CONFIRM)" scripts/restore-drill.sh "$(FROM)"

lint: ## Kiểm tra giấy phép từng tệp (REUSE); giấy phép ghi ngay trong mọi tệp chứa được chú thích
	uvx reuse==6.3.0 lint
	@python3 scripts/check-inline-license.py

test: ## Kiểm thử đơn vị các dịch vụ tự viết của lõi và bộ giả lập thiết bị
	@for dir in core/workflow-api core/files-api core/context-api core/iot-bridge core/cold-archive \
	  platform/services/assistant platform/services/ocr devices/simulator; do \
	  echo "== $$dir"; \
	  (cd $$dir && UV_PROJECT_ENVIRONMENT=$(MORTISE_VENVS)/$$(basename $$dir)-venv PYTHONDONTWRITEBYTECODE=1 \
	    uv run --frozen pytest -q -p no:cacheprovider) || exit 1; \
	done

contracts: ## Xuất lại OpenAPI của workflow-api, files-api, context-api, lake-api và assistant vào contracts/ sau khi đổi route hay model
	@scripts/contracts.sh write

# Gói chỉ được chứa tệp khai báo, không có mã chạy (ADR 0022); scripts/check-declarative.sh kiểm trong check-fast.
# Gói có mã riêng (ví dụ bộ nạp seed/load.py) không nằm trong danh sách này.
DECLARATIVE_APPS := supplies-commune field-ops tasks bulletin drive correspondence
# Gói sinh từ model.yaml luôn bị kiểm như gói khai báo, không cần ghi tên vào danh sách trên (ADR 0088).
MODEL_APPS := $(patsubst apps/%/model.yaml,%,$(wildcard apps/*/model.yaml))

# shellcheck, yamllint và ruff chạy qua uvx để không phải cài sẵn, chỉ cần uv; phiên bản ghim để kết quả không đổi
# khi công cụ ra bản mới (make deps-check kiểm).
check-fast: lint ## Giấy phép, cú pháp compose, shell, YAML, Python, hợp đồng API, ghim và giấy phép phụ thuộc; không cần dựng lõi
	@test -f .env || cp .env.example .env.check-fast
	@if [ -f .env.check-fast ]; then docker compose --env-file .env.check-fast config -q; rm -f .env.check-fast; \
	  else docker compose config -q; fi
	@# Dịch vụ tự viết mang image phát hành đúng tên, và không lệnh nào dựng image ngoài scripts/compose.sh (ADR 0036).
	@python3 scripts/check-compose-images.py || { docker compose version >&2; exit 1; }
	uvx --from shellcheck-py==0.11.0.1 shellcheck scripts/*.sh scripts/pre-push core/postgres/init/*.sh core/postgres/roles.sh \
	  core/mosquitto/start.sh deploy/*.sh \
	  apps/*/tests/*.sh
	uvx yamllint==1.38.0 -d '{extends: relaxed, rules: {line-length: {max: 120}}}' compose.yaml core contracts apps presets deploy \
	  .github
	uvx ruff==0.17.6 check --no-cache core/workflow-api core/files-api core/context-api core/iot-bridge core/cold-archive \
	  platform/services/assistant platform/services/ocr devices/simulator
	uvx ruff==0.17.6 format --no-cache --check core/workflow-api core/files-api core/context-api core/iot-bridge \
	  core/cold-archive platform/services/assistant platform/services/ocr devices/simulator
	uvx ruff==0.17.6 check --no-cache --config core/workflow-api/pyproject.toml scripts apps
	uvx ruff==0.17.6 format --no-cache --check --config core/workflow-api/pyproject.toml scripts apps
	@scripts/contracts.sh check
	@scripts/check-make-env.sh
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/hasura-metadata.py lint
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/assistant-eval.py --check apps/*/tests/assistant-questions.yaml
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/assistant-eval-intents.py --check \
	  $(patsubst %/tests/assistant-intents/,%,$(wildcard apps/*/tests/assistant-intents/))
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_assistant_eval_intents.py
	@scripts/check-declarative.sh $(sort $(DECLARATIVE_APPS) $(MODEL_APPS))
	@$(MAKE) --no-print-directory model-check
	@# Bản nháp văn bản chưa soát không được commit (ADR 0082); tệp nháp chưa add ở máy thì không tính.
	@drafts="$$(git ls-files '*.draft.yaml')"; test -z "$$drafts" || { \
	  echo "Bản nháp văn bản chưa soát bị commit (ADR 0082): $$drafts. Soát rồi đổi tên bỏ .draft." >&2; exit 1; }
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_knowledge.py
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_hasura_metadata.py
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_check_semantics.py
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_check_search.py
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_check_personal_data.py
	uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/test_check_report.py
	@# Ghim phiên bản và giấy phép phụ thuộc, không hỏi registry (ADR 0039); để cuối để các bước trên vẫn báo kết quả.
	@python3 scripts/deps-check.py --offline

# Bản đầy đủ thêm phần bản mới (cần mạng); workflow deps-check.yml chạy hằng tuần và đăng báo cáo vào issue theo dõi.
deps-check: ## Ghim phiên bản, giấy phép và bản mới của image, thư viện, mô hình (bản mới chỉ báo, không tự nâng cấp); REPORT=<tệp> ghi báo cáo
	@python3 scripts/deps-check.py $(if $(REPORT),--report "$(REPORT)")

# Quét bảo mật (ADR 0098): gitleaks và Trivy tải bản ghim, kiểm SHA-256 (scripts/security-tool.sh); CI gọi cùng script.
secrets-scan: ## Tìm bí mật lọt vào lịch sử git bằng gitleaks; RANGE=<đầu>..<cuối> chỉ quét các commit đó (mặc định toàn bộ lịch sử)
	@RANGE="$(RANGE)" scripts/secrets-scan.sh

vuln-scan: ## Quét Dockerfile tìm cấu hình sai và image đã dựng tìm lỗ hổng HIGH, CRITICAL có bản sửa (Trivy); IMAGES="<image> ..." thay danh sách mặc định
	@scripts/vuln-scan.sh config
	@scripts/vuln-scan.sh images $(IMAGES)

# Giấy phép phụ thuộc của giao diện (ADR 0006). Thư viện đóng gói vào tệp giao diện gửi tới người dùng chỉ được mang
# giấy phép dễ dãi, thêm hai giấy phép:
#   OFL-1.1 (OSI)        tệp phông Be Vietnam Pro (ADR 0048), đóng gói nguyên bản; điều kiện chỉ áp cho chính tệp
#                        phông (không bán riêng, bản sửa vẫn theo OFL), không ràng buộc mã dùng phông.
#   BlueOak-1.0.0 (OSI)  sax, thư viện pdfmake dùng để đọc SVG khi xuất PDF (ADR 0052); OSI duyệt 19/01/2024.
#   Zlib (OSI)           pako, bộ giải nén mà docx-preview đọc tệp Word qua jszip (ADR 0119), mang MIT và Zlib.
# Công cụ chỉ chạy lúc phát triển và build, không đóng gói vào sản phẩm, được thêm:
#   MPL-2.0 (OSI)        lightningcss mà Vite dùng để xử lý CSS.
#   CC0-1.0, CC-BY-3.0   dữ liệu danh sách giấy phép SPDX mà chính công cụ kiểm giấy phép đọc.
WEB_LICENSES_SHIPPED := MIT;Apache-2.0;BSD-2-Clause;BSD-3-Clause;ISC;0BSD;OFL-1.1;BlueOak-1.0.0;Zlib
WEB_LICENSES_TOOLING := $(WEB_LICENSES_SHIPPED);MPL-2.0;CC0-1.0;CC-BY-3.0

# Bài kiểm chỉ nhận mật khẩu demo, mật khẩu quản trị Flowable và Keycloak, cùng địa chỉ và cổng; không nhận
# các bí mật khác của .env. Trình duyệt Chromium do Playwright tải đúng phiên bản nó cần; đã có thì bước cài chỉ
# kiểm rồi bỏ qua.
# Biến môi trường chung của make e2e và make docs-screens.
E2E_ENV = DEMO_USER_PASSWORD="$$(sed -n 's/^DEMO_USER_PASSWORD=//p' ../../.env)" \
	  MORTISE_PUBLIC_URL="$$(sed -n 's/^MORTISE_PUBLIC_URL=//p' ../../.env)" \
	  FLOWABLE_ADMIN_PASSWORD="$$(sed -n 's/^FLOWABLE_ADMIN_PASSWORD=//p' ../../.env)" \
	  FLOWABLE_PORT="$$(sed -n 's/^FLOWABLE_PORT=//p' ../../.env)" \
	  KEYCLOAK_ADMIN_PASSWORD="$$(sed -n 's/^KEYCLOAK_ADMIN_PASSWORD=//p' ../../.env)" \
	  KEYCLOAK_ADMIN_PORT="$$(sed -n 's/^KEYCLOAK_ADMIN_PORT=//p' ../../.env)" \
	  MORTISE_SAMPLE_MENU="$$(sed -n 's/^MORTISE_SAMPLE_MENU=//p' ../../.env)" \
	  MORTISE_DEMO_PIN="$$(sed -n 's/^MORTISE_DEMO_PIN=//p' ../../.env)" \
	  SCORPIO_PORT="$$(sed -n 's/^SCORPIO_PORT=//p' ../../.env)"

e2e: ## Kiểm thử trên trình duyệt qua cổng (Playwright); cần lõi đang chạy, đã seed và cài gói facilities-commune, supplies-commune (cần Node)
	cd platform/web && npm ci --no-audit --no-fund && npx playwright install chromium
	cd platform/web && $(E2E_ENV) npx playwright test

# Ảnh chụp cho docs/guides (platform/web/e2e/screens.spec.ts); ghi đè docs/assets/screens/*.png.
docs-screens: ## Chụp lại ảnh màn hình của tài liệu vào docs/assets/screens/; cần bản cài chính quyền đã make seed, make seed-demo (cần Node)
	cd platform/web && npm ci --no-audit --no-fund && npx playwright install chromium
	cd platform/web && MORTISE_DOCS_SCREENS=1 $(E2E_ENV) npx playwright test --project=screens --project=screens-phone

web-check: ## Giao diện: cài theo package-lock, Biome, kiểm thử đơn vị, kiểu TypeScript, build, giấy phép phụ thuộc (cần Node)
	cd platform/web && npm ci --no-audit --no-fund
	cd platform/web && npx biome check .
	cd platform/web && npm test
	cd platform/web && npm run build
	cd platform/web && npx license-checker-rseidelsohn --summary --production --excludePrivatePackages \
	  --onlyAllow "$(WEB_LICENSES_SHIPPED)"
	cd platform/web && npx license-checker-rseidelsohn --summary --development --excludePrivatePackages \
	  --onlyAllow "$(WEB_LICENSES_TOOLING)"

# Phần chỉnh của org (ADR 0060) sinh cho cấu hình mọi gói, trộn bằng hàm của trình duyệt, qua bộ kiểm chung của gói.
overrides-check: ## Phần chỉnh hợp lệ × cấu hình mọi gói, trộn rồi kiểm (cần uv và Node 24+)
	@scripts/config-overrides-check.sh

hooks: ## Cài hook pre-push chạy check-fast
	install -m 755 scripts/pre-push "$$(git rev-parse --git-path hooks)/pre-push"
