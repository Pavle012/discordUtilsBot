import asyncio
import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

from config import ADMIN_ROLE_ID, DM_NOTIFICATION_USER_ID, MODERATOR_ONLY_CHANNEL_ID, PRIVATE_CHATS_FILE
from errors import report_error
from storage import JsonStore
from utils import get_channel, respond

log = logging.getLogger("assembly_bot.general")


def private_chat_channel_name(member: discord.Member) -> str:
    username = re.sub(r"[^a-z0-9_-]+", "-", member.name.lower()).strip("-")
    username = username[:70].strip("-") or "member"
    return f"admin-chat-{username}"


def get_admin_status(member: discord.Member) -> tuple[str, str]:
    """Return a coloured status indicator and the human-readable status."""
    if member.status == discord.Status.offline:
        return "⚫", "Offline"

    # A mobile online presence is shown separately from a normal online presence.
    if member.status == discord.Status.online and member.mobile_status == discord.Status.online:
        return "🟢", "Online mobile"

    # Game activities take precedence in the display, while retaining the online colour.
    if any(isinstance(activity, discord.Game) for activity in member.activities):
        return "🟢", "Playing a game"

    if member.status == discord.Status.dnd:
        return "🔴", "Do not disturb"
    if member.status == discord.Status.idle:
        return "🟡", "Idle"
    return "🟢", "Online"


class BugReportModal(discord.ui.Modal, title="Report a bug"):
    what = discord.ui.TextInput(
        label="What happened?",
        style=discord.TextStyle.paragraph,
        max_length=1000,
        placeholder="Describe the bug",
    )
    steps = discord.ui.TextInput(
        label="How can it be reproduced?",
        style=discord.TextStyle.paragraph,
        max_length=1000,
        required=False,
        placeholder="Steps, modpack version, crash log link…",
    )

    def __init__(self, cog: "General") -> None:
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        what = self.what.value.strip()
        if not what:
            await interaction.response.send_message("Please describe what happened.", ephemeral=True)
            return
        steps = (self.steps.value or "").strip() or "Not provided"
        await self.cog.submit_bug_report(interaction, what, steps)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.error("Bug report modal failed", exc_info=error)
        await report_error(interaction.client, "bug report form", error)
        await respond(interaction, "Something went wrong while sending your report. Please try again later.")


class BugReportView(discord.ui.View):
    """Persistent Open/Fixed buttons on bug reports (admins only). State lives in the embed."""

    def __init__(self, fixed: bool = False) -> None:
        super().__init__(timeout=None)
        self.fix_button.disabled = fixed
        self.reopen_button.disabled = not fixed

    @discord.ui.button(label="Mark as fixed", style=discord.ButtonStyle.success, emoji="✅", custom_id="bugreport:fixed")
    async def fix_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._set(interaction, fixed=True)

    @discord.ui.button(label="Reopen", style=discord.ButtonStyle.secondary, emoji="🔁", custom_id="bugreport:reopen")
    async def reopen_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._set(interaction, fixed=False)

    async def _set(self, interaction: discord.Interaction, fixed: bool) -> None:
        user = interaction.user
        if not (isinstance(user, discord.Member) and user.guild_permissions.administrator):
            await interaction.response.send_message("Only administrators can update bug reports.", ephemeral=True)
            return
        if interaction.message is None or not interaction.message.embeds:
            await interaction.response.send_message("I couldn't read this report.", ephemeral=True)
            return

        embed = interaction.message.embeds[0]
        now = int(discord.utils.utcnow().timestamp())
        status = (
            f"🟢 Fixed by {user.mention} • <t:{now}:R>" if fixed else f"🟠 Reopened by {user.mention} • <t:{now}:R>"
        )
        for index, field in enumerate(embed.fields):
            if field.name == "Status":
                embed.set_field_at(index, name="Status", value=status, inline=field.inline)
                break
        embed.color = discord.Color.green() if fixed else discord.Color.red()
        await interaction.response.edit_message(embed=embed, view=BugReportView(fixed))


class General(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.private_chats = JsonStore(
            PRIVATE_CHATS_FILE,
            default=lambda: {"chats": {}},
        )
        self._private_chat_lock = asyncio.Lock()

    async def cog_load(self) -> None:
        self.bot.add_view(BugReportView())  # keep old report buttons working after restarts

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not isinstance(message.channel, discord.DMChannel):
            return

        try:
            recipient = self.bot.get_user(DM_NOTIFICATION_USER_ID)
            if recipient is None:
                recipient = await self.bot.fetch_user(DM_NOTIFICATION_USER_ID)
        except discord.HTTPException:
            log.exception("Could not find DM notification recipient %s", DM_NOTIFICATION_USER_ID)
            return

        embed = discord.Embed(
            title="New DM received by the bot",
            description=message.content or "(No text content.)",
            color=discord.Color.blurple(),
            timestamp=message.created_at,
        )
        embed.set_author(name=f"{message.author} (ID: {message.author.id})")

        if message.attachments:
            links: list[str] = []
            for attachment in message.attachments:
                candidate = "\n".join((*links, attachment.url))
                if len(candidate) > 900:
                    break
                links.append(attachment.url)
            omitted = len(message.attachments) - len(links)
            attachment_text = "\n".join(links)
            if omitted:
                attachment_text += f"\n{omitted} attachment link(s) omitted due to length."
            embed.add_field(
                name=f"Attachments ({len(message.attachments)})",
                value=attachment_text or "Attachment links are too long to display.",
                inline=False,
            )

        try:
            await recipient.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            log.warning("Could not forward DM from user %s: notification recipient rejects DMs", message.author.id)
            return
        except discord.HTTPException:
            log.exception("Could not forward DM from user %s", message.author.id)
            return

        try:
            await message.channel.send(
                "Your message was forwarded to the bot administrator.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            log.exception("Could not acknowledge DM from user %s", message.author.id)

    @app_commands.command(name="admins", description="Show the availability of the server admins")
    @app_commands.guild_only()
    async def admins(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(ADMIN_ROLE_ID)  # type: ignore[union-attr]
        if role is None:
            await interaction.response.send_message(
                "I couldn't find the configured Admins role.", ephemeral=True
            )
            return

        members = sorted(role.members, key=lambda m: m.display_name.lower())
        if not members:
            member_lines = "No members have the Admins role."
        else:
            member_lines = "\n".join(
                f"{indicator} **{member.display_name}** — {status}"
                for member in members
                for indicator, status in [get_admin_status(member)]
            )

        embed = discord.Embed(
            title="🛡️ Admin availability",
            description=member_lines,
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(
            content="feel free to ping @Admins",
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="bug-report", description="Send a bug report to the server administrators")
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, 60.0, key=lambda i: i.user.id)
    async def bug_report(self, interaction: discord.Interaction):
        await interaction.response.send_modal(BugReportModal(self))

    async def submit_bug_report(self, interaction: discord.Interaction, what: str, steps: str) -> None:
        channel = await get_channel(self.bot, MODERATOR_ONLY_CHANNEL_ID)
        if channel is None:
            await interaction.response.send_message(
                "I couldn't reach the moderator-only channel. Please try again later.",
                ephemeral=True,
            )
            return
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                "The configured moderator-only channel is not a text channel.", ephemeral=True
            )
            return

        report = discord.Embed(
            title="🐛 New bug report",
            color=discord.Color.red(),
            timestamp=discord.utils.utcnow(),
        )
        report.add_field(name="Status", value="🟠 Open", inline=True)
        report.add_field(
            name="Reported by",
            value=f"{interaction.user.mention} (`{interaction.user.id}`)",
            inline=True,
        )
        report.add_field(name="What happened", value=what, inline=False)
        report.add_field(name="How to reproduce", value=steps, inline=False)
        report.set_footer(text=f"{interaction.guild.name} • {interaction.guild.id}")  # type: ignore[union-attr]

        try:
            await channel.send(
                embed=report, view=BugReportView(), allowed_mentions=discord.AllowedMentions.none()
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "I don't have permission to send reports to the moderator-only channel.",
                ephemeral=True,
            )
            return
        except discord.HTTPException:
            await interaction.response.send_message(
                "I couldn't send the bug report. Please try again later.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            "✅ Your bug report was sent to the server administrators.", ephemeral=True
        )

    @app_commands.command(
        name="admin-chat",
        description="Create your permanent private chat with the server administrators",
    )
    @app_commands.guild_only()
    async def admin_chat(self, interaction: discord.Interaction):
        guild = interaction.guild
        user = interaction.user
        if guild is None or not isinstance(user, discord.Member):
            await interaction.response.send_message(
                "This command can only be used by a server member.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        async with self._private_chat_lock:
            guild_chats = self.private_chats.data.setdefault("chats", {}).setdefault(str(guild.id), {})
            existing_id = guild_chats.get(str(user.id))
            if existing_id:
                try:
                    channel_id = int(existing_id)
                except (TypeError, ValueError):
                    channel = None
                else:
                    channel = guild.get_channel(channel_id)
                    if channel is None:
                        channel = await get_channel(self.bot, channel_id)
                if (
                    isinstance(channel, discord.TextChannel)
                    and channel.guild.id == guild.id
                ):
                    await interaction.followup.send(
                        f"Your private admin chat already exists: {channel.mention}",
                        ephemeral=True,
                    )
                    return
                guild_chats.pop(str(user.id), None)

            admin_role = guild.get_role(ADMIN_ROLE_ID)
            if admin_role is None:
                await interaction.followup.send(
                    "I couldn't find the configured Admins role. Please try again later.",
                    ephemeral=True,
                )
                return

            moderator_channel = await get_channel(self.bot, MODERATOR_ONLY_CHANNEL_ID)
            category = (
                moderator_channel.category
                if isinstance(moderator_channel, discord.TextChannel)
                else None
            )

            overwrites = {
                guild.default_role: discord.PermissionOverwrite(
                    view_channel=False,
                    send_messages=False,
                    read_message_history=False,
                ),
                admin_role: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                ),
                user: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                ),
            }
            for role in guild.roles:
                if role in (guild.default_role, admin_role):
                    continue
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=False,
                    send_messages=False,
                    read_message_history=False,
                )
            if guild.me:
                overwrites[guild.me] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    manage_channels=True,
                )

            name = private_chat_channel_name(user)
            try:
                channel = await guild.create_text_channel(
                    name=name,
                    category=category,
                    topic=f"Private admin chat for {user.display_name} ({user.id})",
                    overwrites=overwrites,
                    reason=f"Permanent private admin chat created by {user} ({user.id})",
                )
            except discord.Forbidden:
                await interaction.followup.send(
                    "I don't have permission to create your private admin chat.",
                    ephemeral=True,
                )
                return
            except discord.HTTPException:
                await interaction.followup.send(
                    "I couldn't create your private admin chat. Please try again later.",
                    ephemeral=True,
                )
                return

            guild_chats[str(user.id)] = str(channel.id)
            await self.private_chats.save()

            embed = discord.Embed(
                title="Private chat with the admins",
                description=(
                    f"{user.mention}, this channel is private to you and the server administrators.\n"
                    "It will not be removed automatically."
                ),
                color=discord.Color.blurple(),
                timestamp=discord.utils.utcnow(),
            )
            try:
                await channel.send(
                    embed=embed,
                    allowed_mentions=discord.AllowedMentions(users=[user], roles=[admin_role]),
                )
            except discord.HTTPException:
                log.warning("Could not send the welcome message in private chat %s", channel.id)

            await interaction.followup.send(
                f"✅ Your permanent private chat has been created: {channel.mention}",
                ephemeral=True,
            )

    @app_commands.command(
        name="admin-chat-invite",
        description="Invite someone to this private admin chat",
    )
    @app_commands.guild_only()
    @app_commands.describe(member="The person to invite")
    async def admin_chat_invite(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
    ):
        guild = interaction.guild
        invoker = interaction.user
        channel = interaction.channel
        if (
            guild is None
            or not isinstance(invoker, discord.Member)
            or not isinstance(channel, discord.TextChannel)
        ):
            await interaction.response.send_message(
                "This command can only be used inside a server private admin chat.",
                ephemeral=True,
            )
            return

        guild_chats = self.private_chats.data.setdefault("chats", {}).get(str(guild.id), {})
        owner_id = next(
            (
                user_id
                for user_id, channel_id in guild_chats.items()
                if channel_id == str(channel.id)
            ),
            None,
        )
        if owner_id is None:
            await interaction.response.send_message(
                "This command can only be used inside a private admin chat.",
                ephemeral=True,
            )
            return

        try:
            owner_snowflake = int(owner_id)
        except (TypeError, ValueError):
            await interaction.response.send_message(
                "I couldn't identify the owner of this private admin chat.",
                ephemeral=True,
            )
            return

        is_owner = invoker.id == owner_snowflake
        is_admin = invoker.guild_permissions.administrator
        if not (is_owner or is_admin):
            await interaction.response.send_message(
                "Only the chat owner or an administrator can invite people.",
                ephemeral=True,
            )
            return

        if member.id == invoker.id:
            await interaction.response.send_message(
                "You already have access to this chat.",
                ephemeral=True,
            )
            return

        try:
            await channel.set_permissions(
                member,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                reason=f"Invited to private admin chat by {invoker} ({invoker.id})",
            )
            await channel.send(
                f"👋 {member.mention} was invited to this private admin chat by {invoker.mention}.",
                allowed_mentions=discord.AllowedMentions(users=[member, invoker]),
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "I don't have permission to update this chat's permissions.",
                ephemeral=True,
            )
            return
        except discord.HTTPException:
            await interaction.response.send_message(
                "I couldn't invite that member. Please try again later.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"✅ {member.mention} was invited to {channel.mention}.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions(users=[member]),
        )

    @app_commands.command(name="gleniro_work", description="Joke command")
    async def gleniro_work(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "An internal expection occured: Gleniro is too lazy to work. Try again later."
        )

    async def _show_member_count(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            f"This server has **{interaction.guild.member_count:,}** members.",  # type: ignore[union-attr]
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="members", description="Show the number of members in this server")
    @app_commands.guild_only()
    async def members(self, interaction: discord.Interaction):
        await self._show_member_count(interaction)

    @app_commands.command(name="server-info", description="Alias for members: show the server member count")
    @app_commands.guild_only()
    async def server_info(self, interaction: discord.Interaction):
        await self._show_member_count(interaction)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(General(bot))
