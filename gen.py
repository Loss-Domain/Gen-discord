"""Gen cog - /gen and /gencld (per-category cooldown)"""
from __future__ import annotations

import re
import time as time_mod
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import quakepro
import storage
from quakepro import cat_autocomplete, item_autocomplete

DEFAULT_COOLDOWN = 240        # 4 minutes when admin gives no time
MAX_COOLDOWN = 7 * 86400      # 7 days


def parse_time(text: str) -> int | None:
    """'30s' '5m' '2h' (also '1h30m'); plain number = seconds; '0'/'off' = no cooldown. Invalid -> None."""
    t = (text or "").strip().lower().replace(" ", "")
    if t in ("0", "off", "none", "remove", "disable"):
        return 0
    if t.isdigit():
        return min(int(t), MAX_COOLDOWN)
    parts = re.findall(r"(\d+)([smh])", t)
    if not parts or "".join(f"{n}{u}" for n, u in parts) != t:
        return None
    mult = {"s": 1, "m": 60, "h": 3600}
    return min(sum(int(n) * mult[u] for n, u in parts), MAX_COOLDOWN)


def fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return " ".join(p for p in (f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s" if s or not (h or m) else "") if p)


class Gen(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # (guild_id, category_slug, user_id) -> last gen timestamp (resets on bot restart)
        self._last: dict[tuple[int, str, int], float] = {}

    async def _cat_ac(self, interaction: discord.Interaction, current: str):
        return await cat_autocomplete(interaction, current)

    async def _item_ac(self, interaction: discord.Interaction, current: str):
        return await item_autocomplete(interaction, current)

    # ---------- /gen ----------
    @commands.hybrid_command(name="gen", description="Generate an item from stock (sent to your DMs)")
    @app_commands.describe(category="Category to generate from", item="Item name")
    @commands.guild_only()
    async def gen(self, ctx: commands.Context, category: str, *, item: str):
        await ctx.defer(ephemeral=True)
        gid, user = ctx.guild.id, ctx.author

        cat = storage.get_category(gid, category)
        if not cat:
            return await ctx.send(embed=quakepro.error(
                f"Category `{category}` not found. Use `/stock` to see what's available."), ephemeral=True)

        # channel restriction (/setcatchl)
        if cat.get("channel_id") and ctx.channel.id != cat["channel_id"]:
            return await ctx.send(embed=quakepro.error(
                f"**{cat['name']}** can only be generated in <#{cat['channel_id']}>."), ephemeral=True)

        bypassed = storage.is_bypassed(gid, user.id)   # /gen-bypass: skips role + cooldown

        # role restriction (/setcatrole)
        role_id = cat.get("role_id")
        if role_id and not bypassed and not any(r.id == role_id for r in user.roles):
            return await ctx.send(embed=quakepro.error(
                f"You need the <@&{role_id}> role to generate from **{cat['name']}**."), ephemeral=True)

        it = storage.get_item(gid, cat["slug"], item)
        if not it:
            return await ctx.send(embed=quakepro.error(
                f"Item `{item}` not found in **{cat['name']}**."), ephemeral=True)

        # category cooldown (/gencld)
        key = (gid, cat["slug"], user.id)
        now = time_mod.time()
        cooldown = cat.get("cooldown") or 0
        if cooldown and not bypassed:
            wait = cooldown - (now - self._last.get(key, 0))
            if wait > 0:
                return await ctx.send(embed=quakepro.warn(
                    f"You already generated from **{cat['name']}**. Try again in **{fmt_dur(wait)}**.",
                    "Cooldown"), ephemeral=True)

        line = storage.pop_stock(gid, cat["slug"], it["slug"])
        if line is None:
            return await ctx.send(embed=quakepro.error(
                f"**{it['name']}** is out of stock right now."), ephemeral=True)

        dm = quakepro.make("🍊 Generated Successfully", f"here:||{line}||")
        dm.add_field(name="Category", value=cat["name"])
        dm.add_field(name="Item", value=it["name"])
        dm.add_field(name="Server", value=ctx.guild.name)
        try:
            await user.send(embed=dm)
        except (discord.Forbidden, discord.HTTPException):
            storage.push_front(gid, cat["slug"], it["slug"], line)  # give it back, no cooldown
            return await ctx.send(embed=quakepro.error(
                "I couldn't DM you. Enable DMs from server members and try again."), ephemeral=True)

        self._last[key] = now
        left = storage.stock_count(gid, cat["slug"], it["slug"])
        await ctx.send(embed=quakepro.success(
            f"**{it['name']}** from **{cat['name']}** was sent to your DMs! 📬", "Generated"), ephemeral=True)

        log = quakepro.make("📦 Generation Log")
        log.add_field(name="User", value=f"{user.mention} (`{user.id}`)")
        log.add_field(name="Category", value=cat["name"])
        log.add_field(name="Item", value=it["name"])
        log.add_field(name="Channel", value=ctx.channel.mention)
        log.add_field(name="Stock Left", value=str(left))
        log.set_thumbnail(url=user.display_avatar.url)
        await quakepro.send_log(ctx.guild, storage.get_config(gid)["genlog_channel"], log)

    # ---------- /gencld ----------
    @commands.hybrid_command(name="gencld", description="Set the gen cooldown for a category (default 4m)")
    @app_commands.describe(category="Category name",
                           time="s = seconds, m = minutes, h = hours (e.g. 30s, 5m, 2h). Empty = 4m, 0 = remove")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def gencld(self, ctx: commands.Context, category: str, time: Optional[str] = None):
        cat = storage.get_category(ctx.guild.id, category)
        if not cat:
            return await ctx.send(embed=quakepro.error(f"Category `{category}` not found."), ephemeral=True)

        seconds = DEFAULT_COOLDOWN if time is None else parse_time(time)
        if seconds is None:
            return await ctx.send(embed=quakepro.error(
                "Invalid time. Use `s` seconds, `m` minutes, `h` hours — e.g. `30s`, `5m`, `2h`, `1h30m`. "
                "`0` removes the cooldown."), ephemeral=True)

        storage.update_category(ctx.guild.id, cat["slug"], cooldown=seconds)
        if seconds == 0:
            msg = f"Cooldown removed from **{cat['name']}**."
        else:
            note = " *(default)*" if time is None else ""
            msg = (f"Users can now generate from **{cat['name']}** once every **{fmt_dur(seconds)}**{note}.\n"
                   "Users added with `/gen-bypass` skip this cooldown.")
        await ctx.send(embed=quakepro.success(msg, "Gen Cooldown"), ephemeral=True)

    gen.autocomplete("category")(_cat_ac)
    gen.autocomplete("item")(_item_ac)
    gencld.autocomplete("category")(_cat_ac)


async def setup(bot: commands.Bot):
    await bot.add_cog(Gen(bot))
