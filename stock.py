"""Stock cog - /stock with category select menu."""
from __future__ import annotations

import discord
from discord.ext import commands

import quakepro
import storage


def overview_embed(guild: discord.Guild) -> discord.Embed:
    cats = storage.list_categories(guild.id)
    e = quakepro.make(f"📦 Stock — {guild.name}")
    if not cats:
        e.description = "No categories yet. Admins can use `/add-cat`."
        return e
    lines = []
    for c in cats[:40]:
        items = storage.list_items(guild.id, c["slug"])
        total = sum(storage.stock_count(guild.id, c["slug"], i["slug"]) for i in items)
        lines.append(f"{'🟢' if total else '🔴'} **{c['name']}** — `{total}` in stock • {len(items)} items")
    e.description = "\n".join(lines) + "\n\n*Pick a category below to see its items.*"
    return e


def category_embed(guild: discord.Guild, cat_slug: str) -> discord.Embed:
    cat = storage.get_category(guild.id, cat_slug)
    if not cat:
        return quakepro.error("Category no longer exists.")
    e = quakepro.make(f"📂 {cat['name']}")
    items = storage.list_items(guild.id, cat_slug)
    lines = []
    for i in items[:40]:
        n = storage.stock_count(guild.id, cat_slug, i["slug"])
        lines.append(f"🟢 **{i['name']}** — `{n}` in stock" if n else f"🔴 **{i['name']}** — out of stock")
    e.description = "\n".join(lines) or "No items in this category yet."
    if cat.get("channel_id"):
        e.add_field(name="Channel", value=f"<#{cat['channel_id']}>")
    if cat.get("role_id"):
        e.add_field(name="Required Role", value=f"<@&{cat['role_id']}>")
    return e


class StockSelect(discord.ui.Select):
    def __init__(self, guild: discord.Guild):
        cats = storage.list_categories(guild.id)[:25]
        options = [discord.SelectOption(label=c["name"][:100], value=c["slug"], emoji="📂") for c in cats]
        super().__init__(placeholder="Select a category...", options=options)
        self.guild_ref = guild

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=category_embed(self.guild_ref, self.values[0]), view=self.view)


class StockView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.add_item(StockSelect(guild))


class Stock(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(name="stock", description="View stock for all categories")
    @commands.guild_only()
    async def stock(self, ctx: commands.Context):
        view = StockView(ctx.guild) if storage.list_categories(ctx.guild.id) else None
        await ctx.send(embed=overview_embed(ctx.guild), view=view)


async def setup(bot: commands.Bot):
    await bot.add_cog(Stock(bot))
