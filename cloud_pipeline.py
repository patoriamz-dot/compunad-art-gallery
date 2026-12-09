import os
import re
import io
import csv
import json
import requests
from datetime import datetime
from PIL import Image
from google import genai
from google.genai import types
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

BASE_URL = "https://" + "patoriamz-dot" + ".github.io/" + "compunad-art-gallery/"
PHOTOS_API = "https://" + "photoslibrary.googleapis." + "com/v1"
SCHEMA_ORG = "https://" + "schema." + "org/"
SITEMAP_NS = "http://" + "www.sitemaps." + "org/schemas/sitemap/0.9"

ALBUM_NAME = "Compunad New Sculptures"
STATE_FILE = "processed_photos.json"
PRODUCTS_CSV = "products.csv"
WEB_IMG_DIR = "web-images"

SCOPES = [
    "https://" + "www.googleapis." + "com/auth/photoslibrary.readonly",
    "https://" + "www.googleapis." + "com/auth/spreadsheets"
]

def get_google_creds():
    token_json = os.environ["GOOGLE_TOKEN_JSON"]
    creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds

def load_processed():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_processed(ids):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(ids)), f, indent=2)

def find_album_id(headers):
    res = requests.get(f"{PHOTOS_API}/albums", headers=headers, timeout=20).json()
    for a in res.get("albums", []):
        if a.get("title", "").strip().lower() == ALBUM_NAME.lower():
            return a.get("id")
    return None

def analyze_sculpture(client, img_bytes, sample_prices):
    prompt = f"""
You are the head merchandiser for Compunad Art & Sculpture Gallery in Riara Ridge, Kenya.
Inspect this wood sculpture photo and return ONLY valid JSON with these keys:
- "seo_slug": lowercase hyphenated SEO filename without extension (e.g. "hand-carved-african-giraffe-wood-sculpture-01")
- "title": clean product title (4-8 words)
- "category": one of ["Animal Sculptures", "Custom Monograms", "Wall Plaques", "Figurines & Decor", "Functional Art"]
- "description": persuasive 2-sentence product description highlighting hand-carved Kenyan wood craftsmanship
- "price_kes": integer retail price in KES (calibrated to: {sample_prices})
- "price_usd": integer international retail price in USD (~1.5x KES equivalent)
Return strictly JSON, no markdown fences.
"""
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"), prompt]
    )
    raw = re.sub(r"^```json\s*|\s*```$", "", resp.text.strip(), flags=re.MULTILINE).strip()
    return json.loads(raw)

def main():
    creds = get_google_creds()
    headers = {"Authorization": f"Bearer {creds.token}"}
    album_id = find_album_id(headers)
    if not album_id:
        print(f"Album '{ALBUM_NAME}' not found yet.")
        return

    processed = load_processed()
    search_res = requests.post(
        f"{PHOTOS_API}/mediaItems:search",
        headers=headers,
        json={"albumId": album_id, "pageSize": 25},
        timeout=20
    ).json()

    new_items = [
        m for m in search_res.get("mediaItems", [])
        if m["id"] not in processed and m.get("mimeType", "").startswith("image/")
    ]
    if not new_items:
        print("No new sculpture photos to process.")
        return

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    sheets_service = build("sheets", "v4", credentials=creds)
    sheet_id = os.environ["GOOGLE_SHEET_ID"]

    with open(PRODUCTS_CSV, mode="r", encoding="utf-8-sig") as f:
        products = list(csv.DictReader(f))
        fieldnames = list(products[0].keys())

    nums = [int(re.search(r"(\d+)$", p["SKU"]).group(1)) for p in products if re.search(r"(\d+)$", p.get("SKU", ""))]
    next_num = (max(nums) + 1) if nums else 1
    sample_prices = ", ".join([f"{p['Title']}: KES {p['Price_KES']} / USD {p['Price_USD']}" for p in products[:5]])

    sheet_rows_to_append = []

    for item in new_items:
        sku = f"CAG-{next_num:03d}"
        raw_bytes = requests.get(item["baseUrl"] + "=d", timeout=30).content

        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85, optimize=True)
            opt_bytes = buf.getvalue()

        meta = analyze_sculpture(client, opt_bytes, sample_prices)
        slug = re.sub(r"[^a-z0-9-]", "", meta["seo_slug"].lower()) or f"hand-carved-wood-sculpture-{next_num:03d}"
        out_name = f"{slug}.jpg"
        rel_path = f"{WEB_IMG_DIR}/{out_name}"

        with open(rel_path, "wb") as f:
            f.write(opt_bytes)

        new_row = {
            "SKU": sku,
            "Title": meta["title"],
            "Category": meta["category"],
            "Price_KES": str(meta["price_kes"]),
            "Price_USD": str(meta["price_usd"]),
            "Image_Path": rel_path,
            "Description": meta["description"]
        }
        products.append(new_row)

        sheet_rows_to_append.append([
            sku,
            meta["title"],
            meta["description"],
            BASE_URL,
            BASE_URL + rel_path,
            "in_stock",
            f"{float(meta['price_kes']):.2f} KES",
            "new",
            "Compunad Art & Sculpture Gallery"
        ])

        processed.add(item["id"])
        print(f"Published {sku}: {meta['title']} (KES {meta['price_kes']} / USD {meta['price_usd']})")
        next_num += 1

    with open(PRODUCTS_CSV, mode="w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(products)
    save_processed(processed)

    if sheet_rows_to_append:
        sheets_service.spreadsheets().values().append(
            spreadsheetId=sheet_id,
            range="Merchant_Feed!A:I",
            valueInputOption="USER_ENTERED",
            body={"values": sheet_rows_to_append}
        ).execute()

    today = datetime.utcnow().strftime("%Y-%m-%d")
    item_list = []
    for idx, p in enumerate(products, start=1):
        item_list.append({
            "@type": "ListItem",
            "position": idx,
            "item": {
                "@type": "Product",
                "sku": p["SKU"],
                "name": p["Title"],
                "description": p["Description"],
                "image": BASE_URL + p["Image_Path"],
                "brand": {"@type": "Brand", "name": "Compunad Art & Sculpture Gallery"},
                "offers": {
                    "@type": "Offer",
                    "url": BASE_URL,
                    "priceCurrency": "KES",
                    "price": p["Price_KES"],
                    "availability": SCHEMA_ORG + "InStock",
                    "itemCondition": SCHEMA_ORG + "NewCondition"
                }
            }
        })
    schema_json = json.dumps({
        "@context": SCHEMA_ORG.rstrip("/"),
        "@type": "ItemList",
        "name": "Compunad Art & Sculpture Gallery Catalog",
        "itemListElement": item_list
    }, separators=(",", ":"))

    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = re.sub(
        r'<script id="compunad-schema-jsonld" type="application/ld\+json">.*?</script>',
        f'<script id="compunad-schema-jsonld" type="application/ld+json">{schema_json}</script>',
        html
    )
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)

    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="{SITEMAP_NS}">
  <url><loc>{BASE_URL}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>
  <url><loc>{BASE_URL}printable-thank-you-review-slip.html</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>
</urlset>"""
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap)

    with open("jumia_upload.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["SellerSKU", "Name", "Brand", "Description", "Price", "Quantity", "MainImage"])
        for p in products:
            w.writerow([p["SKU"], p["Title"], "Generic", p["Description"], p["Price_KES"], 3, BASE_URL + p["Image_Path"]])

    with open("kilimall_upload.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["SKU", "Product Name", "Category", "Description", "Price (KES)", "Stock", "Image URL"])
        for p in products:
            w.writerow([p["SKU"], p["Title"], p["Category"], p["Description"], p["Price_KES"], 3, BASE_URL + p["Image_Path"]])

    with open("etsy_upload.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["SKU", "Title", "Description", "Price_USD", "Quantity", "Tags", "Image_1"])
        for p in products:
            w.writerow([p["SKU"], p["Title"], p["Description"], p["Price_USD"], 3, "kenyan wood carving, handmade sculpture, african home decor, bespoke wood gift", BASE_URL + p["Image_Path"]])

if __name__ == "__main__":
    main()
