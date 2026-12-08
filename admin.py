"""Admin cog - setup commands, restock, gen-bypass."""
from __future__ import annotations

import asyncio
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

import quakepro
import storage
from quakepro import cat_autocomplete, item_autocomplete

ADMIN = commands.has_permissions(administrator=True)


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _cat_ac(self, interaction: discord.Interaction, current: str):
        return await cat_autocomplete(interaction, current)

    async def _item_ac(self, interaction: discord.Interaction, current: str):
        return await item_autocomplete(interaction, current)

    async def _need_cat(self, ctx: commands.Context, name: str):
        cat = storage.get_category(ctx.guild.id, name)
        if not cat:
            await ctx.send(embed=quakepro.error(f"Category `{name}` not found."), ephemeral=True)
        return cat

    # ---------- categories / items ----------
    @commands.hybrid_command(name="add-cat", description="Add a new category")
    @app_commands.describe(name="Category name")
    @ADMIN
    @commands.guild_only()
    async def add_cat(self, ctx: commands.Context, *, name: str):
        try:
            storage.add_category(ctx.guild.id, name)
        except storage.StorageError as e:
            return await ctx.send(embed=quakepro.error(str(e)), ephemeral=True)
        await ctx.send(embed=quakepro.success(f"Category **{name}** created."), ephemeral=True)

    @commands.hybrid_command(name="add-item", description="Add an item to a category")
    @app_commands.describe(category="Category name", item="Item name")
    @ADMIN
    @commands.guild_only()
    async def add_item(self, ctx: commands.Context, category: str, *, item: str):
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        try:
            storage.add_item(ctx.guild.id, cat["slug"], item)
        except storage.StorageError as e:
            return await ctx.send(embed=quakepro.error(str(e)), ephemeral=True)
        await ctx.send(embed=quakepro.success(f"Item **{item}** added to **{cat['name']}**."), ephemeral=True)

    @commands.hybrid_command(name="remove-cat", description="Delete a category and all its items")
    @app_commands.describe(category="Category name")
    @ADMIN
    @commands.guild_only()
    async def remove_cat(self, ctx: commands.Context, *, category: str):
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        storage.delete_category(ctx.guild.id, cat["slug"])
        await ctx.send(embed=quakepro.success(f"Category **{cat['name']}** deleted."), ephemeral=True)

    @commands.hybrid_command(name="remove-item", description="Delete an item from a category")
    @app_commands.describe(category="Category name", item="Item name")
    @ADMIN
    @commands.guild_only()
    async def remove_item(self, ctx: commands.Context, category: str, *, item: str):
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        it = storage.get_item(ctx.guild.id, cat["slug"], item)
        if not it:
            return await ctx.send(embed=quakepro.error(f"Item `{item}` not found."), ephemeral=True)
        storage.delete_item(ctx.guild.id, cat["slug"], it["slug"])
        await ctx.send(embed=quakepro.success(f"Item **{it['name']}** deleted."), ephemeral=True)

    # ---------- category channel / role ----------
    @commands.hybrid_command(name="setcatchl", description="Set the channel where a category can be generated")
    @app_commands.describe(category="Category name", channel="Channel (leave empty to remove restriction)")
    @ADMIN
    @commands.guild_only()
    async def setcatchl(self, ctx: commands.Context, category: str, channel: Optional[discord.TextChannel] = None):
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        storage.update_category(ctx.guild.id, cat["slug"], channel_id=channel.id if channel else None)
        msg = f"**{cat['name']}** can now only be generated in {channel.mention}." if channel \
            else f"Channel restriction removed from **{cat['name']}**."
        await ctx.send(embed=quakepro.success(msg), ephemeral=True)

    @commands.hybrid_command(name="setcatrole", description="Set the role required to generate from a category")
    @app_commands.describe(category="Category name", role="Required role (leave empty to remove)")
    @ADMIN
    @commands.guild_only()
    async def setcatrole(self, ctx: commands.Context, category: str, role: Optional[discord.Role] = None):
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        storage.update_category(ctx.guild.id, cat["slug"], role_id=role.id if role else None)
        msg = f"Users now need {role.mention} to generate from **{cat['name']}**." if role \
            else f"Role requirement removed from **{cat['name']}**."
        await ctx.send(embed=quakepro.success(msg), ephemeral=True)

    # ---------- gen-bypass ----------
    @commands.hybrid_command(name="gen-bypass", description="Let a user generate without the category role")
    @app_commands.describe(user="User to bypass", status="add or remove")
    @ADMIN
    @commands.guild_only()
    async def gen_bypass(self, ctx: commands.Context, user: discord.Member, status: Literal["add", "remove"]):
        changed = storage.set_bypass(ctx.guild.id, user.id, status == "add")
        if status == "add":
            msg = f"{user.mention} can now generate from role-locked categories without the role." if changed \
                else f"{user.mention} already has gen bypass."
        else:
            msg = f"Gen bypass removed from {user.mention}." if changed \
                else f"{user.mention} doesn't have gen bypass."
        await ctx.send(embed=quakepro.success(msg, "Gen Bypass") if changed else quakepro.warn(msg, "Gen Bypass"),
                       ephemeral=True)

    # ---------- log channels ----------
    @commands.hybrid_command(name="genlog", description="Set the channel for generation/restock logs")
    @app_commands.describe(channel="Log channel")
    @ADMIN
    @commands.guild_only()
    async def genlog(self, ctx: commands.Context, channel: discord.TextChannel):
        storage.set_config(ctx.guild.id, genlog_channel=channel.id)
        await ctx.send(embed=quakepro.success(f"Gen logs will be sent to {channel.mention}."), ephemeral=True)

    # ---------- restock ----------
    @commands.hybrid_command(name="restock", description="Restock an item by uploading a .txt file (via DM)")
    @app_commands.describe(category="Category name", item="Item name")
    @ADMIN
    @commands.guild_only()
    async def restock(self, ctx: commands.Context, category: str, *, item: str):
        await ctx.defer(ephemeral=True)
        cat = await self._need_cat(ctx, category)
        if not cat:
            return
        it = storage.get_item(ctx.guild.id, cat["slug"], item)
        if not it:
            return await ctx.send(embed=quakepro.error(f"Item `{item}` not found in **{cat['name']}**."), ephemeral=True)

        dm = await ctx.author.create_dm()
        prompt = quakepro.info(
            f"Restocking **{it['name']}** in **{cat['name']}** ({ctx.guild.name}).\n\n"
            "Upload a **.txt** file now — one entry per line:\n```\nmail:pass\nmail2:pass2\n```\n"
            "or one code per line. You have **3 minutes**.", "Restock")
        try:
            await dm.send(embed=prompt)
        except (discord.Forbidden, discord.HTTPException):
            return await ctx.send(embed=quakepro.error("I can't DM you. Enable your DMs and retry."), ephemeral=True)
        await ctx.send(embed=quakepro.success("Check your DMs and upload the .txt file 📬"), ephemeral=True)

        def check(m: discord.Message):
            return m.author.id == ctx.author.id and m.channel.id == dm.id and bool(m.attachments)

        try:
            msg = await self.bot.wait_for("message", check=check, timeout=180)
        except asyncio.TimeoutError:
            return await dm.send(embed=quakepro.warn("Restock timed out. Run the command again."))

        att = msg.attachments[0]
        if not att.filename.lower().endswith(".txt"):
            return await dm.send(embed=quakepro.error("That's not a `.txt` file. Restock cancelled."))
        if att.size > 5 * 1024 * 1024:
            return await dm.send(embed=quakepro.error("File too large (max 5 MB). Restock cancelled."))

        text = (await att.read()).decode("utf-8", errors="ignore")
        added = storage.add_stock(ctx.guild.id, cat["slug"], it["slug"], text.splitlines())
        total = storage.stock_count(ctx.guild.id, cat["slug"], it["slug"])
        await dm.send(embed=quakepro.success(f"Added **{added}** entries to **{it['name']}**.\nTotal stock: **{total}**", "Restocked"))

        log = quakepro.make("🔄 Restock Log")
        log.add_field(name="By", value=f"{ctx.author.mention} (`{ctx.author.id}`)")
        log.add_field(name="Category", value=cat["name"])
        log.add_field(name="Item", value=it["name"])
        log.add_field(name="Added", value=str(added))
        log.add_field(name="Total Stock", value=str(total))
        await quakepro.send_log(ctx.guild, storage.get_config(ctx.guild.id)["genlog_channel"], log)

    # autocompletes
    for _c in (add_item, remove_item, setcatchl, setcatrole, restock):
        _c.autocomplete("category")(_cat_ac)
    for _c in (remove_item, restock):
        _c.autocomplete("item")(_item_ac)
    remove_cat.autocomplete("category")(_cat_ac)
    del _c


async def setup(bot: commands.Bot):
    await bot.add_cog(Admin(bot))
