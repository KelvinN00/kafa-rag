#!/usr/bin/env python3
"""Standalone Discord front end for Kafa.

Ask a question in any channel the bot can read:
    !ask what does the whale alert look like?
or mention the bot:
    @Kafa what does the whale alert look like?

Setup:
    pip install discord.py
    export DISCORD_TOKEN=...        # never commit the token
    python3 discord_bot.py

In the Discord developer portal, enable "Message Content Intent" for the bot.
"""
import asyncio
import logging
import os
import sys

log = logging.getLogger("discord_bot")
PREFIX = "!ask"
DISCORD_LIMIT = 2000


def format_discord(result):
    """Turn the dict returned by query.ask() into a Discord message string."""
    text = result["answer"].strip()
    if result.get("sources"):
        names = ", ".join("`%s`" % s["source"] for s in result["sources"][:3])
        text += "\n\n**Sources:** " + names
    if not result.get("grounded"):
        text += "\n\n_No matching notes found, so this answer is from general knowledge._"
    return text


def split_message(text, limit=DISCORD_LIMIT):
    """Split text into pieces no longer than Discord's message limit, preferring line breaks."""
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def extract_question(content, bot_id=None):
    """Return the question from a message, or None if the message isn't for the bot."""
    content = content.strip()
    if content.lower().startswith(PREFIX):
        question = content[len(PREFIX):].strip()
    elif bot_id and (content.startswith("<@%s>" % bot_id) or content.startswith("<@!%s>" % bot_id)):
        question = content.split(">", 1)[1].strip()
    else:
        return None
    return question or None


def main():
    token = os.environ.get("DISCORD_TOKEN", "")
    if not token:
        log.error("DISCORD_TOKEN is not set.")
        sys.exit(1)
    try:
        import discord
    except ImportError:
        log.error("Missing: discord.py. Install: pip install discord.py")
        sys.exit(1)
    from query import ask

    intents = discord.Intents.default()
    intents.message_content = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        log.info("Logged in as %s", client.user)

    @client.event
    async def on_message(message):
        if message.author.bot:
            return
        question = extract_question(message.content, client.user.id if client.user else None)
        if not question:
            return
        async with message.channel.typing():
            try:
                # ask() is blocking (embedding + API call), so run it off the event loop
                result = await asyncio.to_thread(ask, question)
                reply = format_discord(result)
            except Exception:
                log.exception("ask() failed")
                reply = "Sorry, I hit an error answering that. Check the bot log."
        for part in split_message(reply):
            await message.channel.send(part)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    client.run(token, log_handler=None)


if __name__ == "__main__":
    main()
