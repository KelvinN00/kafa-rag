# KolScan Troubleshooting

If the bot stays silent, work through these checks in order.

1. Confirm the process is running and the log shows the startup line.
2. Check that the Discord channel ID in the .env file matches the channel you are watching.
3. Make sure the bot was invited with permission to send messages and embed links in that channel.
4. If the log shows connection errors, check your network and the database credentials.
5. If alerts arrive late, look for rate limit warnings. The bot waits and retries, so a burst of trades can arrive a few seconds apart.

Restarting the bot is safe at any time. It does not replay old trades.
