"""Monitor - manages the bot: logging, status, error handling, owner tools."""
from __future__ import annotations

import logging
import logging.handlers
import time
import traceback

import discord
import psutil
from discord import app_commands
from discord.ext import commands, tasks

import config
import quakepro


def setup_logging():
    log_dir = config.BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    file = logging.handlers.RotatingFileHandler(log_dir / "bot.log", maxBytes=2_000_000,
                                                backupCount=3, encoding="utf-8")
    file.setFormatter(fmt)
    root.addHandler(console)
    root.addHandler(file)
    logging.getLogger("discord").setLevel(logging.WARNING)


log = logging.getLogger("orange.monitor")


class Monitor(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.process = psutil.Process()

    async def cog_load(self):
        self.status_loop.start()

    async def cog_unload(self):
        self.status_loop.cancel()

    # ---------- status ----------
    @tasks.loop(minutes=2)
    async def status_loop(self):
        n = self.bot.status_index = getattr(self.bot, "status_index", -1) + 1
        options = [
            f"{config.PREFIX}help | {len(self.bot.guilds)} servers",
            "/gen | Orange Gen 🍊",
            f"{sum(g.member_count or 0 for g in self.bot.guilds)} users",
        ]
        await self.bot.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching, name=options[n % len(options)]))

    @status_loop.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()

    # ---------- logging ----------
    async def _log_channel(self, embed: discord.Embed):
        if not config.LOG_CHANNEL_ID:
            return
        ch = self.bot.get_channel(config.LOG_CHANNEL_ID)
        if ch:
            try:
                await ch.send(embed=embed)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_ready(self):
        log.info("Logged in as %s (%s) | %d guilds", self.bot.user, self.bot.user.id, len(self.bot.guilds))

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        log.info("Joined guild %s (%s)", guild.name, guild.id)
        e = quakepro.success(f"**{guild.name}** (`{guild.id}`)\nMembers: {guild.member_count}", "Joined Server")
        await self._log_channel(e)

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        log.info("Left guild %s (%s)", guild.name, guild.id)
        e = quakepro.warn(f"**{guild.name}** (`{guild.id}`)", "Left Server")
        await self._log_channel(e)

    # ---------- errors ----------
    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: Exception):
        if isinstance(error, commands.CommandNotFound):
            return
        while isinstance(error, (commands.CommandInvokeError, commands.HybridCommandError,
                                 app_commands.CommandInvokeError)):
            error = error.original

        if isinstance(error, commands.MissingPermissions):
            msg = "You need **" + ", ".join(p.replace("_", " ").title() for p in error.missing_permissions) + "** permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I'm missing: **" + ", ".join(p.replace("_", " ").title() for p in error.missing_permissions) + "**."
        elif isinstance(error, commands.NotOwner):
            msg = "Only the bot owner can use this."
        elif isinstance(error, commands.NoPrivateMessage):
            msg = "This command only works in servers."
        elif isinstance(error, commands.MissingRequiredArgument):
            msg = f"Missing argument: `{error.param.name}`. Use `{config.PREFIX}help`."
        elif isinstance(error, (commands.BadArgument, commands.BadLiteralArgument, commands.RangeError)):
            msg = f"Invalid argument. {error}"
        elif isinstance(error, commands.CommandOnCooldown):
            msg = f"Slow down! Try again in **{error.retry_after:.1f}s**."
        elif isinstance(error, commands.CheckFailure):
            msg = "You can't use this command."
        else:
            log.error("Unhandled error in %s", ctx.command, exc_info=error)
            tb = "".join(traceback.format_exception(type(error), error, error.__traceback__))[-1500:]
            await self._log_channel(quakepro.error(f"Command: `{ctx.command}`\n```py\n{tb}```", "Unhandled Error"))
            msg = "Something went wrong. The error has been logged."
        try:
            await ctx.send(embed=quakepro.error(msg), ephemeral=True)
        except discord.HTTPException:
            pass

    # ---------- owner tools (prefix only) ----------
    @commands.command(name="monitor", hidden=True)
    @commands.is_owner()
    async def monitor(self, ctx: commands.Context):
        mem = self.process.memory_info().rss / 1024 / 1024
        e = quakepro.make("📡 Bot Monitor")
        e.add_field(name="Uptime", value=quakepro.fmt_uptime(time.time() - self.bot.start_time))
        e.add_field(name="Latency", value=f"{self.bot.latency * 1000:.0f} ms")
        e.add_field(name="Servers", value=str(len(self.bot.guilds)))
        e.add_field(name="Users", value=str(sum(g.member_count or 0 for g in self.bot.guilds)))
        e.add_field(name="CPU", value=f"{psutil.cpu_percent():.1f}%")
        e.add_field(name="RAM (bot)", value=f"{mem:.1f} MB")
        e.add_field(name="Cogs", value=", ".join(self.bot.cogs.keys()), inline=False)
        await ctx.send(embed=e)

    @commands.command(name="reload", hidden=True)
    @commands.is_owner()
    async def reload(self, ctx: commands.Context, cog: str = "all"):
        names = [e for e in list(self.bot.extensions)] if cog == "all" else [
            "Monitor" if cog.lower() == "monitor" else f"cogs.{cog}"]
        ok, bad = [], []
        for n in names:
            try:
                await self.bot.reload_extension(n)
                ok.append(n)
            except Exception as ex:
                bad.append(f"{n}: {ex}")
        await ctx.send(embed=quakepro.info(f"✅ Reloaded: {', '.join(ok) or 'none'}\n❌ Failed: {chr(10).join(bad) or 'none'}", "Reload"))

    @commands.command(name="sync", hidden=True)
    @commands.is_owner()
    async def sync(self, ctx: commands.Context):
        synced = await self.bot.tree.sync()
        await ctx.send(embed=quakepro.success(f"Synced **{len(synced)}** slash commands globally."))

    @commands.command(name="servers", hidden=True)
    @commands.is_owner()
    async def servers(self, ctx: commands.Context):
        lines = [f"**{g.name}** — `{g.id}` — {g.member_count}" for g in
                 sorted(self.bot.guilds, key=lambda g: g.member_count or 0, reverse=True)[:30]]
        await ctx.send(embed=quakepro.info("\n".join(lines) or "None", "Servers"))

    @commands.command(name="shutdown", hidden=True)
    @commands.is_owner()
    async def shutdown(self, ctx: commands.Context):
        await ctx.send(embed=quakepro.warn("Shutting down..."))
        await self.bot.close()


async def setup(bot: commands.Bot):
    await bot.add_cog(Monitor(bot))
