import os, csv, json, math, requests
from datetime import datetime

STORE_URL = "https://" + "patoriamz-dot" + ".github.io/" + "compunad-art-gallery/"
GRAPH_API = "https://" + "graph.facebook." + "com/v21.0/"
PRODUCTS_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "products.csv")
LEADS_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "social_scored_leads.csv")

BUYER_INTENT_KEYWORDS = {
    "price": 2.2, "how much": 2.5, "cost": 2.0, "kes": 2.0, "buy": 2.8,
    "order": 2.8, "deliver": 2.2, "delivery": 2.2, "nairobi": 1.8, "location": 1.8,
    "where": 1.5, "available": 2.0, "custom": 2.4, "gift": 1.9, "corporate": 2.5,
    "whatsapp": 2.6, "mpesa": 2.8, "ship": 2.0, "dm": 1.7, "interested": 2.3
}

def score_comment_intent(text):
    t = (text or "").lower()
    raw_x = sum(w for kw, w in BUYER_INTENT_KEYWORDS.items() if kw in t) + (0.8 if "?" in t else 0.0)
    intent_prob = round(math.tanh(raw_x / 3.5), 4)
    sech_val = 1.0 / math.cosh(raw_x / 3.5)
    urgency_slope = round(sech_val * sech_val, 4)
    tier = "HOT_LEAD" if intent_prob >= 0.70 else ("WARM_LEAD" if intent_prob >= 0.35 else "LOW_INTENT")
    return intent_prob, urgency_slope, tier

def post_to_facebook_and_instagram(caption, image_url):
    token = os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip()
    fb_page_id = os.environ.get("META_FB_PAGE_ID", "").strip()
    ig_user_id = os.environ.get("META_IG_USER_ID", "").strip()
    results = {}
    if token and fb_page_id:
        r = requests.post(f"{GRAPH_API}{fb_page_id}/photos", data={"url": image_url, "caption": caption, "access_token": token}, timeout=20)
        results["facebook"] = r.json()
    if token and ig_user_id:
        c_res = requests.post(f"{GRAPH_API}{ig_user_id}/media", data={"image_url": image_url, "caption": caption, "access_token": token}, timeout=20).json()
        if "id" in c_res:
            results["instagram"] = requests.post(f"{GRAPH_API}{ig_user_id}/media_publish", data={"creation_id": c_res["id"], "access_token": token}, timeout=20).json()
    return results

def post_to_linkedin(caption, article_url):
    token = os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip()
    author_urn = os.environ.get("LINKEDIN_AUTHOR_URN", "").strip()
    if not (token and author_urn):
        return {"linkedin": "skipped_missing_credentials"}
    li_url = "https://" + "api.linkedin." + "com/v2/ugcPosts"
    headers = {"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"}
    payload = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": caption},
                "shareMediaCategory": "ARTICLE",
                "media": [{"status": "READY", "originalUrl": article_url}]
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
    }
    return {"linkedin": requests.post(li_url, headers=headers, json=payload, timeout=20).json()}

def fetch_and_score_youtube_comments():
    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    channel_id = os.environ.get("YOUTUBE_CHANNEL_ID", "").strip()
    if not (yt_key and channel_id):
        return []
    yt_url = "https://" + "www.googleapis." + "com/youtube/v3/commentThreads"
    params = {"part": "snippet", "allThreadsRelatedToChannelId": channel_id, "maxResults": 30, "key": yt_key}
    res = requests.get(yt_url, params=params, timeout=20).json()
    scored = []
    for item in res.get("items", []):
        top = item["snippet"]["topLevelComment"]["snippet"]
        prob, slope, tier = score_comment_intent(top.get("textDisplay", ""))
        if tier in ("HOT_LEAD", "WARM_LEAD"):
            scored.append({
                "timestamp": datetime.utcnow().isoformat(),
                "platform": "YouTube",
                "author": top.get("authorDisplayName", ""),
                "comment": top.get("textDisplay", ""),
                "intent_tanh": prob,
                "urgency_sech2": slope,
                "tier": tier
            })
    return scored


def post_to_tiktok(caption, image_url):
    token = os.environ.get("TIKTOK_ACCESS_TOKEN", "").strip()
    if not token:
        return {"tiktok": "skipped_missing_credentials"}
    tt_url = "https://" + "open.tiktokapis." + "com/v2/post/publish/content/init/"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    payload = {
        "post_info": {
            "title": caption[:90],
            "description": caption[:2000],
            "privacy_level": "SELF_ONLY",
            "disable_comment": False
        },
        "source_info": {
            "source": "PULL_FROM_URL",
            "photo_cover_index": 0,
            "photo_images": [image_url]
        },
        "post_mode": "DIRECT_POST",
        "media_type": "PHOTO"
    }
    r = requests.post(tt_url, headers=headers, json=payload, timeout=20)
    return {"tiktok": r.json()}
def broadcast_latest_sculpture():
    if not os.path.exists(PRODUCTS_CSV):
        print("products.csv not found.")
        return
    with open(PRODUCTS_CSV, mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return
    latest = rows[-1]
    img_url = STORE_URL + latest["Image_Path"]
    caption = (
        f"New Arrival from our Riara Ridge Workshop: {latest['Title']} ({latest['SKU']})!\n\n"
        f"{latest['Description']}\n\n"
        f"Price: KES {latest['Price_KES']} (International: USD {latest['Price_USD']}) — Free delivery across Kenya.\n"
        f"Order via M-Pesa / WhatsApp (+254 708 285 554) or PayPal here: {STORE_URL}"
    )
    print(f"Broadcasting {latest['SKU']} - {latest['Title']}...")
    print("Meta Result:", post_to_facebook_and_instagram(caption, img_url))
    print("LinkedIn Result:", post_to_linkedin(caption, STORE_URL))
    print("TikTok Result:", post_to_tiktok(caption, img_url))

    leads = fetch_and_score_youtube_comments()
    if leads:
        file_exists = os.path.exists(LEADS_OUT)
        with open(LEADS_OUT, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["timestamp", "platform", "author", "comment", "intent_tanh", "urgency_sech2", "tier"])
            if not file_exists:
                w.writeheader()
            w.writerows(leads)
        print(f"Saved {len(leads)} high-intent social leads to {LEADS_OUT}!")

if __name__ == "__main__":
    broadcast_latest_sculpture()



