PYTHON ?= .venv/bin/python
VASSAL_LIB ?= /usr/share/java/vassal/lib

.PHONY: help bootstrap doctor test build preview check check-vassal

help:
	@echo 'bootstrap  Create .venv and install pinned Python dependencies'
	@echo 'doctor     Check system tools, fonts, Python and upstream sources'
	@echo 'test       Run regression tests (includes two real module builds)'
	@echo 'build      Build .vmod and its SHA-256 checksum'
	@echo 'preview    Export card PNGs and contact sheets from the built module'
	@echo 'check      Run doctor, tests, build and preview'

bootstrap:
	python3 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

doctor:
	$(PYTHON) -c 'import shutil; from pathlib import Path; from PIL import ImageFont; import build_module as b; missing = [x for x in ("rsvg-convert", "fc-match") if not shutil.which(x)]; assert not missing, f"Missing tools: {missing}"; assert Path("upstream/PathsOfGlory/buildFile.xml").is_file(), "Run git submodule update --init"; [ImageFont.truetype(b.system_font("Noto Sans:style=" + style), 17) for style in ("Regular", "Bold")]; print("Build dependencies and upstream: OK")'

test:
	$(PYTHON) -m unittest discover -s tests -v

build:
	$(PYTHON) build_module.py
	cd dist && sha256sum Paths_of_Glory_10.8_ru.vmod > Paths_of_Glory_10.8_ru.vmod.sha256

preview:
	$(PYTHON) tools/preview_cards.py

check-vassal:
	mkdir -p dist/vassal-check
	javac -cp "$(VASSAL_LIB)/*" -d dist/vassal-check tools/CheckVassalLocalization.java
	java -Djava.awt.headless=true -cp "dist/vassal-check:$(VASSAL_LIB)/*" CheckVassalLocalization dist/Paths_of_Glory_10.8_ru.vmod

check:
	$(MAKE) doctor
	$(MAKE) test
	$(MAKE) build
	$(MAKE) preview
