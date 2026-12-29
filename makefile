.PHONY: run update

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
