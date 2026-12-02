.PHONY: test test-types test-klaus clean-test

test:
	uv run pytest test/test_rtl_lint.py test/test_runner.py -s -x
ifndef TESTCASE
	$(MAKE) test-klaus
endif

test-types:
	iverilog -g2012 -u -Irtl -s cpu_6502 -tnull rtl/m6502_types.sv rtl/cpu_6502*.sv

test-klaus:
	cd test && make -f Makefile.mcu_klaus run

clean-test:
	cd test && make -f Makefile.mcu_klaus clean
	rm -rf sim_build
