#!/usr/bin/env python3
"""Regenerate catalog.json (canonical remote catalog) + launcher-assets/catalog.json
(bundled fallback, same schema) from patches/*/build.sh + zh50-latest Release assets.

Usage: update-catalog.py [--assets-json FILE]
Without --assets-json, queries the Release via `gh api` (GH_TOKEN in CI).
Publishing a new app build then only needs: upload asset to zh50-latest +
run this script (workflows do it automatically) — launcher fetches
catalog.json from raw.githubusercontent on start, no launcher rebuild.
"""
import json, re, subprocess, sys, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "133528503334/artcraft-android-zh50"
TAG = "zh50-latest"
# display order + Chinese desc (launcher cards)
ORDER = [
    ("photocraft", "PhotoCraft", "图像编辑"), ("vectorcraft", "VectorCraft", "矢量绘图"),
    ("filmcraft", "FilmCraft", "视频剪辑"), ("lightcraft", "LightCraft", "照片调色"),
    ("pdfcraft", "PdfCraft", "PDF编辑"), ("effectcraft", "EffectCraft", "特效合成"),
    ("designcraft", "DesignCraft", "平面排版"), ("figcraft", "FigCraft", "界面设计"),
    ("wordcraft", "WordCraft", "文档写作"), ("soundcraft", "SoundCraft", "音频编辑"),
    ("deckcraft", "DeckCraft", "演示文稿"), ("cadcraft", "CADCraft", "CAD制图"),
    ("gridcraft", "GridCraft", "电子表格"), ("materialcraft", "MaterialCraft", "材质设计"),
    ("texturecraft", "TextureCraft", "纹理绘制"), ("anicraft", "AniCraft", "2D动画"),
]
SCALE = {"pdfcraft": 100, "wordcraft": 100, "photocraft": 200, "vectorcraft": 65}  # rest 50 (user device feedback)
LAUNCHER = {"name": "ArtCraft Launcher", "package": "com.xiaojie.artcraftlauncher",
            "versionName": "0.3.4", "versionCode": 13,
            "asset": "ArtCraft-Launcher-0.3.4.apk"}

def build_sh(app_id):
    txt = (ROOT / "patches" / app_id / "build.sh").read_text()
    def get(k):
        m = re.search(rf'^{k}="([^"]+)"', txt, re.M)
        assert m, f"{app_id} build.sh missing {k}"
        return m.group(1)
    return get("PACKAGE"), get("VERSION_NAME"), int(get("VERSION_CODE"))

def assets():
    if "--assets-json" in sys.argv:
        data = json.load(open(sys.argv[sys.argv.index("--assets-json") + 1]))
    else:
        out = subprocess.check_output(
            ["gh", "api", f"repos/{REPO}/releases/tags/{TAG}"], text=True)
        data = json.loads(out)
    return {a["name"]: a for a in data["assets"]}

def main():
    rel = assets()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    apps = []
    for app_id, name, desc in ORDER:
        pkg, vname, vcode = build_sh(app_id)
        upstream = vname.split("-zh50")[0]
        asset = f"{name}-{upstream}-zh50-arm64.apk"
        a = rel.get(asset)
        assert a, f"release asset missing: {asset}"
        apps.append({
            "id": app_id, "name": name, "desc": desc, "package": pkg,
            "versionName": vname, "versionCode": vcode,
            "sizeBytes": a["size"], "asset": asset,
            "downloadUrl": f"https://github.com/{REPO}/releases/download/{TAG}/{asset}",
            "status": "published", "interfaceScale": SCALE.get(app_id, 50),
            "updatedAt": a.get("updated_at", now),
        })
    launcher = dict(LAUNCHER)
    la = rel.get(launcher["asset"])
    launcher["sizeBytes"] = la["size"] if la else 0
    launcher["downloadUrl"] = (
        f"https://github.com/{REPO}/releases/download/{TAG}/{launcher['asset']}")
    launcher["updatedAt"] = la.get("updated_at", now) if la else now
    catalog = {"suite": "ArtCraft official 16", "updatedAt": now,
               "launcher": launcher, "apps": apps}
    text = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    (ROOT / "catalog.json").write_text(text)
    (ROOT / "launcher-assets" / "catalog.json").write_text(text)
    print(f"catalog: {len(apps)} apps, launcher {launcher['versionName']} "
          f"size={launcher['sizeBytes']}")

if __name__ == "__main__":
    main()
