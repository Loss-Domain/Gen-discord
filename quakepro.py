"""quakepro - quick embed builders + shared helpers for Orange Gen."""
from __future__ import annotations

import discord
from discord import app_commands

import storage
from config import EMBED_COLOR, FOOTER_TEXT

GREEN, RED, YELLOW = 0x2ECC71, 0xE74C3C, 0xF1C40F


def make(title: str | None = None, description: str | None = None,
         color: int = EMBED_COLOR, footer: bool = True) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=color,
                      timestamp=discord.utils.utcnow())
    if footer:
        e.set_footer(text=FOOTER_TEXT)
    return e


def success(desc: str, title: str = "Success") -> discord.Embed:
    return make(f"✅ {title}", desc, GREEN)


def error(desc: str, title: str = "Error") -> discord.Embed:
    return make(f"❌ {title}", desc, RED)


def warn(desc: str, title: str = "Warning") -> discord.Embed:
    return make(f"⚠️ {title}", desc, YELLOW)


def info(desc: str, title: str = "Info") -> discord.Embed:
    return make(f"🍊 {title}", desc)


def fmt_uptime(seconds: float) -> str:
    seconds = int(seconds)
    d, r = divmod(seconds, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    parts = [f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s"]
    return " ".join(p for p in parts if p)


async def send_log(guild: discord.Guild, channel_id: int | None, embed: discord.Embed):
    """Send an embed to a configured log channel; silently ignore failures."""
    if not channel_id:
        return
    ch = guild.get_channel(channel_id)
    if ch is None:
        return
    try:
        await ch.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        pass


# ---------- autocomplete helpers ----------
async def cat_autocomplete(interaction: discord.Interaction, current: str):
    if not interaction.guild:
        return []
    cur = current.lower()
    return [
        app_commands.Choice(name=c["name"][:100], value=c["name"][:100])
        for c in storage.list_categories(interaction.guild.id)
        if cur in c["name"].lower()
    ][:25]


async def item_autocomplete(interaction: discord.Interaction, current: str):
    if not interaction.guild:
        return []
    cat = storage.get_category(interaction.guild.id, str(getattr(interaction.namespace, "category", "") or ""))
    if not cat:
        return []
    cur = current.lower()
    return [
        app_commands.Choice(name=i["name"][:100], value=i["name"][:100])
        for i in storage.list_items(interaction.guild.id, cat["slug"])
        if cur in i["name"].lower()
    ][:25]
