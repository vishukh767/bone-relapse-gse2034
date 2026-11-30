import urllib.request
import re

# Check a sample GSM page, e.g. GSM308256, GSM308261, GSM308280
for gsm in ['GSM308256', 'GSM308261', 'GSM308280']:
    url = f'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={gsm}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            print(f"=== {gsm} ===")
            for line in html.split('\n'):
                if any(k in line.lower() for k in ['characteristics', 'site', 'relapse', 'treatment', 'chemo', 'tamoxifen', 'er ', 'estrogen', 'bone']):
                    clean = re.sub('<[^<]+?>', '', line).strip()
                    if clean:
                        print("  ", clean)
    except Exception as e:
        print(f"Error {gsm}: {e}")
