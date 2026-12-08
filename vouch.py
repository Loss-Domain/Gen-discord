"""Vouch cog - /vouch-setup, /vouch, /vouch-leaderboard"""
from __future__ import annotations

import re
import time
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

import quakepro
import storage

DEFAULT_COOLDOWN = 24 * 3600   # used until an admin runs /vouchcld
ENABLE_DEFAULT = 120           # /vouchcld enable with no time -> 2 minutes
MAX_COOLDOWN = 30 * 86400      # 30 days


def parse_time(text: str) -> int | None:
    """'30s' '2m' '1h' '1d' (also '1h30m'); plain number = seconds. Invalid -> None."""
    t = (text or "").strip().lower().replace(" ", "")
    if t.isdigit():
        return min(int(t), MAX_COOLDOWN) or None
    parts = re.findall(r"(\d+)([smhd])", t)
    if not parts or "".join(f"{n}{u}" for n, u in parts) != t:
        return None
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    total = sum(int(n) * mult[u] for n, u in parts)
    return min(total, MAX_COOLDOWN) or None


def fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, sc = divmod(r, 60)
    out = [f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m" if m else "", f"{sc}s" if sc or not (d or h or m) else ""]
    return " ".join(x for x in out if x)


def get_cooldown(gid: int) -> int:
    """Seconds between vouches for the same user. 0 = disabled."""
    v = storage.get_config(gid).get("vouch_cooldown")
    if not v:
        return DEFAULT_COOLDOWN
    return v["seconds"] if v.get("enabled", True) else 0


class Vouch(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(name="vouch-setup", description="Set the channel where vouches are posted")
    @app_commands.describe(channel="Vouch channel")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def vouch_setup(self, ctx: commands.Context, channel: discord.TextChannel):
        storage.set_config(ctx.guild.id, vouch_channel=channel.id)
        await ctx.send(embed=quakepro.success(f"Vouches will be posted in {channel.mention}."), ephemeral=True)

    @commands.hybrid_command(name="vouchcld", description="Set the cooldown for vouching the same user again")
    @app_commands.describe(status="enable or disable the cooldown",
                           time="s = seconds, m = minutes, h = hours, d = days (e.g. 2m, 1h, 1d). Empty = 2m")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def vouchcld(self, ctx: commands.Context, status: Literal["enable", "disable"], time: Optional[str] = None):
        gid = ctx.guild.id
        if status == "disable":
            old = storage.get_config(gid).get("vouch_cooldown") or {"seconds": DEFAULT_COOLDOWN}
            storage.set_config(gid, vouch_cooldown={"enabled": False, "seconds": old["seconds"]})
            return await ctx.send(embed=quakepro.success(
                "Vouch cooldown **disabled**. Users can vouch the same person again anytime.", "Vouch Cooldown"),
                ephemeral=True)

        seconds = ENABLE_DEFAULT if time is None else parse_time(time)
        if seconds is None:
            return await ctx.send(embed=quakepro.error(
                "Invalid time. Use `s` seconds, `m` minutes, `h` hours, `d` days — e.g. `30s`, `2m`, `1h`, `1d`, `1h30m`."),
                ephemeral=True)
        storage.set_config(gid, vouch_cooldown={"enabled": True, "seconds": seconds})
        note = " *(default)*" if time is None else ""
        await ctx.send(embed=quakepro.success(
            f"Vouch cooldown **enabled**: a user can vouch the same person again after **{fmt_dur(seconds)}**{note}.",
            "Vouch Cooldown"), ephemeral=True)

    @commands.hybrid_command(name="vouch", description="Vouch for a user")
    @app_commands.describe(user="User to vouch for", rating="1-5 stars (default 5)", reason="Reason for the vouch (optional)")
    @commands.guild_only()
    async def vouch(self, ctx: commands.Context, user: discord.Member,
                    rating: commands.Range[int, 1, 5] = 5, *, reason: Optional[str] = None):
        if user.id == ctx.author.id:
            return await ctx.send(embed=quakepro.error("You can't vouch for yourself."), ephemeral=True)
        if user.bot:
            return await ctx.send(embed=quakepro.error("You can't vouch for bots."), ephemeral=True)
        cd = get_cooldown(ctx.guild.id)
        if cd:
            left = cd - (time.time() - storage.last_vouch_ts(ctx.guild.id, ctx.author.id, user.id))
            if left > 0:
                return await ctx.send(embed=quakepro.warn(
                    f"You already vouched {user.mention} recently. Try again in **{fmt_dur(left)}**.",
                    "Vouch Cooldown"), ephemeral=True)

        storage.add_vouch(ctx.guild.id, ctx.author.id, user.id, rating, reason[:300] if reason else None)

        e = quakepro.make("🍊 New Vouch!")
        e.description = f"{ctx.author.mention} vouched for {user.mention}"
        e.add_field(name="Rating", value="⭐" * rating + f" ({rating}/5)", inline=False)
        if reason:
            e.add_field(name="Reason", value=reason[:300], inline=False)
        e.set_thumbnail(url=user.display_avatar.url)

        ch_id = storage.get_config(ctx.guild.id)["vouch_channel"]
        ch = ctx.guild.get_channel(ch_id) if ch_id else None
        try:
            await (ch or ctx.channel).send(embed=e)
        except (discord.Forbidden, discord.HTTPException):
            return await ctx.send(embed=quakepro.error("I can't post in the vouch channel."), ephemeral=True)
        await ctx.send(embed=quakepro.success(f"Your vouch for {user.mention} was submitted!"), ephemeral=True)

    @commands.hybrid_command(name="vouch-leaderboard", description="Top 10 most vouched users")
    @commands.guild_only()
    async def vouch_leaderboard(self, ctx: commands.Context):
        rows = storage.leaderboard(ctx.guild.id, 10)
        if not rows:
            return await ctx.send(embed=quakepro.info("No vouches yet."))
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = [f"{medals.get(i, f'`#{i}`')} <@{r['user_id']}> — **{r['count']}** vouches • ⭐ {r['avg']:.1f}"
                 for i, r in enumerate(rows, 1)]
        await ctx.send(embed=quakepro.make("🏆 Vouch Leaderboard", "\n".join(lines)))


async def setup(bot: commands.Bot):
    await bot.add_cog(Vouch(bot))