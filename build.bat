@echo off
cd /d "%~dp0"
echo Building C engine (threat.exe)...
gcc -Wall -Wextra -std=c99 -O2 -Icore -o threat.exe core/main.c core/analyzer.c core/risk.c core/url_parse.c core/url_intel.c core/web_content.c core/file_scan.c core/folder_scan.c core/aho_corasick.c core/kmp.c core/rabin_karp.c core/boyer_moore.c core/signatures.c core/logger.c core/performance.c
if errorlevel 1 (
  echo Build FAILED. Install MinGW gcc and try again.
  exit /b 1
)
echo Build OK: threat.exe
exit /b 0
