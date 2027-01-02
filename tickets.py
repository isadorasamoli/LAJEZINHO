"""Tickets: abertura, conversa com a IA, botões, mentores e ranking."""
import asyncio
import base64
import logging
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands, tasks

import config
import dados
import ia
from conteudo import AREAS

log = logging.getLogger("lajezinho.tickets")

SEGUNDOS_ENTRE_TICKETS = 30
SEGUNDOS_ENTRE_CHAMADOS = 600
ESPERA_MENSAGENS = 3  # junta mensagens enviadas em sequência
MAX_IMAGENS = 2
MAX_BYTES_IMAGEM = 5_000_000
TITULO = "🎮 Atendimento inicial"
MARCA_IA = "🤖 "
BRASILIA = timezone(timedelta(hours=-3))

BOAS_VINDAS = (
    "Seu ticket foi registrado! **Escolha a área nos botões abaixo** para ver "
    "dicas rápidas enquanto a equipe não chega."
)
PROXIMOS_PASSOS = (
    "• Escolha a **área** para ver dicas e avisar os mentores certos.\n"
    "• Envie prints, logs de erro ou arte aqui neste tópico.\n"
    "• Use **Chamar mentor** para falar com uma pessoa e **Resolvido** para encerrar."
)


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def eh_canal_suporte(canal) -> bool:
    """Aceita o ID ou parte do nome (ex.: 'suporte' reconhece '🎫-suporte')."""
    return isinstance(canal, discord.TextChannel) and (
        str(canal.id) == config.CANAL_SUPORTE or config.CANAL_SUPORTE in canal.name.lower()
    )


def eh_equipe(membro, canal) -> bool:
    return isinstance(membro, discord.Member) and (
        canal.permissions_for(membro).manage_threads
        or any(cargo.id in config.CARGOS for cargo in membro.roles)
    )


async def mensagem_inicial(topico: discord.Thread) -> discord.Message | None:
    """O tópico tem o mesmo ID da mensagem que o originou."""
    try:
        return await topico.parent.fetch_message(topico.id)
    except (discord.HTTPException, AttributeError):  # mensagem ou canal apagado
        return None


async def ler_imagens(mensagens: list[discord.Message]) -> list[str]:
    anexos = [
        a
        for m in mensagens
        for a in m.attachments
        if (a.content_type or "").split(";")[0] in ("image/png", "image/jpeg", "image/webp")
        and a.size <= MAX_BYTES_IMAGEM
    ]
    imagens = []
    for anexo in anexos[-MAX_IMAGENS:]:
        try:
            conteudo = base64.b64encode(await anexo.read()).decode()
        except discord.HTTPException:
            continue
        imagens.append(f"data:{anexo.content_type.split(';')[0]};base64,{conteudo}")
    return imagens


def texto_para_ia(mensagem: discord.Message) -> str:
    return cortar(mensagem.clean_content.strip(), 1000) or "(enviou um anexo)"


# --- Mentores -----------------------------------------------------------------
_chamados: dict[tuple[int, int], float] = {}


def pode_chamar(topico_id: int, cargo: int) -> bool:
    """Evita avisar o mesmo cargo várias vezes seguidas no mesmo ticket."""
    agora = time.monotonic()
    ultimo = _chamados.get((topico_id, cargo))
    if ultimo is not None and agora - ultimo < SEGUNDOS_ENTRE_CHAMADOS:
        return False
    _chamados[topico_id, cargo] = agora
    return True


def so_cargo(cargo: int) -> discord.AllowedMentions:
    return discord.AllowedMentions(everyone=False, users=False, roles=[discord.Object(cargo)])


# --- Encerramento e pontos ----------------------------------------------------
async def encerrar(topico: discord.Thread, quem, ajudou=None) -> None:
    aviso = f"🔒 Ticket resolvido e fechado por {quem.mention}."
    if ajudou:
        pontos = dados.secao("pontos").setdefault(str(topico.guild.id), [])
        inicial = await mensagem_inicial(topico)
        dono = inicial.author.id if inicial else None
        if ajudou.bot or ajudou.id == dono:
            aviso += " Ninguém pontuou: escolha outra pessoa, não o bot nem quem abriu o ticket."
        elif not any(p["ticket"] == topico.id for p in pontos):
            pontos.append({"quem": ajudou.id, "ticket": topico.id, "quando": time.time()})
            dados.salvar()
            aviso += f" 🏆 +1 ponto para {ajudou.mention}!"
    await topico.send(aviso)
    await topico.edit(locked=True, archived=True)


def texto_ranking(guild_id: int, dias: int | None = None) -> str:
    desde = time.time() - dias * 86400 if dias else 0
    pontos = dados.secao("pontos").get(str(guild_id), [])
    placar = Counter(p["quem"] for p in pontos if p["quando"] >= desde).most_common(10)
    medalhas = ["🥇", "🥈", "🥉"] + ["▫️"] * 7
    return "\n".join(f"{m} <@{quem}>: **{n}**" for m, (quem, n) in zip(medalhas, placar))


class QuemAjudou(discord.ui.View):
    """Pergunta particular mostrada antes de fechar o ticket."""

    def __init__(self):
        super().__init__(timeout=180)

    async def fechar(self, interaction: discord.Interaction, ajudou=None):
        self.stop()
        await interaction.response.edit_message(content="Obrigado! Fechando o ticket.", view=None)
        await encerrar(interaction.channel, interaction.user, ajudou)

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Quem ajudou você?")
    async def escolher(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        await self.fechar(interaction, select.values[0])

    @discord.ui.button(label="Ninguém em especial", style=discord.ButtonStyle.secondary)
    async def ninguem(self, interaction: discord.Interaction, _button):
        await self.fechar(interaction)


# --- Botões do ticket ---------------------------------------------------------
class BotaoArea(discord.ui.Button):
    def __init__(self, chave: str):
        emoji, nome, _ = AREAS[chave]
        super().__init__(label=nome, emoji=emoji, custom_id=f"area:{chave}")
        self.chave = chave

    async def callback(self, interaction: discord.Interaction):
        emoji, nome, dicas = AREAS[self.chave]
        mensagem = interaction.message
        if mensagem.embeds:
            embed = mensagem.embeds[0].copy()
            embed.clear_fields()
            embed.add_field(name="Área", value=f"{emoji} {nome}", inline=False)
            embed.add_field(name="📌 Próximos passos", value=PROXIMOS_PASSOS, inline=False)
            await interaction.response.edit_message(embed=embed)
        else:
            await interaction.response.defer()
        await interaction.followup.send(f"**{emoji} {nome}**\n{dicas}", ephemeral=True)

        cargo = config.CARGOS_AREA[self.chave]
        if cargo and pode_chamar(interaction.channel_id, cargo):
            await interaction.channel.send(
                f"{emoji} <@&{cargo}>, chegou um ticket de **{nome}**.", allowed_mentions=so_cargo(cargo)
            )


class BotoesTicket(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # continua valendo após reiniciar o bot
        for chave in AREAS:
            self.add_item(BotaoArea(chave))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # A saudação menciona quem abriu o ticket
        dono = interaction.user.id in [u.id for u in interaction.message.mentions]
        if dono or eh_equipe(interaction.user, interaction.channel):
            return True
        await interaction.response.send_message(
            "⚠️ Só quem abriu o ticket ou a equipe pode usar estes botões.", ephemeral=True
        )
        return False

    @discord.ui.button(
        label="Chamar mentor", emoji="🙋", style=discord.ButtonStyle.primary, custom_id="ticket:mentor", row=4
    )
    async def mentor(self, interaction: discord.Interaction, _button):
        embeds = interaction.message.embeds
        area = next((f.value for e in embeds for f in e.fields if f.name == "Área"), "")
        cargo = next(
            (config.CARGOS_AREA[c] for c, (_, nome, _) in AREAS.items() if area.endswith(nome)), None
        ) or config.CARGO_MENTORES
        if not cargo:
            resposta = "⚠️ Nenhum cargo de mentor foi configurado. Fale com a diretoria."
        elif not pode_chamar(interaction.channel_id, cargo):
            resposta = "👍 Os mentores já foram avisados há pouco. Aguarde só mais um pouquinho!"
        else:
            await interaction.response.send_message(
                f"🙋 <@&{cargo}>, {interaction.user.mention} pediu a ajuda de uma pessoa aqui.",
                allowed_mentions=so_cargo(cargo),
            )
            return
        await interaction.response.send_message(resposta, ephemeral=True)

    @discord.ui.button(
        label="Resolvido", emoji="✅", style=discord.ButtonStyle.success, custom_id="ticket:resolvido", row=4
    )
    async def resolvido(self, interaction: discord.Interaction, _button):
        if not interaction.app_permissions.manage_threads:
            texto, view = "⚠️ Preciso da permissão **Gerenciar Tópicos** para fechar o ticket.", discord.utils.MISSING
        else:
            texto, view = "Que bom! Quem ajudou ganha 1 ponto no ranking:", QuemAjudou()
        await interaction.response.send_message(texto, view=view, ephemeral=True)


# --- Cog ----------------------------------------------------------------------
class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.limite = commands.CooldownMapping.from_cooldown(
            1, SEGUNDOS_ENTRE_TICKETS, commands.BucketType.user
        )
        self.ultima: dict[int, int] = {}  # tópico -> mensagem mais recente
        self.com_mentor: set[int] = set()  # tópicos em que a IA já parou
        self.avisados: set[int] = set()  # tópicos avisados de que a IA falhou

    async def cog_load(self):
        self.bot.add_view(BotoesTicket())
        if config.CANAL_RANKING:
            self.resumo_semanal.start()

    async def cog_unload(self):
        self.resumo_semanal.cancel()

    async def receber(self, message: discord.Message):
        """Recebe toda mensagem que não é comando."""
        canal = message.channel
        if isinstance(canal, discord.Thread):
            if canal.owner_id == self.bot.user.id and eh_canal_suporte(canal.parent):
                await self.continuar(message)
        elif eh_canal_suporte(canal):
            if self.limite.update_rate_limit(message):
                await message.reply(
                    "⏳ Você acabou de abrir um ticket. Continue a conversa no tópico dele!", delete_after=10
                )
            else:
                await self.abrir(message)

    async def abrir(self, message: discord.Message):
        autor = message.author
        resumo = cortar(" ".join(message.clean_content.split()) or "Anexo", 40)
        topico = await message.create_thread(
            name=cortar(f"🎫 {autor.display_name} - {resumo}", 100), auto_archive_duration=1440
        )
        log.info("Ticket %s aberto", topico.id)

        async with topico.typing():
            resposta = await ia.responder(
                [{"role": "user", "content": texto_para_ia(message)}], await ler_imagens([message])
            )

        saudacao = f"👋 Olá {autor.mention}, este é o seu ticket!"
        mencoes = discord.AllowedMentions(everyone=False, roles=False, users=[autor])
        if config.CARGO_MENTORES:
            saudacao += f" <@&{config.CARGO_MENTORES}>, temos um novo atendimento."
            mencoes.roles = [discord.Object(config.CARGO_MENTORES)]
            pode_chamar(topico.id, config.CARGO_MENTORES)

        embed = discord.Embed(
            title=TITULO, description=cortar(resposta or BOAS_VINDAS, 4096), color=discord.Color.blurple()
        )
        embed.add_field(name="📌 Próximos passos", value=PROXIMOS_PASSOS, inline=False)
        embed.set_footer(
            text="Resposta gerada por IA, pode conter erros" if resposta else "Liga Acadêmica de Jogos Eletrônicos"
        )
        try:
            await topico.send(saudacao, embed=embed, view=BotoesTicket(), allowed_mentions=mencoes)
        except discord.Forbidden:  # sem a permissão "Inserir Links"
            texto = f"{saudacao}\n\n{cortar(resposta or BOAS_VINDAS, 1300)}\n\n{PROXIMOS_PASSOS}"
            await topico.send(cortar(texto, 2000), view=BotoesTicket(), allowed_mentions=mencoes)

    async def continuar(self, message: discord.Message):
        """A IA responde a quem abriu o ticket até alguém da equipe entrar."""
        topico = message.channel
        if not config.IA_ATIVA or topico.id in self.com_mentor:
            return
        self.ultima[topico.id] = message.id
        await asyncio.sleep(ESPERA_MENSAGENS)
        if self.ultima.get(topico.id) != message.id:
            return  # chegou outra mensagem; ela será respondida junto com esta
        del self.ultima[topico.id]

        inicial = await mensagem_inicial(topico)
        if inicial is None:
            return
        dono = inicial.author
        if message.author.id != dono.id:
            if eh_equipe(message.author, topico):
                self.com_mentor.add(topico.id)
            return
        historico = [m async for m in topico.history(limit=100)][::-1]
        if await self.mentor_presente(topico, historico, dono):
            self.com_mentor.add(topico.id)
            return

        conversa = [{"role": "user", "content": texto_para_ia(inicial)}]
        novas = []  # mensagens do dono ainda sem resposta
        for m in historico:
            if m.type not in (discord.MessageType.default, discord.MessageType.reply):
                continue
            if m.author.id == self.bot.user.id:
                if m.embeds and m.embeds[0].title == TITULO:
                    texto = m.embeds[0].description or ""
                elif m.content.startswith(MARCA_IA):
                    texto = m.content.removeprefix(MARCA_IA)
                else:
                    continue  # avisos do bot não fazem parte da conversa
                conversa.append({"role": "assistant", "content": cortar(texto, 1000)})
                novas = []
            elif m.author.id == dono.id and not m.content.startswith("!"):
                conversa.append({"role": "user", "content": texto_para_ia(m)})
                novas.append(m)
            elif not m.author.bot and m.content:
                conversa.append({"role": "user", "content": f"[outro membro] {texto_para_ia(m)}"})

        async with topico.typing():
            imagens = await ler_imagens(novas)
            recentes = conversa[-5:] if imagens else conversa[-10:]
            if recentes[-1]["role"] != "user":
                return
            resposta = await ia.responder(recentes, imagens)
        if topico.id in self.com_mentor:
            return  # um mentor entrou enquanto a IA pensava
        if resposta:
            self.avisados.discard(topico.id)
            await topico.send(cortar(MARCA_IA + resposta, 2000), allowed_mentions=discord.AllowedMentions.none())
        elif topico.id not in self.avisados:
            self.avisados.add(topico.id)
            await topico.send("🔌 A IA está indisponível agora. Use o botão **Chamar mentor** no início do ticket.")

    async def mentor_presente(self, topico, historico, dono) -> bool:
        outros = {m.author.id: m.author for m in historico if not m.author.bot and m.author.id != dono.id}
        for autor in outros.values():
            if not isinstance(autor, discord.Member):  # o histórico nem sempre traz os cargos
                try:
                    autor = await topico.guild.fetch_member(autor.id)
                except discord.HTTPException:
                    continue
            if eh_equipe(autor, topico):
                return True
        return False

    @commands.command(aliases=["fecharticket", "close"], usage="[@quem ajudou]")
    async def fechar(self, ctx: commands.Context, ajudou: discord.Member | None = None):
        """Encerra o ticket e dá um ponto a quem ajudou."""
        topico = ctx.channel
        if not isinstance(topico, discord.Thread) or topico.owner_id != self.bot.user.id:
            await ctx.send("⚠️ Use este comando dentro de um ticket.", delete_after=5)
            return
        if not eh_equipe(ctx.author, topico):
            inicial = await mensagem_inicial(topico)
            if inicial is None or inicial.author.id != ctx.author.id:
                await ctx.send("⚠️ Só quem abriu o ticket ou a equipe pode fechá-lo.", delete_after=5)
                return
        if not ctx.bot_permissions.manage_threads:
            await ctx.send("⚠️ Preciso da permissão **Gerenciar Tópicos** para fechar o ticket.")
            return
        await encerrar(topico, ctx.author, ajudou)

    @commands.command()
    async def ranking(self, ctx: commands.Context):
        """Mostra quem mais ajudou nos tickets."""
        embed = discord.Embed(title="🏆 Ranking de ajuda", color=discord.Color.gold())
        embed.add_field(name="Últimos 7 dias", value=texto_ranking(ctx.guild.id, 7) or "Ninguém ainda")
        embed.add_field(name="Geral", value=texto_ranking(ctx.guild.id) or "Ninguém ainda")
        await ctx.send(embed=embed)

    @tasks.loop(minutes=10)
    async def resumo_semanal(self):
        """Publica o ranking toda segunda, a partir das 9h de Brasília."""
        semana = (datetime.now(BRASILIA) - timedelta(hours=9)).strftime("%G-%V")
        resumo = dados.secao("resumo")
        anterior = resumo.get("semana")
        if anterior == semana:
            return
        resumo["semana"] = semana
        dados.salvar()
        canal = self.bot.get_channel(config.CANAL_RANKING)
        if anterior is None or canal is None:
            return
        if texto := texto_ranking(canal.guild.id, 7):
            embed = discord.Embed(
                title="🏆 Quem mais ajudou na semana", description=texto, color=discord.Color.gold()
            )
            try:
                await canal.send(embed=embed)
            except discord.HTTPException:
                log.exception("Não consegui publicar o ranking semanal")

    @resumo_semanal.before_loop
    async def _esperar(self):
        await self.bot.wait_until_ready()
