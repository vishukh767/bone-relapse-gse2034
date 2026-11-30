import urllib.request
import gzip

# Read gpl96 probes
gpl96_probes = set()
with open('gpl96.tsv', 'r', encoding='utf-8') as f:
    header = f.readline()
    for line in f:
        p = line.split('\t')[0].strip()
        if p:
            gpl96_probes.add(p)

print('Total GPL96 probes loaded:', len(gpl96_probes))

# Now read the probe IDs from GSE12276 series matrix
url = 'https://ftp.ncbi.nlm.nih.gov/geo/series/GSE12nnn/GSE12276/matrix/GSE12276_series_matrix.txt.gz'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
gpl570_probes = set()

print("Streaming GSE12276 probe IDs...")
with urllib.request.urlopen(req, timeout=60) as resp:
    with gzip.GzipFile(fileobj=resp) as gz:
        in_table = False
        for line in gz:
            text = line.decode('utf-8', errors='ignore')
            if text.startswith('!series_matrix_table_begin'):
                in_table = True
                continue
            if text.startswith('!series_matrix_table_end'):
                break
            if in_table:
                if text.startswith('"ID_REF"') or text.startswith('ID_REF'):
                    continue
                probe_id = text.split('\t')[0].strip('"\r\n ')
                gpl570_probes.add(probe_id)

print('Total GPL570 probes in GSE12276:', len(gpl570_probes))

overlap = gpl96_probes.intersection(gpl570_probes)
print('Overlap count:', len(overlap))
pct = (len(overlap) / len(gpl96_probes)) * 100
print(f'GPL96 coverage in GPL570: {len(overlap)} / {len(gpl96_probes)} ({pct:.2f}%)')

missing = gpl96_probes - gpl570_probes
print('Number of GPL96 probes missing in GPL570:', len(missing))
if missing:
    print('Sample missing probes:', list(missing)[:10])

# Check CD44 probes
cd44_probes = [
    '204489_s_at', '204490_s_at', '209835_x_at', '210916_s_at', 
    '212014_x_at', '212063_at', '217523_at', '222077_s_at'
]
print("\n--- CD44 Probe Check ---")
for p in cd44_probes:
    print(f'Probe {p:15s} | in GPL96: {p in gpl96_probes} | in GPL570: {p in gpl570_probes}')
