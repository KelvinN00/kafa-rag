# KolScan Tracked Wallets

The bot tracks a short list of ten wallets. Each wallet has a display name such as Trader Alpha or Trader Bravo, a wallet address, and a link to the trader's public profile. Names are labels only and do not identify real people.

Everyday trades appear as a green embed with the trader name, the token, the amount traded and a link to the transaction. These alerts never ping anyone, so a busy channel stays quiet. Very small trades can be hidden with the minimum amount setting, which is set to half a SOL in the sample configuration.

To add a wallet, add one line to the wallet list in monitor.js and restart the bot.
