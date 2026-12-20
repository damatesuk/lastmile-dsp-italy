#!/usr/bin/env python3
"""Actualiza TID_NAME / NCC_DRIVERS / NCC_TID_MAP en Dashboard.jsx a partir de un roster BambooHR
("Last name, First name" + "Transporter ID"). Sólo se usan esas dos columnas; nada más del roster se copia.
Uso: python3 -I tid_names.py <roster.csv> <Dashboard.jsx> [--apply <out.jsx>]
"""
import csv, json, re, sys, collections

roster_path, jsx_path = sys.argv[1], sys.argv[2]
out_path = sys.argv[sys.argv.index("--apply") + 1] if "--apply" in sys.argv else None

def tc(s):
    """Title-case sólo si el nombre viene todo en mayúsculas (respeta 'De Souza', 'D'Angelo', 'El Mahdi')."""
    if s != s.upper(): return s
    return re.sub(r"[A-Za-zÀ-ÿ']+", lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(), s.lower())

# 1. roster -> tid: name
roster, dup = {}, collections.defaultdict(list)
with open(roster_path, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        tid = (r.get("Transporter ID") or "").strip().upper()
        name = tc(" ".join((r.get("Last name, First name") or "").split()))
        if not tid or not name: continue
        if not re.fullmatch(r"A[0-9A-Z]{12,13}", tid): dup["bad"].append((tid, name)); roster[tid] = name; continue
        if tid in roster and roster[tid] != name: dup[tid].append(name)
        roster[tid] = name
print(f"Roster: {len(roster)} TIDs con nombre" + (f"; TIDs mal formados: {dup.pop('bad')}" if 'bad' in dup else ""))
if dup: print("  TIDs repetidos con nombres distintos:", dict(dup))

# 2. JSX
src = open(jsx_path, encoding="utf-8").read()
m_tn = re.search(r'const TID_NAME = \{(.*?)\n\};', src, re.S)
tid_name = dict(re.findall(r'"([A-Z0-9]+)":"([^"]+)"', m_tn.group(1)))
all_tids = set(re.findall(r'"(A[0-9A-Z]{12,13})"', src)) | set(re.findall(r'tid:"(A[0-9A-Z]{12,13})"', src))
for bad in [t for t in roster if not re.fullmatch(r"A[0-9A-Z]{12,13}", t)]:
    hit = [t for t in all_tids if bad.startswith(t)]
    if len(hit) == 1: roster[hit[0]] = roster.pop(bad); print(f"  roster TID «{bad}» casado con «{hit[0]}» (error de transcripción en BambooHR)")
    else: roster.pop(bad)
placeholder = lambda n: n.startswith("ID:")
named = {t for t, n in tid_name.items() if not placeholder(n)}
unnamed = sorted(all_tids - named)
resolvable = {t: roster[t] for t in unnamed if t in roster}
still = sorted(t for t in unnamed if t not in roster)
conflicts = {t: (tid_name[t], roster[t]) for t in named if t in roster and roster[t] != tid_name[t]}
print(f"TIDs en el dashboard: {len(all_tids)} · con nombre: {len(named)} · sin nombre: {len(unnamed)} · resolubles con el roster: {len(resolvable)} · siguen sin nombre: {len(still)}")
print("Nuevos nombres:"); [print(f"  {t} → {n}") for t, n in sorted(resolvable.items(), key=lambda x: x[1])]
print("Conflictos (dashboard vs roster):"); [print(f"  {t}: «{a}» vs «{b}»") for t, (a, b) in conflicts.items()]
print("Siguen sin nombre (no están en el roster de activos):", ", ".join(still))

if not out_path: sys.exit(0)

# 3. aplicar. Regla: roster manda cuando el dashboard tiene placeholder o nada; en conflicto el roster
#    sólo sustituye abreviaturas (p. ej. 'Jhonny E.' → nombre completo) y mayúsculas; si el nombre es distinto se avisa y se mantiene el del dashboard.
new_tid_name = dict(tid_name)
changed = {}
for t, n in resolvable.items(): new_tid_name[t] = n; changed[t] = n
def same_person(a, b):
    na, nb = re.sub(r"[^a-z ]", "", a.lower()), re.sub(r"[^a-z ]", "", b.lower())
    wa, wb = set(na.split()), set(nb.split())
    return len(wa & wb) >= min(2, len(wa), len(wb))
person_changed = []
for t, (a, b) in conflicts.items():
    new_tid_name[t] = b; changed[t] = b
    if not same_person(a, b): person_changed.append((t, a, b))
if person_changed: print("ATENCIÓN — el roster asigna el TID a otra persona (se aplica el roster):", person_changed)

# TID_NAME block: reescribir ordenado por nombre
body = ",\n".join("  " + ",".join(f'"{t}":"{new_tid_name[t]}"' for t in chunk)
                  for chunk in [sorted(new_tid_name, key=lambda t: new_tid_name[t])[i:i + 3] for i in range(0, len(new_tid_name), 3)])
src = src.replace(m_tn.group(0), "const TID_NAME = {\n" + body + ",\n};")

# NCC_TID_MAP: nombre -> tid
m_map = re.search(r'const NCC_TID_MAP = \{(.*?)\n\};', src, re.S)
ncc_map = dict(re.findall(r'"([^"]+)":"([A-Z0-9]+)"', m_map.group(1)))
# NCC_DRIVERS: renombrar y fusionar por TID canónico
m_nd = re.search(r'const NCC_DRIVERS = \[\n(.*?)\n\];', src, re.S)
def js2json(txt):
    txt = re.sub(r'([{,]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', txt); txt = re.sub(r',\s*,', ',', txt); txt = re.sub(r',\s*([\]}])', r'\1', txt)
    return json.loads(txt)
def dump_js(obj):
    return re.sub(r'"([A-Za-z_]\w*)":', r'\1:', json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
ncc = [d for d in js2json("[" + m_nd.group(1) + "]") if d]
orig_map = dict(ncc_map)
merged, order, renamed, fused = {}, [], [], []
for d in ncc:
    tid = orig_map.get(d["name"])
    canon = new_tid_name.get(tid, d["name"]) if tid else d["name"]
    if canon != d["name"]: renamed.append((d["name"], canon))
    if canon in merged:
        e = merged[canon]; fused.append((d["name"], canon))
        for s in d["stations"]:
            if s not in e["stations"]: e["stations"].append(s)
        for k, v in d["w"].items(): e["w"][k] = e["w"].get(k, 0) + v
        e["total"] = sum(e["w"].values())
    else:
        d["name"] = canon; merged[canon] = d; order.append(canon)
ncc_map = {}
for name, tid in orig_map.items(): ncc_map[new_tid_name.get(tid, name)] = tid
ncc_out = sorted(merged.values(), key=lambda d: -d["total"])
src = src.replace(m_nd.group(0), "const NCC_DRIVERS = [\n" + ",\n".join("  " + dump_js(d) for d in ncc_out) + "\n];")
map_body = ",\n".join("  " + ",".join(f'"{k}":"{v}"' for k, v in chunk)
                      for chunk in [list(ncc_map.items())[i:i + 3] for i in range(0, len(ncc_map), 3)])
src = src.replace(m_map.group(0), "const NCC_TID_MAP = {\n" + map_body + ",\n};")
open(out_path, "w", encoding="utf-8").write(src)
print(f"\nAplicado → {out_path}: TID_NAME {len(tid_name)} → {len(new_tid_name)} entradas ({len(changed)} nombres nuevos/corregidos); "
      f"NCC_DRIVERS renombrados {len(renamed)}, fusionados {len(fused)}: {fused}")
