#!/usr/bin/env python3
"""
build_catalog.py  Rebuild disks/catalog.json for Rieley's Archive.

Put files in the disks folder with matching names:
    xmas86.img    the sector image (required)
    xmas86.jpg    photo of the disk (optional: .jpg .jpeg .png .webp)
    xmas86.scp    raw flux capture (optional)
    xmas86.txt    one line description (optional)

Then run:  python build_catalog.py
Kaypro II and Kaypro 4 images are read as CP/M disks. PC images (160K, 180K,
320K, 360K, 720K, 1.2M and 1.44M) are read as DOS disks and boot in the DOS PC.
Images without a readable directory are skipped and listed.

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
# PC floppy sizes: sectors per track, sides, tracks, label used on the site
PC_GEOM = {
    163840: (8, 1, 40, "Single sided, 40 tracks, 160K"),
    184320: (9, 1, 40, "Single sided, 40 tracks, 180K"),
    327680: (8, 2, 40, "Double sided, 40 tracks, 320K"),
    368640: (9, 2, 40, "Double sided, 40 tracks, 360K"),
    737280: (9, 2, 80, "Double sided, 80 tracks, 720K"),
    1228800: (15, 2, 80, "Double sided, 80 tracks, high density, 1.2M"),
    1474560: (18, 2, 80, "Double sided, 80 tracks, high density, 1.44M"),
}
# FAT layout when a disk has no BPB (early DOS): media byte -> (sec/cluster, root entries, sec/FAT)
OLD_DOS = {0xFE: (1, 64, 1), 0xFC: (1, 64, 2), 0xFF: (2, 112, 1), 0xFD: (2, 112, 2)}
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
    if name.upper().endswith((".COM", ".OVR", ".REL", ".PRL", ".EXE", ".SYS", ".BIN", ".DRV", ".PIC", ".DAT")) or not data:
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


def dos_layout(d):
    """Read the FAT12 layout from the boot sector, or from the media byte on early DOS disks."""
    spt, heads, tracks, fmt = PC_GEOM[len(d)]
    bps = d[11] | d[12] << 8
    spc, res, nfat = d[13], d[14] | d[15] << 8, d[16]
    root, total = d[17] | d[18] << 8, d[19] | d[20] << 8
    spf = d[22] | d[23] << 8
    ok = (bps == 512 and spc in (1, 2, 4, 8) and res >= 1 and nfat in (1, 2) and 16 <= root <= 512
          and total * 512 == len(d) and 1 <= spf <= 12)
    if not ok:
        media = d[512]
        if media not in OLD_DOS or d[513:515] != b"\xff\xff":
            return None
        spc, root, spf = OLD_DOS[media]
        res, nfat = 1, 2
    fat_at = res * 512
    root_at = fat_at + nfat * spf * 512
    data_at = root_at + ((root * 32 + 511) // 512) * 512
    clusters = (len(d) - data_at) // (spc * 512)
    return dict(fat=fat_at, root=root_at, nroot=root, data=data_at, csize=spc * 512, clusters=clusters, fmt=fmt)


def fat12(d, L, n):
    o = L["fat"] + n * 3 // 2
    v = d[o] | d[o + 1] << 8
    return v >> 4 if n & 1 else v & 0xFFF


def dos_chain(d, L, start, limit):
    out, n, seen = b"", start, set()
    while 2 <= n < 0xFF0 and n not in seen and n - 2 < L["clusters"] and len(out) < limit:
        seen.add(n)
        o = L["data"] + (n - 2) * L["csize"]
        out += d[o:o + L["csize"]]
        n = fat12(d, L, n)
    return out[:limit]


def dos_entries(raw):
    for i in range(0, len(raw) - 31, 32):
        e = raw[i:i + 32]
        if e[0] == 0:
            break
        if e[0] == 0xE5 or e[11] == 0x0F or e[0] == 0x2E:
            continue
        yield e


def dos_name(e):
    n = e[0:8].decode("latin1").rstrip()
    x = e[8:11].decode("latin1").rstrip()
    if n[:1] == "\x05":
        n = "\xe5" + n[1:]
    return n + ("." + x if x else "")


def dos_date(e):
    t, dt = e[22] | e[23] << 8, e[24] | e[25] << 8
    if not dt:
        return None
    y, m, dd = 1980 + (dt >> 9), (dt >> 5) & 15, dt & 31
    if not (1 <= m <= 12 and 1 <= dd <= 31):
        return None
    return "%04d-%02d-%02d %02d:%02d" % (y, m, dd, t >> 11, (t >> 5) & 63)


def read_dos(d):
    """List every file on a FAT12 disk, folders included. Returns (files, free, volume, cluster) or None."""
    L = dos_layout(d)
    if not L:
        return None
    files, idx, volume = [], [0], [""]

    def walk(raw, path, depth):
        for e in dos_entries(raw):
            attr = e[11]
            name = dos_name(e)
            if attr & 0x08:
                if not path:
                    volume[0] = name.replace(".", "")
                continue
            if not NAME_OK.match(name.upper()):
                continue
            start, size = e[26] | e[27] << 8, int.from_bytes(e[28:32], "little")
            rec = {"user": 0, "name": path + name, "idx": idx[0], "size": 0 if attr & 0x10 else size}
            idx[0] += 1
            when = dos_date(e)
            if when:
                rec["date"] = when
            if attr & 0x10:
                rec["dir"] = True
                files.append(rec)
                if depth < 6 and start >= 2:
                    walk(dos_chain(d, L, start, 64 * 1024), path + name + "\\", depth + 1)
                continue
            words = text_words(dos_chain(d, L, start, size), name) if size else []
            if words:
                rec["words"] = words
            files.append(rec)

    walk(d[L["root"]:L["root"] + L["nroot"] * 32], "", 0)
    free = sum(1 for n in range(2, L["clusters"] + 2) if fat12(d, L, n) == 0) * L["csize"]
    return files, free, volume[0], L["csize"], L["fmt"]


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
        stem = os.path.splitext(img)[0]
        photo = next((exts[e] for e in PHOTO_EXT if e in exts), None)
        desc = ""
        if ".txt" in exts:
            desc = open(os.path.join(DISKS, exts[".txt"]), encoding="utf-8", errors="replace").readline().strip()[:300]
        entry = {
            "slug": "disk-" + re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-"),
            "title": nice(stem), "image": None if listing else img, "size": len(raw),
            "photo": photo, "flux": None if listing else exts.get(".scp"), "desc": desc,
            "listing": listing,
        }
        if listing:
            entry["local"] = "private/" + img  # only there on your own computer, for testing
        g = GEOM.get(len(data))
        if g:
            files, free = read_dir(data, g)
            good = [f for f in files if NAME_OK.match(f["name"])]
            if not files or len(good) / len(files) < 0.7:
                skipped.append((img, "no readable directory, maybe a double sided disk read on one side")); continue
            entry.update(system="cpm", machine=g["machine"], format=g["fmt"])
        elif len(data) in PC_GEOM:
            got = read_dos(data)
            if got:
                files, free, volume, csize, fmt = got
                entry.update(system="dos", machine="IBM PC", format=fmt, cluster=csize)
                if volume:
                    entry["volume"] = volume
            else:
                # no DOS directory: a booter that starts the computer itself
                files, free = [], 0
                entry.update(system="dos", machine="IBM PC", format=PC_GEOM[len(data)][3] + ", boots on its own", boot=True)
        else:
            skipped.append((img, "not a Kaypro or PC disk size (%d bytes)" % len(data))); continue
        entry.update(files=sorted(files, key=lambda f: f["idx"]),
                     used=sum(f["size"] for f in files), free=free, added=git_added(path))
        disks.append(entry)
    # Disk sets: Name.img plus Name-Data-1.img, Name-Data-2.img and so on boot together
    by_stem_slug = {os.path.splitext(d["local"] if d["listing"] else d["image"])[0].split("/")[-1].lower(): d for d in disks}
    for stem_l, lead in by_stem_slug.items():
        members = sorted((d for s, d in by_stem_slug.items() if s.startswith(stem_l + "-")), key=lambda d: d["title"].lower())
        if members:
            lead["setDisks"] = [lead["slug"]] + [m["slug"] for m in members]
            for i, m in enumerate(members):
                m["set"] = lead["slug"]
                m["setTitle"] = lead["title"]
    # A box photo for a set or a single disk: Name-box.jpg next to the disk photos
    for stem_l, d in by_stem_slug.items():
        stem = os.path.splitext(os.path.basename(d["local"] if d["listing"] else d["image"]))[0]
        for e in PHOTO_EXT:
            if os.path.exists(os.path.join(DISKS, stem + "-box" + e)):
                d["box"] = stem + "-box" + e
                break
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
