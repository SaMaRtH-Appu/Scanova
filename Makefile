# Website Threat & Phishing Detection System

CC = gcc
CFLAGS = -Wall -Wextra -std=c99 -O2 -Icore
TARGET = threat

SRCS = \
	core/main.c \
	core/analyzer.c \
	core/risk.c \
	core/url_parse.c \
	core/url_intel.c \
	core/web_content.c \
	core/file_scan.c \
	core/folder_scan.c \
	core/aho_corasick.c \
	core/kmp.c \
	core/rabin_karp.c \
	core/boyer_moore.c \
	core/signatures.c \
	core/logger.c \
	core/performance.c

OBJS = $(SRCS:.c=.o)

.PHONY: all build run batch analyze clean server website

all: build

build: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) $(CFLAGS) -o $(TARGET) $(OBJS)
	@echo.
	@echo Build successful: $(TARGET)
	@echo Run server: make server

%.o: %.c
	$(CC) $(CFLAGS) -c $< -o $@

run: build
ifeq ($(OS),Windows_NT)
	.\$(TARGET).exe --analyze data/input_request.txt
else
	./$(TARGET) --analyze data/input_request.txt
endif

batch: build
ifeq ($(OS),Windows_NT)
	.\$(TARGET).exe --batch
else
	./$(TARGET) --batch
endif

analyze: build
ifeq ($(OS),Windows_NT)
	.\$(TARGET).exe --analyze data/input_request.txt
else
	./$(TARGET) --analyze data/input_request.txt
endif

server: build
	python server.py

website: server

clean:
	-del /Q $(OBJS) $(TARGET).exe $(TARGET) 2>nul || rm -f $(OBJS) $(TARGET) $(TARGET).exe
