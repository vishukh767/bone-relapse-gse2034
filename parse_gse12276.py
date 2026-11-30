import sys
from collections import Counter

with open('GSE12276_header.txt', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print(f"Total lines in header: {len(lines)}")
for idx, line in enumerate(lines):
    line_clean = line.strip()
    if not line_clean:
        continue
    parts = [p.strip('"\r\n') for p in line.split('\t')]
    tag = parts[0]
    vals = parts[1:]
    
    # Check if this line is sample metadata
    if tag.startswith('!Sample_'):
        c = Counter(vals)
        print(f"Line {idx}: {tag} | Distinct values: {len(c)}")
        for val, count in c.most_common(5):
            print(f"    ({count}) {val[:120]}")
    elif tag.startswith('!Series_'):
        print(f"Line {idx}: {tag} -> {vals[0] if vals else ''}")

# Web query for accession page
import urllib.request
import re

url = 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode('utf-8', errors='ignore')
        print(f"Fetched HTML, length: {len(html)}")
        for line in html.split('\n'):
            if any(k in line.lower() for k in ['supplementary', 'file', 'ftp', 'bone', 'survival', 'relapse', 'treatment']):
                if '<tr' in line or '<td' in line or 'href=' in line:
                    clean = re.sub('<[^<]+?>', '', line).strip()
                    if clean and len(clean) < 150:
                        print(f"HTML snippet: {clean}")
except Exception as e:
    print(f"Error fetching web page: {e}")
