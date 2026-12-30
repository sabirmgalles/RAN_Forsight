"""Captures d'écran avec Playwright. Le sandbox bloque les serveurs de tuiles (EOX / AWS) :
les tuiles sont donc REMPLACÉES par une texture de substitution générée localement (démo uniquement).
Dans un navigateur normal, l'imagerie Sentinel-2 réelle est chargée.
Created By Sabir MGALLES"""
import io, math, sys
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

def tile_lonlat(z, x, y, px, py):
    n = 2 ** z
    gx = (x + px / 256) / n
    gy = (y + py / 256) / n
    lon = gx * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy))))
    return lon, lat

def fake_sat(z, x, y):
    px, py = np.meshgrid(np.arange(256), np.arange(256))
    n = 2 ** z
    lon = ((x + px / 256) / n) * 360 - 180
    gy = (y + py / 256) / n
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * gy))))
    f = lambda a, b, s: np.sin(lon * a * 40 + lat * b * 40 + s)
    noise = (f(9, 7, 0) + f(23, 31, 1.7) + f(41, 29, 3.1)) / 3
    coast = 10.33 + 0.07 * np.sin(lat * 60) + 0.35 * (lat - 36.85) + 0.5*np.where(lat < 36.82, 0, 0)  # trait de côte schématique
    lac = ((lon - 10.235) / 0.035) ** 2 + ((lat - 36.805) / 0.03) ** 2 < 1
    sea = (lon > coast) | lac
    land = np.stack([95 + 35 * noise, 112 + 28 * noise, 78 + 22 * noise], -1)
    water = np.stack([18 + 8 * noise, 56 + 14 * noise, 92 + 16 * noise], -1)
    urban = (np.exp(-(((lon - 10.19) / 0.07) ** 2 - ((lat - 36.81) / 0.06) ** 2)) > 0.35)[..., None]
    land = np.where(urban, np.stack([128 + 30 * noise] * 3, -1), land)
    img = np.where(sea[..., None], water, land).clip(0, 255).astype("uint8")
    b = io.BytesIO(); Image.fromarray(img).save(b, "JPEG", quality=82); return b.getvalue()

def flat_dem():
    b = io.BytesIO(); Image.new("RGB", (256, 256), (128, 0, 0)).save(b, "PNG"); return b.getvalue()

DEM = flat_dem()

def route_tiles(route):
    u = route.request.url
    if "tiles.maps.eox.at" in u:
        z, y, x = [int(s) for s in u.split("/default/g/")[1].split(".")[0].split("/")]
        route.fulfill(status=200, content_type="image/jpeg", body=fake_sat(z, x, y))
    elif "elevation-tiles-prod" in u:
        route.fulfill(status=200, content_type="image/png", body=DEM)
    else:
        route.continue_()

out = sys.argv[1] if len(sys.argv) > 1 else "shots"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = b.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=2)
    page = ctx.new_page()
    page.on("console", lambda m: print("console:", m.type, m.text[:160]) if m.type == "error" else None)
    page.route("**/*", route_tiles)
    page.goto(__import__("os").environ.get("APP_URL", "http://127.0.0.1:5173/"))
    page.wait_for_selector(".site-pin", timeout=30000)
    page.wait_for_timeout(5000)
    page.screenshot(path=f"{out}/01-vue-4d.png")
    # sélection d'une cellule en alerte
    page.click(".alarms li button >> nth=0")
    page.wait_for_selector(".inspector .factors li", timeout=30000)
    page.wait_for_timeout(4500)
    page.screenshot(path=f"{out}/02-inspecteur.png")
    # remontée dans le temps (4D)
    box = page.locator(".strip-main").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.55, box["y"] + box["height"] / 2)
    page.wait_for_timeout(2500)
    page.screenshot(path=f"{out}/03-timeline-4d.png")
    # vue 2D
    page.click(".controls button >> nth=0")
    page.wait_for_timeout(3500)
    page.screenshot(path=f"{out}/04-vue-2d.png")
    # --- scènes supplémentaires ---
    page.click(".controls button >> nth=0")  # retour 3D
    page.click(".inspector .close")
    page.click(".controls button >> nth=2"); page.click(".tech >> nth=0"); page.click(".tech >> nth=1")  # 6G seule, vue recentrée
    page.wait_for_timeout(2500)
    page.click(".speeds button >> nth=2")
    page.wait_for_timeout(3000)
    page.screenshot(path=f"{out}/05-6g-pilote.png")
    page.click(".tech >> nth=0"); page.click(".tech >> nth=1")
    page.click(".controls button >> nth=1")  # orbite
    page.wait_for_timeout(5000)
    page.click(".controls button >> nth=1")
    page.screenshot(path=f"{out}/06-orbite.png")
    page.click(".deck .play")
    page.wait_for_timeout(500)
    page.mouse.click(box["x"] + box["width"] * 0.30, box["y"] + box["height"] / 2)
    page.wait_for_timeout(2500)
    page.screenshot(path=f"{out}/07-passe-4d.png")
    page.click(".deck .adv")
    page.wait_for_selector(".login")
    page.wait_for_timeout(800)
    page.screenshot(path=f"{out}/08-connexion.png")
    b.close()
