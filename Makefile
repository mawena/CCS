PYTHON ?= python3

.PHONY: test unit e2e deb clean version

# Suite complète en parallèle, sautée si l'arbre a déjà été testé (scripts/run-tests.py :
# CCS_TEST_JOBS, CCS_FORCE_TESTS).
test:
	$(PYTHON) scripts/run-tests.py

# Passage en série, verbeux. Les tests graphiques tournent sous Xvfb, jamais sur le bureau réel ; sans xvfb-run,
# ils sont sautés (tests/__init__.py retire alors l'affichage).
unit:
	if command -v xvfb-run >/dev/null 2>&1; then \
		CCS_GUI_TESTS=1 xvfb-run -a $(PYTHON) -m unittest discover -s tests -t . -v; \
	else \
		$(PYTHON) -m unittest discover -s tests -t . -v; \
	fi

e2e:
	bash tests/ccs_e2e.sh

# Change la version partout : make version V=2.23.0 [M="résumé"] (scripts/version.py).
version:
	$(PYTHON) scripts/version.py $(V) $(if $(M),-m "$(M)")

deb:
	bash scripts/build-deb.sh

clean:
	rm -rf dist build debian/ccs debian/.debhelper debian/files debian/*.substvars debian/*.debhelper debian/debhelper-build-stamp
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
