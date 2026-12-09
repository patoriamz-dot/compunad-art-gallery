import os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://" + "www.googleapis." + "com/auth/photoslibrary.readonly",
    "https://" + "www.googleapis." + "com/auth/spreadsheets"
]

if not os.path.exists("credentials.json"):
    print("ERROR: Download your Desktop OAuth 'credentials.json' from Google Cloud Console into this folder first!")
else:
    flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
    creds = flow.run_local_server(port=0)
    with open("google_token.json", "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    print("SUCCESS! Saved google_token.json. Copy its contents into GitHub Secret: GOOGLE_TOKEN_JSON")
