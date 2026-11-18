PYTHON ?= python
PIP := $(PYTHON) -m pip

.PHONY: help install test build clean run dry-build

help:
	@echo "YITWIFI 开发命令"
	@echo "  make install    安装项目与开发依赖"
	@echo "  make test       运行 unittest 测试"
	@echo "  make run        以当前解释器启动 CLI"
	@echo "  make dry-build  仅打印 PyInstaller 构建命令"
	@echo "  make build      构建单目录可执行程序"
	@echo "  make clean      清理 build/ 与 dist/"

install:
	$(PIP) install -e ".[dev]"

test:
	$(PYTHON) -m unittest discover -s tests -v

run:
	$(PYTHON) main.py

dry-build:
	$(PYTHON) scripts/build.py --dry-run

build:
	$(PYTHON) scripts/build.py

clean:
	$(PYTHON) scripts/build.py --clean
