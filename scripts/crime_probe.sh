#!/bin/bash
# One-off: can GitHub Actions read the PA UCR site, and what does its report form call?
o=analysis/crime/probe; mkdir -p $o; B=https://www.ucr.pa.gov
g(){ curl -sSL -m 60 -A "create-if crime-scores (createifrealestate)" -o "$o/$1" -w "$1 %{http_code} %{size_download} %{url_effective}\n" "$2" >> $o/log.txt 2>&1; sleep 2; }
: > $o/log.txt
g robots.txt $B/robots.txt
g summary.html $B/paucrspublic/Report/AgencySummaryReport
g extracts.html $B/paucrspublic/ExtractFile/ListPCCDExtractFiles
grep -oE 'src="[^"]+\.js[^"]*"' $o/summary.html $o/extracts.html | sort -u >> $o/log.txt
