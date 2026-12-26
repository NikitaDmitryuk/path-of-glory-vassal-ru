PYTHON ?= .venv/bin/python
JAVA ?= java
VASSAL_LIB ?= /usr/share/java/vassal/lib
export VASSAL_LIB
MODULE_FILE = dist/$(shell $(PYTHON) module_version.py --filename)

.PHONY: help bootstrap doctor test build run preview check check-vassal

help:
	@echo 'bootstrap  Create .venv and install pinned Python dependencies'
	@echo 'doctor     Check system tools, fonts, Python and upstream sources'
	@echo 'test       Run regression tests (includes two real module builds)'
	@echo 'build      Build the versioned .vmod'
	@echo 'run        Build the module and open it in VASSAL'
	@echo 'preview    Export card PNGs and contact sheets from the built module'
	@echo 'check      Run doctor, tests, build and preview'

bootstrap:
	python3 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

doctor:
	$(PYTHON) -c 'import shutil; from pathlib import Path; from PIL import ImageFont; import build_module as b; missing = [x for x in ("rsvg-convert", "fc-match") if not shutil.which(x)]; assert not missing, f"Missing tools: {missing}"; assert Path("upstream/PathsOfGlory/buildFile.xml").is_file(), "Run git submodule update --init"; [ImageFont.truetype(b.system_font("Noto Sans:style=" + style), 17) for style in ("Regular", "Bold")]; print("Build dependencies and upstream: OK")'
	@test -f "$(VASSAL_LIB)/Vengine.jar" || { echo 'Set VASSAL_LIB to the VASSAL lib directory containing Vengine.jar' >&2; exit 1; }
	@java -version
	@javac -version

test:
	$(PYTHON) -m unittest discover -s tests -v

build:
	$(PYTHON) build_module.py

run: build
	cd "$(dir $(VASSAL_LIB))" && $(JAVA) -classpath "$(VASSAL_LIB)/Vengine.jar" VASSAL.launch.Player "$(abspath $(MODULE_FILE))"

preview:
	$(PYTHON) tools/preview_cards.py

check-vassal:
	mkdir -p dist/vassal-check
	javac --release 17 -cp "$(VASSAL_LIB)/*" -d dist/vassal-check tools/CheckVassalLocalization.java
	java -Djava.awt.headless=true -cp "dist/vassal-check:$(VASSAL_LIB)/*" CheckVassalLocalization $(MODULE_FILE)

check:
	$(MAKE) doctor
	$(MAKE) test
	$(MAKE) build
	$(MAKE) preview
