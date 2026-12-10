import csv
import math
import os

STORE_BASE = "https://" + "patoriamz-dot." + "github." + "io/compunad-art-gallery/"
PRODUCTS_CSV = "products.csv"
JIJI_CSV = "jiji_upload.csv"
NEGOTIATION_BUFFER = 1.15


def jiji_category(row):
    text = f"{row.get('Category', '')} {row.get('Title', '')}".lower()
    if "table" in text or "stool" in text or "chair" in text:
        return "Home, Furniture & Appliances > Furniture"
    return "Home, Furniture & Appliances > Home Accessories"


def buffered_kes(raw_kes):
    try:
        val = float(str(raw_kes).replace(",", "").strip())
    except ValueError:
        return ""
    if val <= 0:
        return ""
    return str(int(math.ceil((val * NEGOTIATION_BUFFER) / 100.0) * 100))


def build_description(row):
    sku = (row.get("SKU") or "").strip()
    desc = (row.get("Description") or "").strip()
    lines = [
        desc,
        "",
        "- Hand-carved in Riara Ridge, Kiambu (Kenyan timber)",
        "- Condition: Brand New",
        "- Delivery: Nairobi & Kiambu rider, countrywide courier",
        "- Custom family monograms & corporate gifts available",
        f"- Ref: {sku} | WhatsApp: +254 708 285 554",
    ]
    return "\n".join(lines).strip()


def main():
    if not os.path.exists(PRODUCTS_CSV):
        return
    with open(PRODUCTS_CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    out_rows = []
    for row in rows:
        avail = (row.get("Availability") or "in_stock").strip().lower()
        if avail and avail != "in_stock":
            continue
        sku = (row.get("SKU") or "").strip()
        title = (row.get("Title") or sku).strip().replace("â€”", "-")
        img_path = (row.get("Image_Path") or "").lstrip("/")
        out_rows.append(
            {
                "SKU": sku,
                "Jiji_Title": f"{title} ({sku})"[:70],
                "Category": jiji_category(row),
                "Location": "Kiambu, Limuru (Riara Ridge) / Nairobi delivery",
                "Condition": "Brand New",
                "Price_KES": buffered_kes(row.get("Price_KES", "")),
                "Floor_KES": (row.get("Price_KES") or "").strip(),
                "Negotiable": "Yes",
                "Description": build_description(row),
                "Image_URL": STORE_BASE + img_path if img_path else "",
            }
        )

    fields = [
        "SKU",
        "Jiji_Title",
        "Category",
        "Location",
        "Condition",
        "Price_KES",
        "Floor_KES",
        "Negotiable",
        "Description",
        "Image_URL",
    ]
    with open(JIJI_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"Wrote {len(out_rows)} Jiji listings to {JIJI_CSV}")


if __name__ == "__main__":
    main()
