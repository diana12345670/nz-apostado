import os
import discord
from discord import app_commands
from discord.ext import commands
import asyncio
from datetime import datetime
from models.bet import Bet
from utils.database import Database

IS_RENDER = os.getenv("RENDER") is not None

if IS_RENDER:
    import logging
    logging.basicConfig(level=logging.ERROR)
    print("🎨 Render: Modo econômico ativado")
else:
    print("💻 Modo desenvolvimento")

intents = discord.Intents(
    guilds=True,
    guild_messages=True,
    members=True,
    message_content=True
)
intents.presences = False
intents.typing = False
intents.voice_states = False
intents.integrations = False
intents.webhooks = False
intents.invites = False
intents.emojis_and_stickers = False
intents.bans = False
intents.moderation = False
intents.dm_messages = False
intents.dm_reactions = False
intents.dm_typing = False
intents.guild_reactions = False
intents.guild_typing = False

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    chunk_guilds_at_startup=False,
    member_cache_flags=discord.MemberCacheFlags.none(),
    max_messages=50
)
db = Database()

MODES = ["1v1-misto", "1v1-mob", "2v2-misto"]
ACTIVE_BETS_CATEGORY = "💰 Apostas Ativas"
EMBED_COLOR = 0x5865F2
CREATOR_FOOTER = "Bot feito por SKplay. Todos os direitos reservados | Criador: <@1339336477661724674>"
ALLOWED_ROLE_ID = 1393707608254320671
ALLOWED_USER_ID = 1309895241851207681

queue_messages = {}


class QueueButton(discord.ui.View):
    def __init__(self, mode: str, bet_value: float, mediator_fee: float, message_id: int = None):
        super().__init__(timeout=None)
        self.mode = mode
        self.bet_value = bet_value
        self.mediator_fee = mediator_fee
        self.message_id = message_id
        self.queue_id = f"{mode}_{message_id}" if message_id else ""
        self.is_2v2 = "2v2" in mode

        if self.is_2v2:
            self.remove_item(self.join_queue_button)
            self.leave_queue_button.row = 1
        else:
            self.remove_item(self.join_team1_button)
            self.remove_item(self.join_team2_button)

    async def update_queue_message(self, interaction: discord.Interaction):
        """Atualiza a mensagem da fila com os jogadores atuais"""
        if not self.message_id:
            return

        try:
            message = await interaction.channel.fetch_message(self.message_id)

            if self.is_2v2:
                team1_queue = db.get_queue(f"{self.queue_id}_team1")
                team2_queue = db.get_queue(f"{self.queue_id}_team2")

                team1_names = []
                for user_id in team1_queue:
                    try:
                        member = await interaction.guild.fetch_member(user_id)
                        team1_names.append(member.mention)
                    except:
                        team1_names.append(f"<@{user_id}>")

                team2_names = []
                for user_id in team2_queue:
                    try:
                        member = await interaction.guild.fetch_member(user_id)
                        team2_names.append(member.mention)
                    except:
                        team2_names.append(f"<@{user_id}>")

                team1_text = "\n".join(team1_names) if team1_names else "Nenhum jogador"
                team2_text = "\n".join(team2_names) if team2_names else "Nenhum jogador"

                embed = discord.Embed(title=self.mode.replace('-', ' ').title(), color=EMBED_COLOR)
                embed.add_field(name="Valor", value=f"R$ {self.bet_value:.2f}".replace('.', ','), inline=True)
                embed.add_field(name="Time 1", value=team1_text, inline=True)
                embed.add_field(name="Time 2", value=team2_text, inline=True)
                if interaction.guild.icon:
                    embed.set_thumbnail(url=interaction.guild.icon.url)
                embed.set_footer(text=CREATOR_FOOTER)
            else:
                queue = db.get_queue(self.queue_id)

                player_names = []
                for user_id in queue:
                    try:
                        member = await interaction.guild.fetch_member(user_id)
                        player_names.append(member.mention)
                    except:
                        player_names.append(f"<@{user_id}>")

                players_text = "\n".join(player_names) if player_names else "Vazio"

                embed = discord.Embed(title=self.mode.replace('-', ' ').title(), color=EMBED_COLOR)
                embed.add_field(name="Valor", value=f"R$ {self.bet_value:.2f}".replace('.', ','), inline=True)
                embed.add_field(name="Fila", value=players_text, inline=True)
                if interaction.guild.icon:
                    embed.set_thumbnail(url=interaction.guild.icon.url)
                embed.set_footer(text=CREATOR_FOOTER)

            await message.edit(embed=embed)
        except:
            pass

    @discord.ui.button(label='Entrar na Fila', style=discord.ButtonStyle.blurple, row=0, custom_id='persistent:join_queue')
    async def join_queue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = interaction.user.id

        if db.is_user_in_active_bet(user_id):
            await interaction.response.send_message(
                "Você já está em uma aposta ativa. Finalize ela antes de entrar em outra fila.",
                ephemeral=True
            )
            return

        queue = db.get_queue(self.queue_id)

        if user_id in queue:
            await interaction.response.send_message("Você já está nesta fila.", ephemeral=True)
            return

        db.add_to_queue(self.queue_id, user_id)
        queue = db.get_queue(self.queue_id)

        embed = discord.Embed(
            title="✅ Entrou na fila",
            description=f"{self.mode.replace('-', ' ').title()} - {len(queue)}/2",
            color=EMBED_COLOR
        )
        embed.set_footer(text=CREATOR_FOOTER)
        await interaction.response.send_message(embed=embed, ephemeral=True)

        # Atualiza a mensagem principal IMEDIATAMENTE
        await self.update_queue_message(interaction)

        if len(queue) >= 2:
            player1_id = queue[0]
            player2_id = queue[1]
            db.remove_from_queue(self.queue_id, player1_id)
            db.remove_from_queue(self.queue_id, player2_id)
            await self.update_queue_message(interaction)
            await create_bet_channel(interaction.guild, self.mode, player1_id, player2_id, self.bet_value, self.mediator_fee)

    @discord.ui.button(label='Sair da Fila', style=discord.ButtonStyle.gray, row=0, custom_id='persistent:leave_queue')
    async def leave_queue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = interaction.user.id

        if self.is_2v2:
            team1_queue_id = f"{self.queue_id}_team1"
            team2_queue_id = f"{self.queue_id}_team2"

            team1_queue = db.get_queue(team1_queue_id)
            team2_queue = db.get_queue(team2_queue_id)

            if user_id in team1_queue:
                db.remove_from_queue(team1_queue_id, user_id)
                embed = discord.Embed(title="❌ Saiu - Time 1", color=EMBED_COLOR)
                embed.set_footer(text=CREATOR_FOOTER)
                await interaction.response.send_message(embed=embed, ephemeral=True)
                await self.update_queue_message(interaction)
                return
            elif user_id in team2_queue:
                db.remove_from_queue(team2_queue_id, user_id)
                embed = discord.Embed(title="❌ Saiu - Time 2", color=EMBED_COLOR)
                embed.set_footer(text=CREATOR_FOOTER)
                await interaction.response.send_message(embed=embed, ephemeral=True)
                await self.update_queue_message(interaction)
                return
            else:
                await interaction.response.send_message("Você não está em nenhum time.", ephemeral=True)
                return
        else:
            queue = db.get_queue(self.queue_id)

            if user_id not in queue:
                await interaction.response.send_message("Você não está nesta fila.", ephemeral=True)
                return

            db.remove_from_queue(self.queue_id, user_id)
            embed = discord.Embed(title="❌ Saiu da fila", color=EMBED_COLOR)
            embed.set_footer(text=CREATOR_FOOTER)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            await self.update_queue_message(interaction)

    @discord.ui.button(label='Time 1', style=discord.ButtonStyle.green, row=0, custom_id='persistent:join_team1')
    async def join_team1_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.is_2v2:
            await interaction.response.send_message("Este botão é exclusivo do modo 2v2.", ephemeral=True)
            return

        user_id = interaction.user.id

        if db.is_user_in_active_bet(user_id):
            await interaction.response.send_message(
                "Você já está em uma aposta ativa. Finalize ela antes de entrar em outra fila.",
                ephemeral=True
            )
            return

        team1_queue_id = f"{self.queue_id}_team1"
        team2_queue_id = f"{self.queue_id}_team2"

        team1_queue = db.get_queue(team1_queue_id)
        team2_queue = db.get_queue(team2_queue_id)

        if user_id in team1_queue:
            await interaction.response.send_message("Você já está no Time 1.", ephemeral=True)
            return

        if user_id in team2_queue:
            await interaction.response.send_message("Você já está no Time 2. Saia primeiro para entrar no Time 1.", ephemeral=True)
            return

        if len(team1_queue) >= 2:
            await interaction.response.send_message("O Time 1 já está completo.", ephemeral=True)
            return

        db.add_to_queue(team1_queue_id, user_id)
        team1_queue = db.get_queue(team1_queue_id)

        embed = discord.Embed(
            title="✅ Time 1",
            description=f"{self.mode.replace('-', ' ').title()} - {len(team1_queue)}/2",
            color=EMBED_COLOR
        )
        embed.set_footer(text=CREATOR_FOOTER)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        await self.update_queue_message(interaction)

        team2_queue = db.get_queue(team2_queue_id)
        if len(team1_queue) == 2 and len(team2_queue) == 2:
            await self.create_2v2_match(interaction.guild, team1_queue, team2_queue)

    async def create_2v2_match(self, guild, team1_queue, team2_queue):
        """Cria uma partida 2v2 e limpa as filas"""
        # Limpar as filas dos times ANTES de criar o canal
        team1_queue_id = f"{self.queue_id}_team1"
        team2_queue_id = f"{self.queue_id}_team2"

        for user_id in team1_queue + team2_queue:
            db.remove_from_queue(team1_queue_id, user_id)
            db.remove_from_queue(team2_queue_id, user_id)

        # Criar o canal de aposta
        await create_2v2_bet_channel(guild, self.mode, team1_queue, team2_queue, self.bet_value, self.mediator_fee, self.queue_id)


    @discord.ui.button(label='Time 2', style=discord.ButtonStyle.red, row=0, custom_id='persistent:join_team2')
    async def join_team2_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.is_2v2:
            await interaction.response.send_message("Este botão é exclusivo do modo 2v2.", ephemeral=True)
            return

        user_id = interaction.user.id

        if db.is_user_in_active_bet(user_id):
            await interaction.response.send_message(
                "Você já está em uma aposta ativa. Finalize ela antes de entrar em outra fila.",
                ephemeral=True
            )
            return

        team1_queue_id = f"{self.queue_id}_team1"
        team2_queue_id = f"{self.queue_id}_team2"

        team1_queue = db.get_queue(team1_queue_id)
        team2_queue = db.get_queue(team2_queue_id)

        if user_id in team2_queue:
            await interaction.response.send_message("Você já está no Time 2.", ephemeral=True)
            return

        if user_id in team1_queue:
            await interaction.response.send_message("Você já está no Time 1. Saia primeiro para entrar no Time 2.", ephemeral=True)
            return

        if len(team2_queue) >= 2:
            await interaction.response.send_message("O Time 2 já está completo.", ephemeral=True)
            return

        db.add_to_queue(team2_queue_id, user_id)
        team2_queue = db.get_queue(team2_queue_id)

        embed = discord.Embed(
            title="✅ Time 2",
            description=f"{self.mode.replace('-', ' ').title()} - {len(team2_queue)}/2",
            color=EMBED_COLOR
        )
        embed.set_footer(text=CREATOR_FOOTER)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        await self.update_queue_message(interaction)

        team1_queue = db.get_queue(team1_queue_id)
        if len(team1_queue) == 2 and len(team2_queue) == 2:
            # Limpar as filas dos times ANTES de criar o canal
            for user_id in team1_queue + team2_queue:
                db.remove_from_queue(team1_queue_id, user_id)
                db.remove_from_queue(team2_queue_id, user_id)

            await self.update_queue_message(interaction)
            await create_2v2_bet_channel(interaction.guild, self.mode, team1_queue, team2_queue, self.bet_value, self.mediator_fee, self.queue_id)


class ConfirmPaymentButton(discord.ui.View):
    def __init__(self, bet_id: str):
        super().__init__(timeout=None)
        self.bet_id = bet_id

    @discord.ui.button(label='Confirmar Pagamento', style=discord.ButtonStyle.green, emoji='💰', custom_id='persistent:confirm_payment')
    async def confirm_payment_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        bet = db.get_active_bet(self.bet_id)

        if not bet:
            await interaction.response.send_message("Esta aposta não foi encontrada.", ephemeral=True)
            return

        if bet.mediator_id == 0:
            await interaction.response.send_message("Aguarde um mediador aceitar esta aposta.", ephemeral=True)
            return

        user_id = interaction.user.id

        if user_id == bet.player1_id:
            if bet.player1_confirmed:
                await interaction.response.send_message("Você já confirmou seu pagamento.", ephemeral=True)
                return
            bet.player1_confirmed = True
            db.update_active_bet(bet)
            embed = discord.Embed(title="✅ Pagamento Confirmado", color=EMBED_COLOR)
            embed.set_footer(text=CREATOR_FOOTER)
            await interaction.response.send_message(embed=embed)

        elif user_id == bet.player2_id:
            if bet.player2_confirmed:
                await interaction.response.send_message("Você já confirmou seu pagamento.", ephemeral=True)
                return
            bet.player2_confirmed = True
            db.update_active_bet(bet)
            embed = discord.Embed(title="✅ Pagamento Confirmado", color=EMBED_COLOR)
            embed.set_footer(text=CREATOR_FOOTER)
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message("Você não é um dos jogadores desta aposta.", ephemeral=True)
            return

        if bet.is_fully_confirmed():
            embed = discord.Embed(title="✅ Pagamentos Confirmados", description="Partida liberada", color=EMBED_COLOR)
            await interaction.channel.send(embed=embed)


class PixModal(discord.ui.Modal, title='Inserir Chave PIX'):
    pix_key = discord.ui.TextInput(
        label='Chave PIX',
        placeholder='Digite sua chave PIX (CPF, telefone, email, etc)',
        required=True,
        max_length=100
    )

    def __init__(self, bet_id: str):
        super().__init__()
        self.bet_id = bet_id

    async def on_submit(self, interaction: discord.Interaction):
        bet = db.get_active_bet(self.bet_id)
        if not bet:
            await interaction.response.send_message("Aposta não encontrada.", ephemeral=True)
            return

        if bet.mediator_id != 0:
            await interaction.response.send_message("Esta aposta já tem um mediador.", ephemeral=True)
            return

        bet.mediator_id = interaction.user.id
        bet.mediator_pix = str(self.pix_key.value)
        db.update_active_bet(bet)

        player1 = await interaction.guild.fetch_member(bet.player1_id)
        player2 = await interaction.guild.fetch_member(bet.player2_id)

        embed = discord.Embed(title="Mediador Aceito", color=EMBED_COLOR)
        embed.add_field(name="Modo", value=bet.mode.replace("-", " ").title(), inline=True)
        embed.add_field(name="Jogadores", value=f"{player1.mention} vs {player2.mention}", inline=False)
        embed.add_field(name="Mediador", value=interaction.user.mention, inline=True)
        embed.add_field(name="PIX", value=f"`{bet.mediator_pix}`", inline=True)
        embed.add_field(name="Instrução", value="Envie o pagamento e clique no botão abaixo para confirmar", inline=False)
        embed.set_footer(text=CREATOR_FOOTER)

        confirm_view = ConfirmPaymentButton(self.bet_id)
        await interaction.response.send_message(embed=embed, view=confirm_view)

        channel = interaction.guild.get_channel(bet.channel_id)
        if channel:
            perms = channel.overwrites_for(interaction.user)
            perms.read_messages = True
            perms.send_messages = True
            await channel.set_permissions(interaction.user, overwrite=perms)
            await channel.send(f"{player1.mention} {player2.mention} Um mediador aceitou a aposta! ✅")


class AcceptMediationButton(discord.ui.View):
    def __init__(self, bet_id: str):
        super().__init__(timeout=None)
        self.bet_id = bet_id

    @discord.ui.button(label='Aceitar Mediação', style=discord.ButtonStyle.green, custom_id='persistent:accept_mediation')
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        bet = db.get_active_bet(self.bet_id)

        if not bet:
            await interaction.response.send_message("Aposta não encontrada.", ephemeral=True)
            return

        if bet.mediator_id != 0:
            await interaction.response.send_message("Esta aposta já tem um mediador.", ephemeral=True)
            return

        is_admin = interaction.user.guild_permissions.administrator
        has_allowed_role = discord.utils.get(interaction.user.roles, id=ALLOWED_ROLE_ID) is not None
        is_allowed_user = interaction.user.id == ALLOWED_USER_ID

        if not is_admin and not has_allowed_role and not is_allowed_user:
            await interaction.response.send_message("Apenas administradores, membros autorizados ou usuários especiais podem aceitar mediação.", ephemeral=True)
            return

        await interaction.response.send_modal(PixModal(self.bet_id))

    @discord.ui.button(label='Cancelar Aposta', style=discord.ButtonStyle.red, custom_id='persistent:cancel_bet')
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        bet = db.get_active_bet(self.bet_id)

        if not bet:
            await interaction.response.send_message("Aposta não encontrada.", ephemeral=True)
            return

        is_admin = interaction.user.guild_permissions.administrator
        has_allowed_role = discord.utils.get(interaction.user.roles, id=ALLOWED_ROLE_ID) is not None
        is_allowed_user = interaction.user.id == ALLOWED_USER_ID

        if not is_admin and not has_allowed_role and not is_allowed_user:
            await interaction.response.send_message("Apenas administradores, membros autorizados ou usuários especiais podem cancelar apostas.", ephemeral=True)
            return

        embed = discord.Embed(title="❌ Aposta Cancelada", color=EMBED_COLOR)
        embed.set_footer(text=CREATOR_FOOTER)
        await interaction.response.send_message(embed=embed)

        bet.finished_at = datetime.now().isoformat()
        db.finish_bet(bet)

        await asyncio.sleep(10)
        try:
            await interaction.channel.delete()
        except:
            pass


async def create_2v2_bet_channel(guild, mode, team1, team2, bet_value, mediator_fee, queue_id=None):
    """Cria um canal de aposta para modo 2v2"""
    for user_id in team1 + team2:
        if db.is_user_in_active_bet(user_id):
            return

    # Limpar TODAS as filas de TODOS os jogadores
    for user_id in team1 + team2:
        db.remove_from_all_queues(user_id)

    # Se queue_id foi fornecido, limpar as filas específicas do time também
    if queue_id:
        team1_queue_id = f"{queue_id}_team1"
        team2_queue_id = f"{queue_id}_team2"

        # Limpar completamente as filas do time
        data = db._load_data()
        if team1_queue_id in data.get('queues', {}):
            data['queues'][team1_queue_id] = []
        if team2_queue_id in data.get('queues', {}):
            data['queues'][team2_queue_id] = []
        if team1_queue_id in data.get('queue_timestamps', {}):
            data['queue_timestamps'][team1_queue_id] = {}
        if team2_queue_id in data.get('queue_timestamps', {}):
            data['queue_timestamps'][team2_queue_id] = {}
        db._save_data(data)

    try:
        team1_members = []
        team2_members = []

        for user_id in team1:
            member = await guild.fetch_member(user_id)
            team1_members.append(member)

        for user_id in team2:
            member = await guild.fetch_member(user_id)
            team2_members.append(member)

        category = discord.utils.get(guild.categories, name=ACTIVE_BETS_CATEGORY)
        if not category:
            category = await guild.create_category(ACTIVE_BETS_CATEGORY)

        channel_name = f"aposta-2v2-{team1_members[0].name}-{team1_members[1].name}-vs-{team2_members[0].name}-{team2_members[1].name}"

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }

        for member in team1_members + team2_members:
            overwrites[member] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await category.create_text_channel(name=channel_name, overwrites=overwrites)

        bet_id = f"2v2_{team1[0]}_{team1[1]}_{team2[0]}_{team2[1]}_{int(datetime.now().timestamp())}"

        bet = Bet(
            bet_id=bet_id,
            mode=mode,
            player1_id=team1[0],
            player2_id=team2[0],
            mediator_id=0,
            channel_id=channel.id,
            bet_value=bet_value,
            mediator_fee=mediator_fee
        )

        bet_dict = bet.to_dict()
        bet_dict['team1'] = team1
        bet_dict['team2'] = team2
        bet_dict['is_2v2'] = True

        data = db._load_data()
        data['active_bets'][bet_id] = bet_dict
        db._save_data(data)

    except Exception as e:
        if not IS_RENDER:
            print(f"Erro ao criar canal 2v2: {e}")
        return

    admin_role = discord.utils.get(guild.roles, permissions=discord.Permissions(administrator=True))
    admin_mention = admin_role.mention if admin_role else "@Administradores"

    team1_mentions = " ".join([m.mention for m in team1_members])
    team2_mentions = " ".join([m.mention for m in team2_members])

    embed = discord.Embed(title="Aposta 2v2 - Aguardando Mediador", description=admin_mention, color=EMBED_COLOR)
    embed.add_field(name="Modo", value=mode.replace("-", " ").title(), inline=True)
    embed.add_field(name="Valor/jogador", value=f"R$ {bet_value:.2f}".replace('.', ','), inline=True)
    embed.add_field(name="Taxa", value=f"R$ {mediator_fee:.2f}".replace('.', ','), inline=True)
    embed.add_field(name="Time 1", value=team1_mentions, inline=True)
    embed.add_field(name="Time 2", value=team2_mentions, inline=True)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=CREATOR_FOOTER)

    view = AcceptMediationButton(bet_id)

    all_mentions = " ".join([m.mention for m in team1_members + team2_members])
    await channel.send(content=f"{all_mentions} Aposta 2v2 criada! Aguardando mediador... {admin_mention}", embed=embed, view=view)


async def create_bet_channel(guild, mode, player1_id, player2_id, bet_value, mediator_fee):
    if db.is_user_in_active_bet(player1_id) or db.is_user_in_active_bet(player2_id):
        return

    db.remove_from_all_queues(player1_id)
    db.remove_from_all_queues(player2_id)

    try:
        player1 = await guild.fetch_member(player1_id)
        player2 = await guild.fetch_member(player2_id)

        category = discord.utils.get(guild.categories, name=ACTIVE_BETS_CATEGORY)
        if not category:
            category = await guild.create_category(ACTIVE_BETS_CATEGORY)

        channel_name = f"aposta-{player1.name}-vs-{player2.name}"
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            player1: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            player2: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }

        channel = await category.create_text_channel(name=channel_name, overwrites=overwrites)

        bet_id = f"{player1_id}_{player2_id}_{int(datetime.now().timestamp())}"
        bet = Bet(
            bet_id=bet_id,
            mode=mode,
            player1_id=player1_id,
            player2_id=player2_id,
            mediator_id=0,
            channel_id=channel.id,
            bet_value=bet_value,
            mediator_fee=mediator_fee
        )
        db.add_active_bet(bet)

        admin_role = discord.utils.get(guild.roles, permissions=discord.Permissions(administrator=True))
        admin_mention = admin_role.mention if admin_role else "@Administradores"

        embed = discord.Embed(title="Aposta - Aguardando Mediador", description=admin_mention, color=EMBED_COLOR)
        embed.add_field(name="Modo", value=mode.replace("-", " ").title(), inline=True)
        embed.add_field(name="Valor", value=f"R$ {bet_value:.2f}".replace('.', ','), inline=True)
        embed.add_field(name="Taxa", value=f"R$ {mediator_fee:.2f}".replace('.', ','), inline=True)
        embed.add_field(name="Jogadores", value=f"{player1.mention} vs {player2.mention}", inline=False)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text=CREATOR_FOOTER)

        view = AcceptMediationButton(bet_id)
        await channel.send(content=f"{player1.mention} {player2.mention} Aposta criada! Aguardando mediador... {admin_mention}", embed=embed, view=view)
    except Exception as e:
        if not IS_RENDER:
            print(f"Erro ao criar canal: {e}")


async def cleanup_expired_queues():
    """Tarefa em background que remove jogadores que ficaram muito tempo na fila"""
    await bot.wait_until_ready()
    print("🧹 Sistema de limpeza automática de filas ativado (5 minutos)")

    while not bot.is_closed():
        try:
            expired_players = db.get_expired_queue_players(timeout_minutes=5)

            if expired_players:
                for queue_id, user_ids in expired_players.items():
                    for user_id in user_ids:
                        db.remove_from_queue(queue_id, user_id)

            await asyncio.sleep(60)

        except Exception as e:
            if not IS_RENDER:
                print(f"Erro na limpeza: {e}")
            await asyncio.sleep(60)


@bot.event
async def on_ready():
    print(f'✅ Bot conectado: {bot.user}')
    print(f'📊 ID: {bot.user.id}')
    print(f'💾 RAM usada: ~60-80MB (otimizado)')

    try:
        synced = await bot.tree.sync()
        print(f'✅ {len(synced)} comandos sincronizados')
    except Exception as e:
        print(f'❌ Erro ao sincronizar comandos: {e}')

    print('📋 Registrando views persistentes...')

    bot.add_view(QueueButton(mode="1v1-misto", bet_value=0, mediator_fee=0))
    bot.add_view(QueueButton(mode="1v1-mob", bet_value=0, mediator_fee=0))
    bot.add_view(QueueButton(mode="2v2-misto", bet_value=0, mediator_fee=0))
    bot.add_view(ConfirmPaymentButton(bet_id=""))
    bot.add_view(AcceptMediationButton(bet_id=""))

    print('✅ Views persistentes registradas - Botões funcionarão para sempre!')

    bot.loop.create_task(cleanup_expired_queues())


@bot.tree.command(name="mostrar-fila", description="[MODERADOR] Criar mensagem com botão para entrar na fila")
@app_commands.describe(
    modo="Escolha o modo de jogo",
    valor="Valor da aposta",
    taxa="Taxa do mediador"
)
@app_commands.choices(modo=[
    app_commands.Choice(name="1v1 Misto", value="1v1-misto"),
    app_commands.Choice(name="1v1 Mob", value="1v1-mob"),
    app_commands.Choice(name="2v2 Misto", value="2v2-misto"),
])
async def mostrar_fila(interaction: discord.Interaction, modo: app_commands.Choice[str], valor: float, taxa: float):
    is_admin = interaction.user.guild_permissions.administrator
    has_allowed_role = discord.utils.get(interaction.user.roles, id=ALLOWED_ROLE_ID) is not None
    is_allowed_user = interaction.user.id == ALLOWED_USER_ID

    if not is_admin and not has_allowed_role and not is_allowed_user:
        await interaction.response.send_message("❌ Sem permissão", ephemeral=True)
        return

    embed = discord.Embed(title=modo.name, color=EMBED_COLOR)
    embed.add_field(name="Valor", value=f"R$ {valor:.2f}".replace('.', ','), inline=True)
    embed.add_field(name="Fila", value="Vazio", inline=True)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed)
    message = await interaction.original_response()
    view = QueueButton(modo.value, valor, taxa, message.id)
    await message.edit(embed=embed, view=view)

    queue_id = f"{modo.value}_{message.id}"
    queue_messages[queue_id] = (interaction.channel.id, message.id, modo.value, valor)

    if "2v2" in modo.value:
        queue_messages[f"{queue_id}_team1"] = (interaction.channel.id, message.id, modo.value, valor)
        queue_messages[f"{queue_id}_team2"] = (interaction.channel.id, message.id, modo.value, valor)


@bot.tree.command(name="finalizar-aposta", description="[MEDIADOR] Finalizar a aposta e declarar vencedor")
@app_commands.describe(vencedor="Mencione o jogador vencedor")
async def finalizar_aposta(interaction: discord.Interaction, vencedor: discord.Member):
    bet = db.get_bet_by_channel(interaction.channel_id)

    if not bet:
        await interaction.response.send_message("Este canal não é uma aposta ativa.", ephemeral=True)
        return

    if interaction.user.id != bet.mediator_id:
        await interaction.response.send_message("Apenas o mediador pode finalizar esta aposta.", ephemeral=True)
        return

    if vencedor.id not in [bet.player1_id, bet.player2_id]:
        await interaction.response.send_message("O vencedor deve ser um dos jogadores desta aposta.", ephemeral=True)
        return

    bet.winner_id = vencedor.id
    bet.finished_at = datetime.now().isoformat()

    player1 = await interaction.guild.fetch_member(bet.player1_id)
    player2 = await interaction.guild.fetch_member(bet.player2_id)
    loser = player1 if vencedor.id == bet.player2_id else player2

    embed = discord.Embed(title="🏆 Vencedor", description=vencedor.mention, color=EMBED_COLOR)
    embed.add_field(name="Modo", value=bet.mode.replace("-", " ").title(), inline=True)
    embed.add_field(name="Perdedor", value=loser.mention, inline=True)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed)

    db.finish_bet(bet)

    await asyncio.sleep(10)
    try:
        await interaction.channel.delete()
    except:
        pass


@bot.tree.command(name="cancelar-aposta", description="[MEDIADOR] Cancelar uma aposta em andamento")
async def cancelar_aposta(interaction: discord.Interaction):
    bet = db.get_bet_by_channel(interaction.channel_id)

    if not bet:
        await interaction.response.send_message("Este canal não é uma aposta ativa.", ephemeral=True)
        return

    if interaction.user.id != bet.mediator_id:
        await interaction.response.send_message("Apenas o mediador pode cancelar esta aposta.", ephemeral=True)
        return

    player1 = await interaction.guild.fetch_member(bet.player1_id)
    player2 = await interaction.guild.fetch_member(bet.player2_id)

    embed = discord.Embed(title="❌ Aposta Cancelada", description=f"{player1.mention} e {player2.mention}", color=EMBED_COLOR)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed)

    bet.finished_at = datetime.now().isoformat()
    db.finish_bet(bet)

    await asyncio.sleep(10)
    try:
        await interaction.channel.delete()
    except:
        pass


@bot.tree.command(name="historico", description="Ver o histórico de apostas")
async def historico(interaction: discord.Interaction):
    history = db.get_bet_history()

    if not history:
        await interaction.response.send_message("Ainda não há histórico de apostas.", ephemeral=True)
        return

    embed = discord.Embed(title="Histórico de Apostas", description=f"Total de apostas: {len(history)}", color=EMBED_COLOR)

    for bet in history[-10:]:
        winner_mention = f"<@{bet.winner_id}>" if bet.winner_id else "Cancelada"
        embed.add_field(
            name=f"{bet.mode.replace('-', ' ').title()}",
            value=(
                f"Jogadores: <@{bet.player1_id}> vs <@{bet.player2_id}>\n"
                f"Vencedor: {winner_mention}\n"
                f"Data: {bet.finished_at[:10] if bet.finished_at else 'N/A'}"
            ),
            inline=False
        )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="minhas-apostas", description="Ver suas apostas ativas")
async def minhas_apostas(interaction: discord.Interaction):
    user_id = interaction.user.id
    active_bets = db.get_all_active_bets()

    user_bets = [bet for bet in active_bets.values() 
                 if bet.player1_id == user_id or bet.player2_id == user_id]

    if not user_bets:
        await interaction.response.send_message("Você não tem apostas ativas no momento.", ephemeral=True)
        return

    embed = discord.Embed(title="Suas Apostas Ativas", description=f"Você tem {len(user_bets)} aposta(s) ativa(s)", color=EMBED_COLOR)

    for bet in user_bets:
        channel = f"<#{bet.channel_id}>"
        status = "Confirmada" if (
            (user_id == bet.player1_id and bet.player1_confirmed) or 
            (user_id == bet.player2_id and bet.player2_confirmed)
        ) else "Aguardando confirmação"

        embed.add_field(
            name=f"{bet.mode.replace('-', ' ').title()}",
            value=f"Canal: {channel}\nStatus: {status}",
            inline=False
        )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="sair-todas-filas", description="Sair de todas as filas em que você está")
async def sair_todas_filas(interaction: discord.Interaction):
    user_id = interaction.user.id
    db.remove_from_all_queues(user_id)

    embed = discord.Embed(
        title="✅ Removido de todas as filas",
        description="Você foi removido de todas as filas. Agora você pode entrar novamente.",
        color=EMBED_COLOR
    )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="desbugar-filas", description="[ADMIN] Cancelar todas as apostas ativas e limpar filas")
async def desbugar_filas(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("Apenas administradores podem usar este comando.", ephemeral=True)
        return

    active_bets = db.get_all_active_bets()

    if not active_bets:
        await interaction.response.send_message("Não há apostas ativas para cancelar.", ephemeral=True)
        return

    await interaction.response.defer()

    deleted_channels = 0
    cancelled_bets = 0

    for bet_id, bet in list(active_bets.items()):
        try:
            channel = interaction.guild.get_channel(bet.channel_id)
            if channel:
                await channel.delete()
                deleted_channels += 1
        except:
            pass

        bet.finished_at = datetime.now().isoformat()
        db.finish_bet(bet)
        cancelled_bets += 1

    data = db._load_data()
    data['queues'] = {}
    data['queue_timestamps'] = {}
    db._save_data(data)

    embed = discord.Embed(title="Sistema Desbugado", description="Todas as apostas ativas foram canceladas e as filas limpas.", color=EMBED_COLOR)
    embed.add_field(name="Apostas Canceladas", value=str(cancelled_bets), inline=True)
    embed.add_field(name="Canais Deletados", value=str(deleted_channels), inline=True)
    embed.add_field(name="Filas Limpas", value="Todas", inline=True)
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text=f"{CREATOR_FOOTER} | Executado por {interaction.user.name}")

    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="ajuda", description="Ver todos os comandos disponíveis")
async def ajuda(interaction: discord.Interaction):
    embed = discord.Embed(title="NZ Apostado - Comandos", description="Sistema de apostas profissional", color=EMBED_COLOR)

    embed.add_field(
        name="Comandos para Jogadores",
        value=(
            "`/minhas-apostas` - Ver suas apostas ativas\n"
            "`/historico` - Ver histórico de apostas\n"
            "`/sair-todas-filas` - Sair de todas as filas"
        ),
        inline=False
    )

    embed.add_field(
        name="Comandos para Mediadores/Moderadores",
        value=(
            "`/mostrar-fila` - Criar mensagem com botão para entrar na fila\n"
            "`/finalizar-aposta` - Finalizar aposta e declarar vencedor\n"
            "`/cancelar-aposta` - Cancelar uma aposta\n"
            "`/desbugar-filas` - [ADMIN] Cancelar todas apostas e limpar filas"
        ),
        inline=False
    )

    embed.add_field(
        name="Como Funciona",
        value=(
            "1. Moderadores criam filas com `/mostrar-fila`\n"
            "2. Clique no botão 'Entrar na Fila' da mensagem\n"
            "3. Quando encontrar outro jogador, um canal privado será criado\n"
            "4. Envie o valor da aposta para o mediador\n"
            "5. Confirme com o botão 'Confirmar Pagamento'\n"
            "6. Jogue a partida\n"
            "7. O mediador declara o vencedor com `/finalizar-aposta`"
        ),
        inline=False
    )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    embed.set_footer(text=CREATOR_FOOTER)

    await interaction.response.send_message(embed=embed)


token = os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN") or ""
if not token:
    raise Exception("Configure DISCORD_TOKEN nas variáveis de ambiente")

bot.run(token)