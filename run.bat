@echo off
cd /d "%~dp0"
if not exist threat.exe (
  gcc -Wall -Wextra -std=c99 -O2 -Icore -o threat.exe core/main.c core/analyzer.c core/risk.c core/url_parse.c core/file_scan.c core/aho_corasick.c core/kmp.c core/rabin_karp.c core/boyer_moore.c core/signatures.c core/logger.c core/performance.c
)
threat.exe --analyze data/input_request.txt
pause
