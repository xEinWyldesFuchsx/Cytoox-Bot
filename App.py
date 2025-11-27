import discord
from discord.ext import commands, tasks
from discord import app_commands
import json
import asyncio
from datetime import datetime, timedelta
import os

# Bot Setup
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

# Datenbank Dateien
DATA_DIR = "bot_data"
os.makedirs(DATA_DIR, exist_ok=True)

BANS_FILE = f"{DATA_DIR}/bans.json"
WARNS_FILE = f"{DATA_DIR}/warns.json"
MUTES_FILE = f"{DATA_DIR}/mutes.json"
LEVELS_FILE = f"{DATA_DIR}/levels.json"
CONFIG_FILE = f"{DATA_DIR}/config.json"
MODLOGS_FILE = f"{DATA_DIR}/modlogs.json"

# Hilfsfunktionen für Daten
def load_json(file):
    if os.path.exists(file):
        with open(file, 'r') as f:
            return json.load(f)
    return {}

def save_json(file, data):
    with open(file, 'w') as f:
        json.dump(data, f, indent=4)

# Custom Emojis (Ersetze diese IDs mit deinen eigenen!)
EMOJIS = {
    'ban': '<:ban:1234567890>',  # Ersetze mit deiner Emoji ID
    'warn': '<:warn:1234567890>',
    'mute': '<:mute:1234567890>',
    'unban': '<:unban:1234567890>',
    'level': '<:level:1234567890>',
    'bump': '<:bump:1234567890>',
    'vote': '<:vote:1234567890>',
    'success': '✅',
    'error': '❌',
    'fire': '🔥'
}

# ==================== MODERATION ====================

class UnbanView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="Unban Antrag stellen", style=discord.ButtonStyle.primary, custom_id="unban_request")
    async def unban_request_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = UnbanModal()
        await interaction.response.send_modal(modal)

class UnbanModal(discord.ui.Modal, title="Unban Antrag"):
    reason = discord.ui.TextInput(
        label="Warum solltest du entbannt werden?",
        style=discord.TextStyle.paragraph,
        placeholder="Erkläre, warum du einen Unban verdienst...",
        required=True,
        max_length=1000
    )
    
    async def on_submit(self, interaction: discord.Interaction):
        config = load_json(CONFIG_FILE)
        if 'modlog_forum' not in config:
            await interaction.response.send_message("Fehler: Kein Modlog-Forum konfiguriert!", ephemeral=True)
            return
        
        forum_channel = bot.get_channel(config['modlog_forum'])
        if forum_channel:
            # Suche User Post
            for thread in forum_channel.threads:
                if str(interaction.user.id) in thread.name:
                    embed = discord.Embed(
                        title=f"{EMOJIS['unban']} Unban Antrag",
                        description=f"**User:** {interaction.user.mention}\n**Antrag:**\n{self.reason.value}",
                        color=discord.Color.orange(),
                        timestamp=datetime.now()
                    )
                    await thread.send(embed=embed)
                    break
        
        await interaction.response.send_message(
            f"{EMOJIS['success']} Dein Unban-Antrag wurde eingereicht!",
            ephemeral=True
        )

async def log_modaction(guild, user, action, moderator, reason=None, duration=None):
    config = load_json(CONFIG_FILE)
    if 'modlog_forum' not in config:
        return
    
    forum_channel = bot.get_channel(config['modlog_forum'])
    if not forum_channel:
        return
    
    # Suche oder erstelle Thread für User
    user_thread = None
    for thread in forum_channel.threads:
        if str(user.id) in thread.name:
            user_thread = thread
            break
    
    if not user_thread:
        user_thread = await forum_channel.create_thread(
            name=f"Logs - {user.name} ({user.id})",
            content=f"Moderation Logs für {user.mention}"
        )
    
    # Log Embed
    embed = discord.Embed(
        title=f"{action}",
        color=discord.Color.red() if action.startswith("Ban") or action.startswith("Warn") else discord.Color.green(),
        timestamp=datetime.now()
    )
    embed.add_field(name="User", value=user.mention, inline=True)
    embed.add_field(name="Moderator", value=moderator.mention, inline=True)
    if reason:
        embed.add_field(name="Grund", value=reason, inline=False)
    if duration:
        embed.add_field(name="Dauer", value=duration, inline=True)
    
    await user_thread.send(embed=embed)
    
    # Speichere in Modlogs Daten
    modlogs = load_json(MODLOGS_FILE)
    if str(user.id) not in modlogs:
        modlogs[str(user.id)] = []
    
    modlogs[str(user.id)].append({
        'action': action,
        'moderator': str(moderator.id),
        'reason': reason,
        'duration': duration,
        'timestamp': datetime.now().isoformat()
    })
    save_json(MODLOGS_FILE, modlogs)

@bot.tree.command(name="ban", description="Bannt einen User")
@app_commands.describe(
    user="Der zu bannende User",
    dauer="Dauer (z.B. 7d, 2h, permanent)",
    grund="Grund für den Ban"
)
async def ban_command(interaction: discord.Interaction, user: discord.Member, dauer: str, grund: str):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Du hast keine Berechtigung!", ephemeral=True)
        return
    
    # Parse Dauer
    permanent = dauer.lower() == "permanent"
    unban_time = None
    
    if not permanent:
        try:
            time_unit = dauer[-1].lower()
            time_value = int(dauer[:-1])
            
            if time_unit == 'd':
                unban_time = datetime.now() + timedelta(days=time_value)
            elif time_unit == 'h':
                unban_time = datetime.now() + timedelta(hours=time_value)
            elif time_unit == 'm':
                unban_time = datetime.now() + timedelta(minutes=time_value)
        except:
            await interaction.response.send_message(f"{EMOJIS['error']} Ungültiges Zeitformat!", ephemeral=True)
            return
    
    # DM an User
    try:
        dm_embed = discord.Embed(
            title=f"{EMOJIS['ban']} Du wurdest gebannt!",
            description=f"**Server:** {interaction.guild.name}\n**Grund:** {grund}\n**Dauer:** {dauer}",
            color=discord.Color.red(),
            timestamp=datetime.now()
        )
        dm_embed.add_field(name="Gebannt am", value=datetime.now().strftime("%d.%m.%Y %H:%M"), inline=False)
        
        if not permanent:
            dm_embed.add_field(name="Ban endet", value=unban_time.strftime("%d.%m.%Y %H:%M"), inline=False)
            view = UnbanView()
            await user.send(embed=dm_embed, view=view)
        else:
            dm_embed.add_field(name="⚠️", value="Dieser Ban ist **permanent**!", inline=False)
            await user.send(embed=dm_embed)
    except:
        pass
    
    # Ban ausführen
    await user.ban(reason=grund)
    
    # Speichere Ban
    bans = load_json(BANS_FILE)
    bans[str(user.id)] = {
        'moderator': str(interaction.user.id),
        'reason': grund,
        'duration': dauer,
        'permanent': permanent,
        'unban_time': unban_time.isoformat() if unban_time else None,
        'timestamp': datetime.now().isoformat()
    }
    save_json(BANS_FILE, bans)
    
    # Log
    await log_modaction(interaction.guild, user, f"{EMOJIS['ban']} Ban", interaction.user, grund, dauer)
    
    # Response
    response_embed = discord.Embed(
        title=f"{EMOJIS['success']} User gebannt",
        description=f"**User:** {user.mention}\n**Dauer:** {dauer}\n**Grund:** {grund}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=response_embed)

@bot.tree.command(name="unban", description="Entbannt einen User")
@app_commands.describe(user_id="Die User ID")
async def unban_command(interaction: discord.Interaction, user_id: str):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    try:
        user = await bot.fetch_user(int(user_id))
        await interaction.guild.unban(user)
        
        # Entferne aus Bans
        bans = load_json(BANS_FILE)
        if user_id in bans:
            del bans[user_id]
            save_json(BANS_FILE, bans)
        
        # DM an User
        try:
            invite = await interaction.channel.create_invite(max_age=86400)
            unban_embed = discord.Embed(
                title=f"{EMOJIS['unban']} Du wurdest entbannt!",
                description=f"**Server:** {interaction.guild.name}\n\nDu kannst jetzt wieder beitreten!",
                color=discord.Color.green()
            )
            unban_embed.add_field(name="Server beitreten", value=f"[Klicke hier]({invite.url})", inline=False)
            await user.send(embed=unban_embed)
        except:
            pass
        
        # Log
        await log_modaction(interaction.guild, user, f"{EMOJIS['unban']} Unban", interaction.user)
        
        embed = discord.Embed(
            title=f"{EMOJIS['success']} User entbannt",
            description=f"**User:** {user.mention}",
            color=discord.Color.green()
        )
        await interaction.response.send_message(embed=embed)
    except:
        await interaction.response.send_message(f"{EMOJIS['error']} User nicht gefunden!", ephemeral=True)

@bot.tree.command(name="warn", description="Warnt einen User")
@app_commands.describe(user="Der zu warnende User", grund="Grund für die Warnung")
async def warn_command(interaction: discord.Interaction, user: discord.Member, grund: str):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    warns = load_json(WARNS_FILE)
    user_warns = warns.get(str(user.id), [])
    
    warn_number = len(user_warns) + 1
    user_warns.append({
        'number': warn_number,
        'moderator': str(interaction.user.id),
        'reason': grund,
        'timestamp': datetime.now().isoformat()
    })
    
    warns[str(user.id)] = user_warns
    save_json(WARNS_FILE, warns)
    
    # DM an User
    try:
        dm_embed = discord.Embed(
            title=f"{EMOJIS['warn']} Du wurdest verwarnt!",
            description=f"**Server:** {interaction.guild.name}\n**Grund:** {grund}\n**Warnung #{warn_number}**",
            color=discord.Color.orange(),
            timestamp=datetime.now()
        )
        await user.send(embed=dm_embed)
    except:
        pass
    
    # Log
    await log_modaction(interaction.guild, user, f"{EMOJIS['warn']} Warn #{warn_number}", interaction.user, grund)
    
    # Response
    response_embed = discord.Embed(
        title=f"{EMOJIS['success']} User verwarnt",
        description=f"**User:** {user.mention}\n**Grund:** {grund}\n**Anzahl Warnungen:** {len(user_warns)}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=response_embed)

@bot.tree.command(name="unwarn", description="Entfernt eine Warnung")
@app_commands.describe(user="Der User", nummer="Warn-Nummer")
async def unwarn_command(interaction: discord.Interaction, user: discord.Member, nummer: int):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    warns = load_json(WARNS_FILE)
    user_warns = warns.get(str(user.id), [])
    
    # Finde und entferne Warn
    warn_found = False
    for i, warn in enumerate(user_warns):
        if warn['number'] == nummer:
            user_warns.pop(i)
            warn_found = True
            break
    
    if not warn_found:
        await interaction.response.send_message(f"{EMOJIS['error']} Warnung nicht gefunden!", ephemeral=True)
        return
    
    warns[str(user.id)] = user_warns
    save_json(WARNS_FILE, warns)
    
    # DM an User
    try:
        dm_embed = discord.Embed(
            title=f"{EMOJIS['success']} Warnung entfernt",
            description=f"**Server:** {interaction.guild.name}\n**Warnung #{nummer}** wurde entfernt.",
            color=discord.Color.green()
        )
        await user.send(embed=dm_embed)
    except:
        pass
    
    # Log
    await log_modaction(interaction.guild, user, f"Unwarn #{nummer}", interaction.user)
    
    embed = discord.Embed(
        title=f"{EMOJIS['success']} Warnung entfernt",
        description=f"**User:** {user.mention}\n**Warnung #{nummer}** entfernt\n**Verbleibende Warnungen:** {len(user_warns)}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="mute", description="Mutet einen User")
@app_commands.describe(user="Der zu mutende User", dauer="Dauer (z.B. 7d, 2h)", grund="Grund")
async def mute_command(interaction: discord.Interaction, user: discord.Member, dauer: str, grund: str):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    # Parse Dauer
    try:
        time_unit = dauer[-1].lower()
        time_value = int(dauer[:-1])
        
        if time_unit == 'd':
            unmute_time = datetime.now() + timedelta(days=time_value)
            timeout_duration = timedelta(days=time_value)
        elif time_unit == 'h':
            unmute_time = datetime.now() + timedelta(hours=time_value)
            timeout_duration = timedelta(hours=time_value)
        elif time_unit == 'm':
            unmute_time = datetime.now() + timedelta(minutes=time_value)
            timeout_duration = timedelta(minutes=time_value)
    except:
        await interaction.response.send_message(f"{EMOJIS['error']} Ungültiges Zeitformat!", ephemeral=True)
        return
    
    # Timeout
    await user.timeout(timeout_duration, reason=grund)
    
    # Speichere Mute
    mutes = load_json(MUTES_FILE)
    mutes[str(user.id)] = {
        'moderator': str(interaction.user.id),
        'reason': grund,
        'duration': dauer,
        'unmute_time': unmute_time.isoformat(),
        'timestamp': datetime.now().isoformat()
    }
    save_json(MUTES_FILE, mutes)
    
    # Log
    await log_modaction(interaction.guild, user, f"{EMOJIS['mute']} Mute", interaction.user, grund, dauer)
    
    embed = discord.Embed(
        title=f"{EMOJIS['success']} User gemutet",
        description=f"**User:** {user.mention}\n**Dauer:** {dauer}\n**Grund:** {grund}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="unmute", description="Entmutet einen User")
@app_commands.describe(user="Der User")
async def unmute_command(interaction: discord.Interaction, user: discord.Member):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    await user.timeout(None)
    
    # Entferne aus Mutes
    mutes = load_json(MUTES_FILE)
    if str(user.id) in mutes:
        del mutes[str(user.id)]
        save_json(MUTES_FILE, mutes)
    
    # Log
    await log_modaction(interaction.guild, user, "Unmute", interaction.user)
    
    embed = discord.Embed(
        title=f"{EMOJIS['success']} User entmutet",
        description=f"**User:** {user.mention}",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="logs", description="Zeigt die Logs eines Users")
@app_commands.describe(user="Der User")
async def logs_command(interaction: discord.Interaction, user: discord.Member):
    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(f"{EMOJIS['error']} Keine Berechtigung!", ephemeral=True)
        return
    
    modlogs = load_json(MODLOGS_FILE)
    warns = load_json(WARNS_FILE)
    
    user_logs = modlogs.get(str(user.id), [])
    user_warns = warns.get(str(user.id), [])
    
    embed = discord.Embed(
        title=f"📋 Logs für {user.name}",
        color=discord.Color.blue(),
        timestamp=datetime.now()
    )
    
    # Warns
    warn_text = ""
    for warn in user_warns:
        warn_text += f"**#{warn['number']}** - {warn['reason']}\n"
    embed.add_field(name=f"{EMOJIS['warn']} Warnungen ({len(user_warns)})", 
                    value=warn_text if warn_text else "Keine Warnungen", 
                    inline=False)
    
    # Letzte Aktionen
    if user_logs:
        log_text = ""
        for log in user_logs[-5:]:  # Letzte 5
            log_text += f"**{log['action']}** - {log.get('reason', 'Kein Grund')}\n"
        embed.add_field(name="📝 Letzte Aktionen", value=log_text, inline=False)
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ==================== LEVEL SYSTEM ====================

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    levels = load_json(LEVELS_FILE)
    user_id = str(message.author.id)
    
    if user_id not in levels:
        levels[user_id] = {'xp': 0, 'level': 0, 'messages': 0}
    
    # XP hinzufügen
    levels[user_id]['xp'] += 10
    levels[user_id]['messages'] += 1
    
    # Level Check
    xp_needed = levels[user_id]['level'] * 100 + 100
    
    if levels[user_id]['xp'] >= xp_needed and levels[user_id]['level'] < 288:
        levels[user_id]['level'] += 1
        levels[user_id]['xp'] = 0
        
        new_level = levels[user_id]['level']
        
        # Level Role erstellen/zuweisen
        role_name = f"Level {new_level}"
        role = discord.utils.get(message.guild.roles, name=role_name)
        
        if not role:
            role = await message.guild.create_role(name=role_name, color=discord.Color.random())
        
        await message.author.add_roles(role)
        
        # Level Up Nachricht
        if new_level == 288:
            embed = discord.Embed(
                title=f"{EMOJIS['fire']} MAXIMALES LEVEL ERREICHT!",
                description=f"{message.author.mention} hat **Level {new_level}** erreicht!\n\n🎉 **Du hast das maximale Level erreicht!**",
                color=discord.Color.gold()
            )
        else:
            embed = discord.Embed(
                title=f"{EMOJIS['level']} Level Up!",
                description=f"{message.author.mention} ist jetzt **Level {new_level}**!",
                color=discord.Color.green()
            )
        
        await message.channel.send(embed=embed)
    
    save_json(LEVELS_FILE, levels)
    await bot.process_commands(message)

@bot.tree.command(name="level", description="Zeigt dein Level")
async def level_command(interaction: discord.Interaction, user: discord.Member = None):
    if user is None:
        user = interaction.user
    
    levels = load_json(LEVELS_FILE)
    user_data = levels.get(str(user.id), {'xp': 0, 'level': 0, 'messages': 0})
    
    embed = discord.Embed(
        title=f"{EMOJIS['level']} Level von {user.name}",
        color=discord.Color.blue()
    )
    embed.add_field(name="Level", value=user_data['level'], inline=True)
    embed.add_field(name="XP", value=user_data['xp'], inline=True)
    embed.add_field(name="Nachrichten", value=user_data['messages'], inline=True)
    
    await interaction.response.send_message(embed=embed)

# ==================== BUMP REMINDER ====================

@tasks.loop(minutes=1)
async def bump_reminder():
    config = load_json(CONFIG_FILE)
    if 'bump_channel' not in config or 'bump_role' not in config:
        return
    
    if 'last_bump' not in config:
        return
    
    last_bump = datetime.fromisoformat(config['last_bump'])
    if datetime.now() - last_bump >= timedelta(hours=2):
        channel = bot.get_channel(config['bump_channel'])
        role = channel.gu
