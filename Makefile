CONFIG ?= examples/sample-site/site.json

.PHONY: build check test pack clean
build:
	python3 -m msgen build $(CONFIG) --out dist
check: build
	python3 -m msgen check $(CONFIG) --out dist
test:
	python3 -m unittest discover -s tests -v
pack: check
	python3 -m msgen pack $(CONFIG) --out dist --pack-dir packs/$$(date +%Y%m%d)
clean:
	rm -rf dist packs
