# KolScan Trade Alert Bot

The KolScan trade alert bot watches a list of tracked Solana wallets and posts every trade to a Discord channel as an embed.

## Data source
Trades arrive through Supabase realtime. The bot subscribes to the trades table and reacts to each new row as it is inserted.

## Requirements
The bot needs Node 22 or newer, because the Supabase realtime client depends on features missing from older versions. If an older Node comes first on the PATH, run the bot with the full path to the newer binary.

## Whale alerts
A whale alert is a distinct alert for large trades. A trade at or above the whale threshold is posted with a purple embed, a whale emoji, WHALE in the title, and an @here ping. Normal trades keep their usual look and send no ping.

The threshold is set with the WHALE_SOL_ALERT environment variable. The default is 5 SOL when the variable is not set. A separate minimum-SOL setting hides very small trades.

## Configuration
Settings live in a .env file that is never committed: the Discord bot token, the channel ID, the Supabase URL and key, WHALE_SOL_ALERT and the minimum-SOL setting.
