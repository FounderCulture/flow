#!/usr/bin/env zsh
pip install -r requirements.txt
export SLACK_APP_TOKEN=xapp-1-A04PSPS3TFC-4821467904785-5ee05b0d64f86993d8930ceef878ae48ba86e632f88f97e61a8bc656595dc190
export SLACK_BOT_TOKEN=xoxb-4553595257223-4832516715632-tMP60RAq6b2Q7oH8cNwnfs37
export NOTION_API_KEY=secret_placeholder
python3 slack/app.py