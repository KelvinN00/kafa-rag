# Raspberry Pi Stack

## Hardware
The always-on home server is a Raspberry Pi 5 with 16 GB of RAM, an aluminum M.2 NVMe case and a 128 GB microSD card. It orchestrates agents through APIs and does not run large models locally.

## Services
- OpenClaw runs the Kafa Discord agent. Its gateway listens on localhost port 18789 under a systemd service.
- Keymaster is a small proxy that rotates API keys and routes model requests. The key service runs on port 8787 with systemd autostart, and the proxy server runs on port 8789 and is started manually.
- A Telegram bot is a second chat interface to the agent and is started manually.
- The career-ops dashboard is a Node.js and Express app on port 3002. It filters job listings, triggers scans and has a tab that proxies to Kafa.

## Pi-hole
Pi-hole blocks ads and trackers for the whole home network. It uses Cloudflare DNS with DNSSEC and combines the StevenBlack and oisd.nl blocklists with extra TikTok-specific lists and regex patterns. A cron job updates the blocklists every Sunday at 3 am.

A past attempt to let Pi-hole take over DHCP caused a network outage. The fix was a static IP for the Pi and returning DHCP to the router.
