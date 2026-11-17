#!/usr/bin/env python3
"""Signature cachee RM (registre hors du site : ~/Desktop/RM/protection/signatures-RM.csv) + copyright + redimensionnement pour les photos du site.
Usage : rm_watermark.py IMAGES... --out DOSSIER [--inplace] [--max 2000] [--manifest fichier.csv] [--reveal DOSSIER]
"""
import argparse, csv, hashlib, os, sys, datetime
import numpy as np, piexif
from PIL import Image, ImageDraw, ImageFont, ImageOps

FONT = "/System/Library/Fonts/Supplemental/Didot.ttc"
ARTIST = "Romain Maulavé"
COPY = "© Romain Maulavé — romainmaulave.com — Tous droits réservés"
DELTA = 9  # ecart de luminosite du RM par rapport au fond (presque invisible)

def find_spot(lum, bw, bh):
    H, W = lum.shape
    mx, my = int(W*0.08), int(H*0.08)
    best = None
    step = max(4, bh//2)
    for y in range(my, H-my-bh, step):
        for x in range(mx, W-mx-bw, step):
            win = lum[y:y+bh, x:x+bw]
            s, m = win.std(), win.mean()
            cx, cy = (x+bw/2)/W, (y+bh/2)/H
            center = 1.0 if (0.3 < cx < 0.7 and 0.3 < cy < 0.7) else 0.0
            score = s*3 + (m/255)*20 + center*25 + (0 if 6 < m < 245 else 50)
            if best is None or score < best[0]:
                best = (score, x, y, m)
    return best[1], best[2], best[3]

def process(path, args, writer):
    im = Image.open(path)
    icc = im.info.get("icc_profile")
    try:
        exif_d = piexif.load(im.info["exif"]) if "exif" in im.info else {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}}
    except Exception:
        exif_d = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}}
    exif_d.pop("thumbnail", None); exif_d["1st"] = {}
    exif_d["0th"].pop(piexif.ImageIFD.Orientation, None)
    im = ImageOps.exif_transpose(im).convert("RGB")
    W, H = im.size
    if args.max and max(W, H) > args.max:
        r = args.max / max(W, H)
        im = im.resize((round(W*r), round(H*r)), Image.LANCZOS)
        W, H = im.size
    bh = max(12, round(min(W, H)*0.014))
    font = ImageFont.truetype(FONT, bh)
    tb = font.getbbox("RM")
    tw, th = tb[2]-tb[0], tb[3]-tb[1]
    lum = np.asarray(im.convert("L"), dtype=np.float32)
    x, y, m = find_spot(lum, tw+4, th+4)
    delta = DELTA if m < 128 else -DELTA
    base = np.asarray(im, dtype=np.int16)[y:y+th+4, x:x+tw+4].reshape(-1, 3).mean(0)
    col = tuple(int(max(0, min(255, c+delta))) for c in base)
    d = ImageDraw.Draw(im)
    d.text((x+2-tb[0], y+2-tb[1]), "RM", font=font, fill=col)
    exif_d["0th"].update({piexif.ImageIFD.Artist: ARTIST.encode(), piexif.ImageIFD.Copyright: COPY.encode(),
                          piexif.ImageIFD.ImageDescription: "Photo : Romain Maulavé".encode()})
    exif = piexif.dump(exif_d)
    out = path if args.inplace else os.path.join(args.out, os.path.basename(path))
    ext = os.path.splitext(out)[1].lower()
    if ext == ".png":
        im.save(out, "PNG", icc_profile=icc)
    elif ext == ".webp":
        im.save(out, "WEBP", quality=args.quality, method=6, exif=exif, icc_profile=icc)
    else:
        im.save(out, "JPEG", quality=args.quality, subsampling=0, optimize=True, progressive=True, exif=exif, icc_profile=icc)
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()[:16]
    writer.writerow([args.label or os.path.relpath(out), W, H, x, y, tw+4, th+4, delta, datetime.date.today().isoformat(), sha])
    if args.reveal:
        pad = th*3
        box = (max(0, x-pad), max(0, y-pad), min(W, x+tw+pad), min(H, y+th+pad))
        crop = ImageOps.autocontrast(im.crop(box).convert("L"), cutoff=2)
        crop = crop.resize((crop.width*6, crop.height*6), Image.NEAREST)
        crop.save(os.path.join(args.reveal, "revele-" + os.path.splitext(os.path.basename(path))[0] + ".png"))
    print(f"{path}: RM a x={x} y={y} ({tw+4}x{th+4}px), {W}x{H}")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("images", nargs="+"); p.add_argument("--out"); p.add_argument("--inplace", action="store_true")
    p.add_argument("--max", type=int, default=0); p.add_argument("--quality", type=int, default=96); p.add_argument("--manifest", default=os.path.expanduser("~/Desktop/RM/protection/signatures-RM.csv"))
    p.add_argument("--label", help="nom a inscrire dans le registre (sinon le chemin du fichier)")
    p.add_argument("--reveal")
    a = p.parse_args()
    if not a.inplace and not a.out: sys.exit("--out ou --inplace requis")
    for dd in (a.out, a.reveal):
        if dd: os.makedirs(dd, exist_ok=True)
    new = not os.path.exists(a.manifest)
    with open(a.manifest, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["fichier","largeur","hauteur","x","y","l_RM","h_RM","ecart","date","empreinte"])
        for img in a.images: process(img, a, w)
