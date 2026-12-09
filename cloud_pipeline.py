import os, re, io, csv, json, time
from datetime import datetime
from PIL import Image
from google import genai
from google.genai import types
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

BASE_URL = "https://" + "patoriamz-dot" + ".github.io/" + "compunad-art-gallery/"
SCHEMA_ORG = "https://" + "schema." + "org/"
SITEMAP_NS = "http://" + "www.sitemaps." + "org/schemas/sitemap/0.9"
FOLDER_NAME = "Compunad New Sculptures"
STATE_FILE = "processed_photos.json"
PRODUCTS_CSV = "products.csv"
WEB_IMG_DIR = "web-images"

SCOPES = [
    "https://" + "www.googleapis." + "com/auth/drive.readonly",
    "https://" + "www.googleapis." + "com/auth/spreadsheets"
]

def get_google_creds():
    creds = Credentials.from_authorized_user_info(json.loads(os.environ["GOOGLE_TOKEN_JSON"]), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds

def load_processed():
    return set(json.load(open(STATE_FILE, encoding="utf-8-sig"))) if os.path.exists(STATE_FILE) else set()

def save_processed(ids):
    json.dump(sorted(list(ids)), open(STATE_FILE, "w", encoding="utf-8"), indent=2)

def find_drive_folder_id(drive_service, folder_name):
    q = f"name = '{folder_name}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    files = drive_service.files().list(q=q, fields="files(id, name)", pageSize=10).execute().get("files", [])
    return files[0]["id"] if files else None

def download_drive_file(drive_service, file_id):
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, drive_service.files().get_media(fileId=file_id))
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue()

def get_live_kes_to_usd_rate():
    try:
        fx_url = "https://" + "open.er-api." + "com/v6/latest/KES"
        data = requests.get(fx_url, timeout=10).json()
        rate = float(data.get("rates", {}).get("USD", 0))
        if rate > 0:
            return rate
    except Exception:
        pass
    return 1.0 / 129.0

def compress_under_120kb(raw_bytes, max_dim=1100, target_bytes=120000):
    with Image.open(io.BytesIO(raw_bytes)) as img:
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        for q in (84, 76, 68, 60, 52):
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=q, optimize=True)
            data = buf.getvalue()
            if len(data) <= target_bytes:
                return data
        return data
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
    resp = None
    for attempt in range(5):
        try:
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"), prompt]
            )
            break
        except Exception as e:
            if attempt == 4:
                raise
            wait_sec = 5 * (2 ** attempt)
            print(f"Gemini busy ({e}), retrying in {wait_sec}s...")
            time.sleep(wait_sec)
    raw = re.sub(r"^```json\s*|\s*```$", "", resp.text.strip(), flags=re.MULTILINE).strip()
    return json.loads(raw)

def main():
    creds = get_google_creds()
    drive_service = build("drive", "v3", credentials=creds)
    folder_id = find_drive_folder_id(drive_service, FOLDER_NAME)
    if not folder_id:
        print(f"Google Drive folder '{FOLDER_NAME}' not found yet.")
        return

    processed = load_processed()
    q = f"'{folder_id}' in parents and mimeType contains 'image/' and trashed = false"
    new_items = [f for f in drive_service.files().list(q=q, fields="files(id, name)", pageSize=50).execute().get("files", []) if f["id"] not in processed]
    if not new_items:
        print("No new sculpture photos in Google Drive folder.")
        return

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    sheets_service = build("sheets", "v4", credentials=creds)
    sheet_id = os.environ["GOOGLE_SHEET_ID"]

    with open(PRODUCTS_CSV, mode="r", encoding="utf-8-sig") as f:
        products = list(csv.DictReader(f))
        fieldnames = list(products[0].keys())

    nums = [int(re.search(r"(\d+)$", p["SKU"]).group(1)) for p in products if re.search(r"(\d+)$", p.get("SKU", ""))]
    next_num = (max(nums) + 1) if nums else 1
    fx_rate = get_live_kes_to_usd_rate(); sample_prices = ", ".join([f"{p['Title']}: KES {p['Price_KES']} / USD {p['Price_USD']}" for p in products[:5]])
    sheet_rows = []

    for item in new_items:
        sku = f"CAG-{next_num:03d}"
        print(f"Processing {sku}: {item['name']}...")
        raw_bytes = download_drive_file(drive_service, item["id"])
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85, optimize=True)
            opt_bytes = buf.getvalue()

        meta = analyze_sculpture(client, opt_bytes, sample_prices)
        slug = re.sub(r"[^a-z0-9-]", "", meta["seo_slug"].lower()) or f"hand-carved-wood-sculpture-{next_num:03d}"
        rel_path = f"{WEB_IMG_DIR}/{slug}.jpg"
        with open(rel_path, "wb") as f:
            f.write(opt_bytes)

        products.append({
            "SKU": sku, "Title": meta["title"], "Category": meta["category"],
            "Price_KES": str(meta["price_kes"]), "Price_USD": str(max(5, round(int(meta["price_kes"]) * fx_rate * 1.45))),
            "Image_Path": rel_path, "Description": meta["description"]
        })
        sheet_rows.append([sku, meta["title"], meta["description"], BASE_URL, BASE_URL + rel_path, "in_stock", f"{float(meta['price_kes']):.2f} KES", "new", "Compunad Art & Sculpture Gallery"])
        processed.add(item["id"])
        print(f"  -> Published {sku}: {meta['title']} (KES {meta['price_kes']} / USD {meta['price_usd']})")
        next_num += 1

    with open(PRODUCTS_CSV, mode="w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(products)
    save_processed(processed)

    if sheet_rows:
        sheets_service.spreadsheets().values().append(
            spreadsheetId=sheet_id,
            range="Merchant_Feed!A:I",
            valueInputOption="USER_ENTERED",
            body={"values": sheet_rows}
        ).execute()

    today = datetime.utcnow().strftime("%Y-%m-%d")
    item_list = [{
        "@type": "ListItem", "position": idx,
        "item": {
            "@type": "Product", "sku": p["SKU"], "name": p["Title"], "description": p["Description"],
            "image": BASE_URL + p["Image_Path"],
            "brand": {"@type": "Brand", "name": "Compunad Art & Sculpture Gallery"},
            "offers": {"@type": "Offer", "url": BASE_URL, "priceCurrency": "KES", "price": p["Price_KES"], "availability": SCHEMA_ORG + "InStock", "itemCondition": SCHEMA_ORG + "NewCondition"}
        }
    } for idx, p in enumerate(products, start=1)]

    schema_json = json.dumps({"@context": SCHEMA_ORG.rstrip("/"), "@type": "ItemList", "name": "Compunad Art & Sculpture Gallery Catalog", "itemListElement": item_list}, separators=(",", ":"))
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    s_start = html.find('<script id="compunad-schema-jsonld"')
    s_end = html.find('</script>', s_start) + 9
    html = html[:s_start] + f'<script id="compunad-schema-jsonld" type="application/ld+json">{schema_json}</script>' + html[s_end:]
    html = re.sub(r"Explore \d+ Sculptures", f"Explore {len(products)} Sculptures", html)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)

    sitemap = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="{SITEMAP_NS}">\n  <url><loc>{BASE_URL}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>\n  <url><loc>{BASE_URL}printable-thank-you-review-slip.html</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>\n</urlset>'
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap)

    for fname, headers, row_fn in [
        ("jumia_upload.csv", ["SellerSKU", "Name", "Brand", "Description", "Price", "Quantity", "MainImage"], lambda p: [p["SKU"], p["Title"], "Generic", p["Description"], p["Price_KES"], 3, BASE_URL + p["Image_Path"]]),
        ("kilimall_upload.csv", ["SKU", "Product Name", "Category", "Description", "Price (KES)", "Stock", "Image URL"], lambda p: [p["SKU"], p["Title"], p["Category"], p["Description"], p["Price_KES"], 3, BASE_URL + p["Image_Path"]]),
        ("etsy_upload.csv", ["SKU", "Title", "Description", "Price_USD", "Quantity", "Tags", "Image_1"], lambda p: [p["SKU"], p["Title"], p["Description"], p["Price_USD"], 3, "kenyan wood carving, handmade sculpture, african home decor, bespoke wood gift", BASE_URL + p["Image_Path"]])
    ]:
        with open(fname, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for p in products:
                w.writerow(row_fn(p))

if __name__ == "__main__":
    main()









