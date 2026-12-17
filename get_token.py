"""Run this ONCE on your computer. It opens a browser, you approve Gmail access,
and it prints a block of text. That text becomes the GOOGLE_TOKEN_JSON secret."""
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
creds = flow.run_local_server(port=0)
print("\n=== COPY EVERYTHING BETWEEN THE LINES ===")
print(creds.to_json())
print("=== END ===")
