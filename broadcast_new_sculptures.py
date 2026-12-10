import csv
import json
import os
import subprocess
import urllib.parse
import urllib.request
import social_broadcaster_crm as s

STORE_BASE = "https://" + "patoriamz-dot." + "github." + "io/compunad-art-gallery/"

def previous_skus():
    try:
        old = subprocess.check_output(["git", "show", "HEAD~1:products.csv"], text=True, encoding="utf-8-sig")
    except Exception:
        return set()
    return {r["SKU"].strip() for r in csv.DictReader(old.splitlines()) if r.get("SKU")}

def refresh_tiktok():
    key, secret, rt = (os.getenv(k, "") for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))
    if not (key and secret and rt):
        return
    body = urllib.parse.urlencode({
        "client_key": key, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": rt
    }).encode()
    req = urllib.request.Request("https://" + "open." + "tiktokapis." + "com/v2/oauth/token/", data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    if data.get("access_token"):
        os.environ["TIKTOK_ACCESS_TOKEN"] = data["access_token"]

def main():
    seen = previous_skus()
    with open(s.PRODUCTS_CSV, encoding="utf-8-sig") as f:
        new_rows = [r for r in csv.DictReader(f) if r.get("SKU", "").strip() not in seen]
    if not new_rows:
        print("No new SKUs in this commit.")
        return
    refresh_tiktok()
    for row in new_rows:
        img = STORE_BASE + row["Image_Path"].lstrip("/")
        caption = f"New from Riara Ridge: {row.get('Title', row['SKU'])} ({row['SKU']}) — KES {row.get('Price_KES', '')} | {STORE_BASE}"
        print(row["SKU"], "Meta:", s.post_to_meta(caption, img) if hasattr(s, "post_to_meta") else "check_fn")
        print(row["SKU"], "TikTok:", s.post_to_tiktok(f"{row.get('Title', 'Kenyan Wood Sculpture')} ({row['SKU']})", img))

if __name__ == "__main__":
    main()

