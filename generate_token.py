import os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://" + "www.googleapis." + "com/auth/drive.readonly",
    "https://" + "www.googleapis." + "com/auth/spreadsheets"
]

flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
creds = flow.run_local_server(port=0)
with open("google_token.json", "w", encoding="utf-8") as f:
    f.write(creds.to_json())
print("SUCCESS! Saved updated google_token.json!")
