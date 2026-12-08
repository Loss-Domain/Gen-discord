"""IH8 GEN - entry point."""
import asyncio
import logging
import time
from pathlib import Path

import discord
from discord.ext import commands

import config
from Monitor import setup_logging

log = logging.getLogger("orange.main")


class IH8GEN(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True          # needed for vanity + role checks
        intents.presences = True        # needed for custom status (vanity)
        intents.message_content = True  # needed for prefix commands
        super().__init__(
            command_prefix=commands.when_mentioned_or(config.PREFIX),
            intents=intents,
            help_command=None,
            owner_ids=set(config.OWNER_IDS),
            case_insensitive=True,
        )
        self.start_time = time.time()

    async def setup_hook(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        await self.load_extension("Monitor")
        for f in sorted(Path(__file__).parent.joinpath("cogs").glob("*.py")):
            if f.name.startswith("_"):
                continue
            try:
                await self.load_extension(f"cogs.{f.stem}")
                log.info("Loaded cog: %s", f.stem)
            except Exception:
                log.exception("Failed to load cog: %s", f.stem)
        if config.SYNC_ON_START:
            synced = await self.tree.sync()
            log.info("Synced %d slash commands", len(synced))


async def main():
    setup_logging()
    if config.TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise SystemExit("Set your bot token in config.py (or DISCORD_TOKEN env var).")
    async with IH8GEN() as bot:
        await bot.start(config.TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
