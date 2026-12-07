# Creating a Discord Bot

Create an application in the Discord developer portal, add a bot user and copy its token into your .env file. Never commit the token.

Under the bot settings, enable only the intents the bot needs. A bot that only posts messages needs none of the privileged intents. Generate an invite link with the bot scope and the permissions to send messages and embed links, open it and pick your server.

Use a private test channel while developing, so mistakes never reach a public channel. Regenerate the token straight away if it is ever pasted somewhere public.
