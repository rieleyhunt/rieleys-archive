#!/usr/bin/env python3
"""
build_catalog.py  Rebuild disks/catalog.json for Rieley's Archive.

Put files in the disks folder with matching names:
    xmas86.img    the sector image (required)
    xmas86.jpg    photo of the disk (optional: .jpg .jpeg .png .webp)
    xmas86.scp    raw flux capture (optional)
    xmas86.txt    one line description (optional)

Then run:  python build_catalog.py
Images without a readable Kaypro directory are skipped and listed.

Disks in the private folder are listed on the site (photo, DIR, files, search)
but their .img and .scp are never published: keep private/ out of the repo.
"""
import datetime, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DISKS = os.path.join(HERE, "disks")
PRIVATE = os.path.join(HERE, "private")  # listed on the site, but the image is never published
GEOM = {
    204800: dict(id="k2", machine="Kaypro II", fmt="Single sided, 40 tracks, 191K",
                 bls=1024, dsm=194, drm=63, al0=0xF0, off=1),
    409600: dict(id="k4", machine="Kaypro 4", fmt="Double sided, 40 tracks, 390K",
                 bls=2048, dsm=196, drm=63, al0=0xC0, off=1),
}
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")
NAME_OK = re.compile(r"^[A-Z0-9$#&!%'@^_~{}()\-]{1,8}(\.[A-Z0-9$#&!%'@^_~{}()\-]{0,3})?$")


def parse_imd(d):
    """ImageDisk to a flat sector image, sectors sorted per track."""
    p = d.index(0x1A) + 1
    secs, max_c, max_h = {}, 0, 0
    while p < len(d):
        cyl, hf, ns, sz = d[p + 1], d[p + 2], d[p + 3], 128 << d[p + 4]
        p += 5
        smap = d[p:p + ns]; p += ns
        if hf & 0x80: p += ns
        if hf & 0x40: p += ns
        h = hf & 1
        max_c, max_h = max(max_c, cyl), max(max_h, h)
        for i in range(ns):
            t = d[p]; p += 1
            if t == 0: data = bytes(sz)
            elif t & 1: data = d[p:p + sz]; p += sz
            else: data = bytes([d[p]]) * sz; p += 1
            secs[(cyl, h, smap[i])] = data
    out = b""
    for c in range(max_c + 1):
        for h in range(max_h + 1):
            for s in sorted(k[2] for k in secs if k[0] == c and k[1] == h):
                out += secs[(c, h, s)]
    return out


def read_dir(d, g):
    base = g["off"] * 40 * 128
    files = {}
    for i in range(g["drm"] + 1):
        e = d[base + i * 32: base + i * 32 + 32]
        if e[0] > 15:
            continue
        n = bytes(x & 0x7F for x in e[1:9]).decode("latin1").strip()
        x = bytes(x & 0x7F for x in e[9:12]).decode("latin1").strip()
        name = n + "." + x
        k = (e[0], name)
        ext = (e[12] & 31) + 32 * (e[14] & 63)
        recs = ext * 128 + e[15]
        f = files.setdefault(k, {"user": e[0], "name": name, "idx": i, "recs": 0, "blocks": set(), "ents": []})
        f["recs"] = max(f["recs"], recs)
        f["blocks"].update(b for b in e[16:32] if b)
        f["ents"].append((ext, [b for b in e[16:32] if b]))
    used_blocks = set()
    r, b = g["al0"], 0
    while r & 0x80:
        used_blocks.add(b); b += 1; r = (r << 1) & 0xFF
    for f in files.values():
        used_blocks |= f["blocks"]
    free = (g["dsm"] + 1 - len([b for b in used_blocks if b <= g["dsm"]])) * g["bls"]
    out = []
    for f in files.values():
        rec = {"user": f["user"], "name": f["name"], "idx": f["idx"], "size": f["recs"] * 128}
        words = text_words(file_bytes(d, g, f), f["name"])
        if words:
            rec["words"] = words
        out.append(rec)
    return out, free


def file_bytes(d, g, f):
    base = g["off"] * 40 * 128
    data = b""
    for _, blocks in sorted(f["ents"], key=lambda x: x[0]):
        for b in blocks:
            data += d[base + b * g["bls"]: base + (b + 1) * g["bls"]]
    return data[: f["recs"] * 128]


def text_words(data, name):
    """Words from files that read as text, so the site can search inside them."""
    if name.endswith((".COM", ".OVR", ".REL", ".PRL")) or not data:
        return []
    cut = data.find(b"\x1a")
    if cut >= 0:
        data = data[:cut]
    if not data:
        return []
    printable = sum(1 for c in data if 32 <= (c & 0x7F) < 127 or c in (9, 10, 13))
    if printable / len(data) < 0.9:
        return []
    text = bytes(c & 0x7F for c in data).decode("ascii", "replace").upper()
    seen = []
    for w in re.findall(r"[A-Z][A-Z0-9]{2,19}", text):
        if w not in seen:
            seen.append(w)
            if len(seen) >= 800:
                break
    return seen


def git_added(path):
    try:
        r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%as", "--", path],
                           cwd=HERE, capture_output=True, text=True, timeout=10)
        lines = r.stdout.strip().splitlines()
        if lines:
            return lines[-1]
    except Exception:
        pass
    return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def nice(stem):
    return re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", stem)).strip()


def main():
    if not os.path.isdir(DISKS):
        sys.exit("No disks folder next to this script.")
    by_stem = {}
    for folder in (DISKS, PRIVATE):
        if not os.path.isdir(folder):
            continue
        for n in os.listdir(folder):
            stem, ext = os.path.splitext(n)
            slot = by_stem.setdefault(stem.lower(), {})
            if ext.lower() in (".img", ".imd", ".dsk", ".scp") and folder == PRIVATE:
                slot["private" + ext.lower()] = n
            else:
                slot[ext.lower()] = n
    disks, skipped = [], []
    for stem_l, exts in sorted(by_stem.items()):
        listing = False
        img = exts.get(".img") or exts.get(".imd") or exts.get(".dsk")
        path = os.path.join(DISKS, img) if img else None
        if not img:
            img = exts.get("private.img") or exts.get("private.imd") or exts.get("private.dsk")
            if not img:
                continue
            path, listing = os.path.join(PRIVATE, img), True
        raw = open(path, "rb").read()
        data = parse_imd(raw) if raw[:3] == b"IMD" else raw
        g = GEOM.get(len(data))
        if not g:
            skipped.append((img, "not a Kaypro II or Kaypro 4 image (%d bytes)" % len(data))); continue
        files, free = read_dir(data, g)
        good = [f for f in files if NAME_OK.match(f["name"])]
        if not files or len(good) / len(files) < 0.7:
            skipped.append((img, "no readable directory, maybe a double sided disk read on one side")); continue
        stem = os.path.splitext(img)[0]
        photo = next((exts[e] for e in PHOTO_EXT if e in exts), None)
        desc = ""
        if ".txt" in exts:
            desc = open(os.path.join(DISKS, exts[".txt"]), encoding="utf-8", errors="replace").readline().strip()[:300]
        disks.append({
            "slug": "disk-" + re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-"),
            "title": nice(stem), "image": None if listing else img, "size": len(raw),
            "photo": photo, "flux": None if listing else exts.get(".scp"), "desc": desc,
            "listing": listing,
            "machine": g["machine"], "format": g["fmt"],
            "files": sorted(files, key=lambda f: f["idx"]),
            "used": sum(f["size"] for f in files), "free": free,
            "added": git_added(path),
        })
    cat = {"updated": datetime.date.today().isoformat(), "disks": disks}
    with open(os.path.join(DISKS, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f, indent=1)
    print("catalog.json: %d disk%s" % (len(disks), "" if len(disks) == 1 else "s"))
    for d in disks:
        extra = [x for x in ("photo", "flux", "desc") if d[x]] + (["listing only"] if d["listing"] else [])
        print("  %-40s %s %s" % (d["title"], d["machine"], ("with " + ", ".join(extra)) if extra else ""))
    for img, why in skipped:
        print("  skipped %s: %s" % (img, why))


if __name__ == "__main__":
    main()
