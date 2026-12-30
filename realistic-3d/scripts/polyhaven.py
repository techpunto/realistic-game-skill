"""Fetch free CC0 photo scans from Poly Haven (photogrammetry surfaces with real height maps, scanned models, HDR skies).

python polyhaven.py find <textures|models|hdris> [word ...]
python polyhaven.py get <out dir> [--res 2k] <asset> [<asset> ...]

Textures become <asset>_{diff,nor,arm,disp}.*  (nor = OpenGL normal, arm = occlusion/roughness/metal, disp = height),
models <asset>/<asset>.gltf, skies <asset>.hdr. Standard library only."""
import json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
UA = {"User-Agent": "Mozilla/5.0 (3d asset fetch)"}


def read(url):
    if not url.startswith(("https://api.polyhaven.com/", "https://dl.polyhaven.org/")):
        raise ValueError("unexpected address: " + url)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def save(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = read(url)
        with open(path, "wb") as f:
            f.write(data)
    return path


def pick(d, res):
    return d.get(res) or d[sorted(d, key=lambda k: int(k[:-1]))[0]]


def get(asset, out, res):
    f = json.loads(read("https://api.polyhaven.com/files/" + asset))
    if "hdri" in f:
        return [save(pick(f["hdri"], res)["hdr"]["url"], f"{out}/{asset}.hdr")]
    if "gltf" in f and "fbx" in f:  # models list their textures too, but only models come as fbx
        g = pick(f["gltf"], res)["gltf"]
        paths = [save(g["url"], f"{out}/{asset}/{asset}.gltf")]
        for rel, i in g["include"].items():
            if ".." in rel or rel.startswith("/"):
                raise ValueError("unsafe path in asset: " + rel)
            save(i["url"], f"{out}/{asset}/{rel}")
        return paths
    done = []
    for key, short, kinds in (("Diffuse", "diff", ("jpg", "png")), ("nor_gl", "nor", ("jpg", "png")), ("arm", "arm", ("jpg", "png")), ("Displacement", "disp", ("png", "jpg"))):
        if key in f:
            m = pick(f[key], res)
            kind = next(k for k in kinds if k in m)
            done.append(save(m[kind]["url"], f"{out}/{asset}_{short}.{kind}"))
        else:
            print(f"  {asset} has no {short} map")
    return done


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "find":
        for k, v in sorted(json.loads(read("https://api.polyhaven.com/assets?t=" + a[1])).items(), key=lambda x: -x[1]["download_count"]):
            text = " ".join([k, v["name"], *v["categories"], *v["tags"]]).lower()
            if all(w.lower() in text for w in a[2:]):
                print(k, "|", ", ".join(v["categories"][:4]))
    elif len(a) >= 3 and a[0] == "get":
        res = "2k"
        if "--res" in a:
            i = a.index("--res")
            res = a[i + 1]
            del a[i:i + 2]
        with ThreadPoolExecutor(6) as e:
            for x in e.map(lambda n: get(n, a[1], res), a[2:]):
                print("\n".join(x))
    else:
        sys.exit(__doc__)
