"""General cog - /help, /ping, /botinfo, /serverinfo, /avatar"""()
from __future__ import annotations

import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
import quakepro

HELP = {
    "🎁 Generator": [
        ("/gen <category> <item>", "Generate an item — it's sent to your DMs"),
        ("/stock", "View stock with a category select menu"),
    ],
    "🛠️ Admin Setup": [
        ("/add-cat <name>", "Create a category"),
        ("/add-item <category> <item>", "Add an item to a category"),
        ("/remove-cat / /remove-item", "Delete a category / item"),
        ("/restock <category> <item>", "Bot DMs you — upload a .txt (mail:pass or code per line)"),
        ("/setcatchl <category> [channel]", "Channel where the category can be generated"),
        ("/setcatrole <category> [role]", "Role required to generate from the category"),
        ("/gen-bypass <user> <add/remove>", "Let a user skip the category role requirement"),
        ("/genlog <channel>", "Generation + restock logs"),
    ],
    "💎 Vanity": [
        ("/vanityrole <vanity> <role>", "Add a vanity → role (unlimited vanities; same vanity again updates its role)"),
        ("/vanityrole-remove <vanity>", "Remove a vanity"),
        ("/vanityrole-list", "List all vanities"),
        ("/vanity-log <channel>", "Log when someone adds/removes the vanity"),
    ],
    "⭐ Vouches": [
        ("/vouch-setup <channel>", "Set the vouch channel (admin)"),
        ("/vouch <user> [rating] [reason]", "Vouch for someone (default 5★, not yourself)"),
        ("/vouch-leaderboard", "Top 10 most vouched users"),
    ],
    "🧰 Misc": [
        ("/ping", "Bot latency"),
        ("/botinfo", "Bot statistics"),
        ("/serverinfo", "Server info"),
        ("/avatar [user]", "Show an avatar"),
    ],
}


def section_embed(name: str | None) -> discord.Embed:
    if name is None:
        e = quakepro.make(f"🍊 {config.BOT_NAME} — Help",
                          f"Prefix: `{config.PREFIX}` • Slash: `/`\nAll commands work with both!\n\n"
                          "Pick a section from the menu below.\n"
                          f"*Multi-word names with prefix: use quotes, e.g. `{config.PREFIX}gen \"My Cat\" Netflix`*")
        for sec, cmds in HELP.items():
            e.add_field(name=sec, value=f"{len(cmds)} commands")
        return e
    e = quakepro.make(name)
    e.description = "\n".join(f"`{c}`\n└ {d}" for c, d in HELP[name])
    return e


class HelpSelect(discord.ui.Select):
    def __init__(self):
        opts = [discord.SelectOption(label="Home", value="__home", emoji="🏠")]
        opts += [discord.SelectOption(label=k.split(" ", 1)[1], value=k, emoji=k.split(" ", 1)[0]) for k in HELP]
        super().__init__(placeholder="Choose a section...", options=opts)

    async def callback(self, interaction: discord.Interaction):
        v = self.values[0]
        await interaction.response.edit_message(embed=section_embed(None if v == "__home" else v), view=self.view)


class HelpView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(HelpSelect())


class General(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(name="help", description="Show all commands")
    async def help(self, ctx: commands.Context):
        await ctx.send(embed=section_embed(None), view=HelpView())

    @commands.hybrid_command(name="ping", description="Check bot latency")
    async def ping(self, ctx: commands.Context):
        start = time.perf_counter()
        msg = await ctx.send(embed=quakepro.info("Pinging...", "Pong"))
        rt = (time.perf_counter() - start) * 1000
        await msg.edit(embed=quakepro.info(f"🏓 API: **{self.bot.latency * 1000:.0f}ms**\n⏱️ Round-trip: **{rt:.0f}ms**", "Pong"))

    @commands.hybrid_command(name="botinfo", description="Bot statistics")
    async def botinfo(self, ctx: commands.Context):
        e = quakepro.make(f"🍊 {config.BOT_NAME}")
        e.add_field(name="Servers", value=str(len(self.bot.guilds)))
        e.add_field(name="Users", value=str(sum(g.member_count or 0 for g in self.bot.guilds)))
        e.add_field(name="Uptime", value=quakepro.fmt_uptime(time.time() - self.bot.start_time))
        e.add_field(name="Prefix", value=f"`{config.PREFIX}` and `/`")
        e.add_field(name="discord.py", value=discord.__version__)
        if config.SUPPORT_SERVER:
            e.add_field(name="Support", value=config.SUPPORT_SERVER)
        e.set_thumbnail(url=self.bot.user.display_avatar.url)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="serverinfo", description="Show server information")
    @commands.guild_only()
    async def serverinfo(self, ctx: commands.Context):
        g = ctx.guild
        e = quakepro.make(g.name)
        e.add_field(name="Owner", value=g.owner.mention if g.owner else "?")
        e.add_field(name="Members", value=str(g.member_count))
        e.add_field(name="Channels", value=str(len(g.channels)))
        e.add_field(name="Roles", value=str(len(g.roles)))
        e.add_field(name="Created", value=discord.utils.format_dt(g.created_at, "D"))
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="avatar", description="Show a user's avatar")
    @app_commands.describe(user="User (default: you)")
    async def avatar(self, ctx: commands.Context, user: Optional[discord.User] = None):
        user = user or ctx.author
        e = quakepro.make(f"{user.display_name}'s avatar")
        e.set_image(url=user.display_avatar.url)
        await ctx.send(embed=e)


async def setup(bot: commands.Bot):
    await bot.add_cog(General(bot))
    @commands.command()
    `\ async def(self,ctx):\`
    await self.bot.tree.sync(guild=discord.object(id=1403149571630043188))
     \`await ctx.send("Commands synced!")\`
