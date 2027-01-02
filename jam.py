"""Game jams: inscrição, contagem regressiva, tema e equipes."""
import logging
import math
import random
import time
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands, tasks

import dados
from conteudo import TEMAS

log = logging.getLogger("lajezinho.jam")
BRASILIA = timezone(timedelta(hours=-3))
AVISOS = {24: "⏰ Faltam menos de **24 horas**", 1: "🔥 Última **hora**", 0: "🏁 **Tempo esgotado!** Parabéns a todos"}


def jam_atual(guild_id: int) -> dict | None:
    return dados.secao("jams").get(str(guild_id))


def painel(jam: dict) -> discord.Embed:
    fim = int(jam["fim"])
    embed = discord.Embed(
        title=f"🎮 {jam['nome']}",
        description=f"**Entrega:** <t:{fim}:f> (<t:{fim}:R>)\n**Tema:** {jam['tema'] or 'ainda não sorteado'}",
        color=discord.Color.purple(),
    )
    embed.add_field(name="Participantes", value=str(len(jam["participantes"])))
    for i, equipe in enumerate(jam["equipes"][:20], 1):
        embed.add_field(name=f"Equipe {i}", value="\n".join(f"<@{p}>" for p in equipe))
    return embed


class BotoesJam(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def inscrever(self, interaction: discord.Interaction, entrar: bool):
        jam = jam_atual(interaction.guild_id)
        if jam is None or interaction.message.created_at.timestamp() < jam["criada"] - 60:
            await interaction.response.send_message("Esta jam já terminou.", ephemeral=True)
            return
        pessoas, eu = jam["participantes"], interaction.user.id
        if entrar and eu not in pessoas:
            pessoas.append(eu)
        elif not entrar and eu in pessoas:
            pessoas.remove(eu)
            jam["equipes"] = [e for e in ([p for p in eq if p != eu] for eq in jam["equipes"]) if e]
        dados.salvar()
        await interaction.response.edit_message(embed=painel(jam))
        await interaction.followup.send(
            "✅ Inscrição confirmada!" if entrar else "👋 Você saiu da jam.", ephemeral=True
        )

    @discord.ui.button(label="Participar", emoji="🕹️", style=discord.ButtonStyle.success, custom_id="jam:entrar")
    async def entrar(self, interaction: discord.Interaction, _button):
        await self.inscrever(interaction, True)

    @discord.ui.button(label="Sair", style=discord.ButtonStyle.secondary, custom_id="jam:sair")
    async def sair(self, interaction: discord.Interaction, _button):
        await self.inscrever(interaction, False)


class SemJam(commands.CommandError):
    pass


class Jam(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(BotoesJam())
        self.lembretes.start()

    async def cog_unload(self):
        self.lembretes.cancel()

    def exigir(self, ctx: commands.Context) -> dict:
        jam = jam_atual(ctx.guild.id)
        if jam is None:
            raise SemJam
        return jam

    async def cog_command_error(self, ctx: commands.Context, erro: Exception):
        if isinstance(erro, SemJam):
            await ctx.send("🎮 Nenhuma jam no momento. A equipe cria uma com `!jam criar`.")

    async def mostrar(self, ctx: commands.Context, jam: dict, texto: str | None = None):
        await ctx.send(texto, embed=painel(jam), view=BotoesJam())

    @commands.group(invoke_without_command=True)
    async def jam(self, ctx: commands.Context):
        """Mostra a game jam atual, com inscrição e contagem."""
        await self.mostrar(ctx, self.exigir(ctx))

    @jam.command(usage="<dd/mm/aaaa> <hh:mm> <nome>")
    @commands.has_permissions(manage_threads=True)
    async def criar(self, ctx: commands.Context, data: str, hora: str, *, nome: str):
        """Cria uma jam com data e hora de entrega (equipe)."""
        if jam_atual(ctx.guild.id):
            await ctx.send("⚠️ Já existe uma jam. Use `!jam encerrar` antes de criar outra.")
            return
        try:
            fim = datetime.strptime(f"{data} {hora}", "%d/%m/%Y %H:%M").replace(tzinfo=BRASILIA).timestamp()
        except ValueError:
            raise commands.BadArgument from None
        agora = time.time()
        if fim <= agora:
            await ctx.send("⚠️ Essa data já passou.")
            return
        jam = {
            "nome": nome[:200],
            "fim": fim,
            "criada": agora,
            "canal": ctx.channel.id,
            "tema": None,
            "participantes": [],
            "equipes": [],
            "avisos": [h for h in AVISOS if fim - agora <= h * 3600],
        }
        dados.secao("jams")[str(ctx.guild.id)] = jam
        dados.salvar()
        await self.mostrar(ctx, jam, "📣 Nova game jam! Inscreva-se no botão.")

    @jam.command()
    @commands.has_permissions(manage_threads=True)
    async def tema(self, ctx: commands.Context):
        """Sorteia o tema (equipe)."""
        jam = self.exigir(ctx)
        jam["tema"] = random.choice([t for t in TEMAS if t != jam["tema"]] or TEMAS)
        dados.salvar()
        await ctx.send(f"🎲 O tema é... **{jam['tema']}**!")

    @jam.command(usage="[pessoas por equipe]")
    @commands.has_permissions(manage_threads=True)
    async def equipes(self, ctx: commands.Context, tamanho: commands.Range[int, 1, 20] = 4):
        """Sorteia as equipes entre os inscritos (equipe)."""
        jam = self.exigir(ctx)
        pessoas = jam["participantes"][:]
        if not pessoas:
            await ctx.send("⚠️ Ninguém se inscreveu ainda.")
            return
        random.shuffle(pessoas)
        quantas = math.ceil(len(pessoas) / tamanho)
        jam["equipes"] = [pessoas[i::quantas] for i in range(quantas)]
        dados.salvar()
        await self.mostrar(ctx, jam, "👥 Equipes sorteadas!")

    @jam.command()
    @commands.has_permissions(manage_threads=True)
    async def encerrar(self, ctx: commands.Context):
        """Encerra a jam atual (equipe)."""
        jam = self.exigir(ctx)
        del dados.secao("jams")[str(ctx.guild.id)]
        dados.salvar()
        await ctx.send("🏁 Jam encerrada. Obrigado a todos!", embed=painel(jam))

    @tasks.loop(minutes=1)
    async def lembretes(self):
        for jam in list(dados.secao("jams").values()):
            restante = jam["fim"] - time.time()
            pendentes = [h for h in AVISOS if h not in jam["avisos"] and restante <= h * 3600]
            if not pendentes:
                continue
            jam["avisos"] += pendentes
            dados.salvar()
            canal = self.bot.get_channel(jam["canal"])
            if canal is None:
                continue
            try:
                await canal.send(f"{AVISOS[min(pendentes)]} na **{jam['nome']}**! Entrega: <t:{int(jam['fim'])}:f>")
            except discord.HTTPException:
                log.exception("Não consegui enviar o lembrete da jam")

    @lembretes.before_loop
    async def _esperar(self):
        await self.bot.wait_until_ready()
