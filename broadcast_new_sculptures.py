import base64
import csv
import json
import os
import subprocess
import urllib.parse
import urllib.request
from nacl import encoding, public
import social_broadcaster_crm as s

STORE_BASE = "https://" + "patoriamz-dot." + "github." + "io/compunad-art-gallery/"

def previous_skus():
    try:
        old = subprocess.check_output(["git", "show", "HEAD~1:products.csv"], text=True, encoding="utf-8-sig")
    except Exception:
        return set()
    return {r["SKU"].strip() for r in csv.DictReader(old.splitlines()) if r.get("SKU")}

def save_repo_secret(name, value):
    pat, repo = os.getenv("GH_SECRETS_PAT", ""), os.getenv("GITHUB_REPOSITORY", "")
    if not (pat and repo and value):
        return
    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    base = ("https://" + "api." + "github." + "com/repos/") + f"{repo}/actions/secrets"
    with urllib.request.urlopen(urllib.request.Request(f"{base}/public-key", headers=headers), timeout=20) as r:
        pk = json.loads(r.read().decode())
    box = public.SealedBox(public.PublicKey(pk["key"].encode(), encoding.Base64Encoder()))
    payload = json.dumps({
        "encrypted_value": base64.b64encode(box.encrypt(value.encode())).decode(),
        "key_id": pk["key_id"],
    }).encode()
    req = urllib.request.Request(
        f"{base}/{name}",
        data=payload,
        method="PUT",
        headers={**headers, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20):
        print(f"Updated repo secret: {name}")

def refresh_tiktok():
    key, secret, rt = (os.getenv(k, "") for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))
    if not (key and secret and rt):
        return
    body = urllib.parse.urlencode({
        "client_key": key, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": rt
    }).encode()
    req = urllib.request.Request(
        "https://" + "open." + "tiktokapis." + "com/v2/oauth/token/",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    if data.get("access_token"):
        os.environ["TIKTOK_ACCESS_TOKEN"] = data["access_token"]
    new_rt = data.get("refresh_token")
    if new_rt and new_rt != rt:
        os.environ["TIKTOK_REFRESH_TOKEN"] = new_rt
        save_repo_secret("TIKTOK_REFRESH_TOKEN", new_rt)

def build_caption(row):
    title = (row.get("Title") or row["SKU"]).strip()
    desc = (row.get("Description") or "").strip()
    kes = (row.get("Price_KES") or "").strip()
    usd = (row.get("Price_USD") or "").strip()
    price_parts = [p for p in (f"KES {kes}" if kes else "", f"${usd}" if usd else "") if p]
    price_line = " | ".join(price_parts)
    lines = [f"New Arrival from our Riara Ridge Workshop: {title} ({row['SKU']})"]
    if desc:
        lines.append(desc)
    if price_line:
        lines.append(price_line)
    lines.append("Free delivery across Kenya | International shipping available")
    lines.append(f"Order / WhatsApp: +254 708 285 554 | {STORE_BASE}")
    return "\n\n".join(lines)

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
        caption = build_caption(row)
        print(row["SKU"], "Meta:", s.post_to_facebook_and_instagram(caption, img))
        print(row["SKU"], "TikTok:", s.post_to_tiktok(f"{row.get('Title', 'Kenyan Wood Sculpture')} ({row['SKU']})", img))

if __name__ == "__main__":
    main()

