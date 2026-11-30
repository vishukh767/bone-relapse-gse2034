import pandas as pd

df_2034 = pd.read_csv('GSE2034_clinical_merged.csv')
print("GSE2034 total samples:", len(df_2034))
print("GSE2034 columns:", df_2034.columns.tolist())
pids_2034 = set(str(x).strip() for x in df_2034['PID'].values)
print("Sample GSE2034 PIDs:", list(pids_2034)[:10])

# Check GSE12276
desc1 = []
desc2 = []
with open('GSE12276_header.txt', 'r', encoding='utf-8') as f:
    for line in f:
        if line.startswith('!Sample_description'):
            parts = [p.strip('"\r\n') for p in line.split('\t')[1:]]
            if not desc1:
                desc1 = parts
            else:
                desc2 = parts

print(f"GSE12276 description 1 (e.g. EMC204_x): {desc1[:5]}")
print(f"GSE12276 description 2 (e.g. CEL file name): {desc2[:5]}")

# Extract numbers from desc2 (e.g. 1026.CEL -> 1026)
cel_nums = set(d.replace('.CEL', '').strip() for d in desc2)
overlap = pids_2034.intersection(cel_nums)
print(f"Overlap between GSE2034 PIDs and GSE12276 CEL IDs: {len(overlap)}")
if overlap:
    print("Overlapping IDs:", overlap)
