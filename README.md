# gmail-label-and-summary-agent

AI agent that manages my Gmail inbox. Python version using the Gmail API and Claude.

## What it does
- Reads recent inbox email and sorts it into five labels: School, Jobs, Banking, Security and Shopping
- Writes a short daily summary (needs a reply, deadlines, security alerts, junk candidates) and saves it as a Gmail draft addressed to me
- Lists junk candidates but never touches them

## Safety rules
- It can never send, reply, forward, trash, delete or unsubscribe. The code has no path for any of these
- The only changes it makes to my inbox are adding labels and saving one draft to myself

## Files
- `email_agent.py`: the agent
- `get_token.py`: one-time Google sign-in helper
- `requirements.txt`: Python packages needed

## Setup
The steps are in the comments at the top of `email_agent.py`. Credentials and tokens are never stored in this repo.
