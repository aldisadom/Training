.PHONY: run update test

# make run: builds and runs this checkout. make run VERSION=<commit>: checks out that commit first
# and adds it to deployed.log. Going back to an older version is make run VERSION=<older commit>.
run:
ifdef VERSION
	git fetch origin
	git checkout -f $(VERSION)
endif
	[ -d data ] || install -d -o 33 -g 33 data
	docker compose up -d --build
ifdef VERSION
	echo "$$(date -u '+%F %T') $(VERSION)" >> deployed.log
endif

# Deploys the newest commit on master
update:
	git fetch origin
	v=$$(git rev-parse --short origin/master) && $(MAKE) run VERSION=$$v

# Builds the image and tests the API in a container of its own, with empty data
test:
	docker build -t training:test .
	id=$$(docker run -d --rm --init --tmpfs /data:uid=33,gid=33 training:test) && \
	{ docker exec -i $$id python -B - < tests/test_api.py; status=$$?; docker stop -t 2 $$id > /dev/null; exit $$status; }
