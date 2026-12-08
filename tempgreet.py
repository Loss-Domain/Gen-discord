"""TempGreet cog - greets new members in up to 4 channels, then auto-deletes the message."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import quakepro
import storage

log = logging.getLogger("orange.tempgreet")

DEFAULT_MSG = "{mention} Welcome To {server_name}"
DEFAULT_DELETE = 5          # seconds
MAX_DELETE = 3600           # 1 hour cap

VARIABLES = {
    "{mention}": "Mentions the user who joined",
    "{user}": "Username of the user",
    "{user_id}": "ID of the user",
    "{server_name}": "Name of the server",
    "{server_id}": "ID of the server",
    "{member_count}": "Total members in the server",
}


def parse_duration(text: str) -> int | None:
    """'5s' / '10' / '2m' -> seconds. '0', 'off', 'none' -> 0 (never delete). Invalid -> None."""
    t = (text or "").strip().lower()
    if t in ("0", "off", "none", "no", "never"):
        return 0
    m = re.fullmatch(r"(\d+)\s*(s|sec|m|min)?", t)
    if not m:
        return None
    n = int(m.group(1)) * (60 if m.group(2) in ("m", "min") else 1)
    return min(n, MAX_DELETE)


def render(template: str, member: discord.Member) -> str:
    g = member.guild
    values = {
        "{mention}": member.mention,
        "{user}": member.name,
        "{user_id}": str(member.id),
        "{server_name}": g.name,
        "{server_id}": str(g.id),
        "{member_count}": str(g.member_count or len(g.members)),
    }
    for k, v in values.items():
        template = template.replace(k, v)
    return template


def get_greet(gid: int) -> dict:
    g = storage.get_config(gid).get("greet") or {}
    return {"enabled": g.get("enabled", False), "channels": g.get("channels", []),
            "auto_delete": g.get("auto_delete", DEFAULT_DELETE), "message": g.get("message", DEFAULT_MSG)}


def fmt_delete(sec: int) -> str:
    return "Never" if sec == 0 else (f"{sec // 60}m" if sec % 60 == 0 and sec >= 60 else f"{sec}s")


class TempGreet(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _greet_member(self, member: discord.Member, cfg: dict) -> tuple[int, list[str]]:
        """Send the greeting to every configured channel. Returns (sent_count, failed_channel_mentions)."""
        text = render(cfg["message"], member)
        sent, failed = 0, []
        for cid in cfg["channels"]:
            ch = member.guild.get_channel(cid)
            if not isinstance(ch, discord.abc.Messageable):
                failed.append(f"<#{cid}>")
                continue
            try:
                await ch.send(text, delete_after=cfg["auto_delete"] or None,
                              allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False))
                sent += 1
            except (discord.Forbidden, discord.HTTPException):
                failed.append(f"<#{cid}>")
        return sent, failed

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        cfg = get_greet(member.guild.id)
        if cfg["enabled"] and cfg["channels"]:
            await self._greet_member(member, cfg)

    # ---------- commands ----------
    @commands.hybrid_group(name="greet", description="Temporary welcome messages", invoke_without_command=True,
                           fallback="status")
    @commands.guild_only()
    async def greet(self, ctx: commands.Context):
        cfg = get_greet(ctx.guild.id)
        e = quakepro.make("👋 TempGreet")
        e.add_field(name="Status", value="🟢 Enabled" if cfg["enabled"] else "🔴 Disabled")
        e.add_field(name="Auto Delete", value=fmt_delete(cfg["auto_delete"]))
        e.add_field(name="Channels", value=" ".join(f"<#{c}>" for c in cfg["channels"]) or "None", inline=False)
        e.add_field(name="Message", value=f"```{cfg['message'][:500]}```", inline=False)
        e.set_footer(text="/greet enable • /greet disable • /greet test • /variables")
        await ctx.send(embed=e)

    @greet.command(name="enable", description="Enable greet in up to 4 channels")
    @app_commands.describe(
        channel1="First greet channel", channel2="Second channel (optional)",
        channel3="Third channel (optional)", channel4="Fourth channel (optional)",
        auto_delete="Delete the greeting after e.g. 5s, 30s, 2m (0 = never). Default 5s",
        greetmsg="Message. Default: {mention} Welcome To {server_name} — see /variables")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def greet_enable(self, ctx: commands.Context,
                           channel1: discord.TextChannel,
                           channel2: Optional[discord.TextChannel] = None,
                           channel3: Optional[discord.TextChannel] = None,
                           channel4: Optional[discord.TextChannel] = None,
                           auto_delete: str = "5s", *, greetmsg: str = DEFAULT_MSG):
        seconds = parse_duration(auto_delete)
        if seconds is None:
            return await ctx.send(embed=quakepro.error(
                "Invalid `auto_delete`. Use values like `5s`, `30s`, `2m` or `0` for never."), ephemeral=True)

        channels: list[discord.TextChannel] = []
        for c in (channel1, channel2, channel3, channel4):
            if c and c not in channels:
                channels.append(c)

        me = ctx.guild.me
        no_perm = [c.mention for c in channels if not c.permissions_for(me).send_messages]

        storage.set_config(ctx.guild.id, greet={
            "enabled": True, "channels": [c.id for c in channels],
            "auto_delete": seconds, "message": greetmsg[:1000]})

        e = quakepro.success("Greeting is now **enabled**.", "TempGreet Enabled")
        e.add_field(name="Channels", value=" ".join(c.mention for c in channels), inline=False)
        e.add_field(name="Auto Delete", value=fmt_delete(seconds))
        e.add_field(name="Message", value=f"```{greetmsg[:500]}```", inline=False)
        if no_perm:
            e.add_field(name="⚠️ Missing permission", value="I can't send messages in: " + " ".join(no_perm), inline=False)
        await ctx.send(embed=e, ephemeral=True)

    @greet.command(name="disable", description="Disable the greet system")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def greet_disable(self, ctx: commands.Context):
        cfg = get_greet(ctx.guild.id)
        if not cfg["enabled"]:
            return await ctx.send(embed=quakepro.warn("Greet is already disabled."), ephemeral=True)
        storage.set_config(ctx.guild.id, greet={**cfg, "enabled": False})
        await ctx.send(embed=quakepro.success("Greeting is now **disabled**.", "TempGreet Disabled"), ephemeral=True)

    @greet.command(name="test", description="Send a test greeting for yourself")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def greet_test(self, ctx: commands.Context):
        cfg = get_greet(ctx.guild.id)
        if not cfg["channels"]:
            return await ctx.send(embed=quakepro.error("Greet isn't set up. Use `/greet enable` first."), ephemeral=True)
        await ctx.defer(ephemeral=True)
        sent, failed = await self._greet_member(ctx.author, cfg)
        desc = f"Sent to **{sent}** channel(s). Auto delete: **{fmt_delete(cfg['auto_delete'])}**."
        if not cfg["enabled"]:
            desc += "\n⚠️ Greet is currently **disabled**, so new members won't be greeted."
        if failed:
            desc += "\n❌ Couldn't send in: " + " ".join(failed)
        await ctx.send(embed=quakepro.success(desc, "Test Sent") if sent else quakepro.error(desc), ephemeral=True)

    @commands.hybrid_command(name="variables", description="Show variables usable in greet messages")
    async def variables(self, ctx: commands.Context):
        lines = [f"`{k}` — {v}" for k, v in VARIABLES.items()]
        e = quakepro.make("📝 Greet Variables", "\n".join(lines))
        e.add_field(name="Default message", value=f"```{DEFAULT_MSG}```", inline=False)
        e.add_field(name="Example", value="```{mention} Welcome To {server_name}! You are member #{member_count}```", inline=False)
        await ctx.send(embed=e)


async def setup(bot: commands.Bot):
    await bot.add_cog(TempGreet(bot))