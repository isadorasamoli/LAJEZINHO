"""Bot da Liga Acadêmica de Jogos Eletrônicos.

conteudo.py  textos que você pode editar (FAQ, dicas, temas)
tickets.py   suporte, mentores e ranking
jam.py       game jams
ia.py        conversa com a IA
"""
import logging

import discord
from aiohttp import web
from discord.ext import commands

import config
from conteudo import FAQ
from jam import Jam, SemJam
from tickets import Tickets, cortar, eh_canal_suporte

log = logging.getLogger("lajezinho")


class Lajezinho(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True  # habilite também no Developer Portal
        super().__init__(
            command_prefix="!",
            intents=intents,
            case_insensitive=True,
            help_command=None,
            activity=discord.Activity(type=discord.ActivityType.watching, name="dúvidas no #suporte"),
            # Nenhuma mensagem menciona @everyone ou cargos sem querer
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
        )
        self.site = None

    async def setup_hook(self):
        await self.add_cog(Tickets(self))
        await self.add_cog(Jam(self))

        # Página que o Render e os monitores de uptime consultam
        app = web.Application()
        app.router.add_get("/", self.saude)
        app.router.add_get("/health", self.saude)
        self.site = web.AppRunner(app, access_log=None)
        await self.site.setup()
        try:
            await web.TCPSite(self.site, "0.0.0.0", config.PORT).start()
        except OSError as erro:
            log.warning("Porta %s indisponível; seguindo sem a página web: %s", config.PORT, erro)

    async def saude(self, _request):
        return web.json_response({"status": "online" if self.is_ready() else "conectando"})

    async def close(self):
        if self.site:
            await self.site.cleanup()
        await super().close()

    async def on_ready(self):
        modelo = config.IA_MODELO if config.IA_ATIVA else "desligada"
        log.info("Conectado como %s | canal: %s | IA: %s", self.user, config.CANAL_SUPORTE, modelo)

    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        # "!ping" é comando; "!!! socorro" continua sendo um pedido de ajuda
        if message.content[:1] == "!" and message.content[1:2].isalpha():
            await self.process_commands(message)
            return
        # Ignora avisos do sistema, como mensagem fixada
        if message.type not in (discord.MessageType.default, discord.MessageType.reply):
            return
        try:
            await self.get_cog("Tickets").receber(message)
        except discord.Forbidden:
            log.error("Faltam permissões no canal %s. Use !diagnostico.", message.channel.id)
            try:
                await message.channel.send(
                    f"⚠️ {message.author.mention}, não consegui atender seu ticket: "
                    "faltam permissões para o bot. Avise a diretoria."
                )
            except discord.HTTPException:
                pass
        except discord.HTTPException:
            log.exception("Erro ao atender ticket")

    async def on_command_error(self, ctx: commands.Context, erro: commands.CommandError):
        if isinstance(erro, SemJam):
            return  # já respondido em jam.py
        if isinstance(erro, commands.CommandNotFound):
            aviso = "🤔 Não conheço esse comando. Veja a lista com `!ajuda`."
        elif isinstance(erro, commands.MissingPermissions):
            aviso = "⚠️ Só a equipe pode usar esse comando."
        elif isinstance(erro, commands.UserInputError):
            aviso = f"⚠️ Use assim: `!{ctx.command.qualified_name} {ctx.command.usage or ctx.command.signature}`"
        else:
            log.error("Erro no comando %s", ctx.command, exc_info=erro)
            aviso = "❌ Algo deu errado. Tente de novo ou use `!diagnostico`."
        try:
            await ctx.send(aviso, delete_after=15)
        except discord.HTTPException:
            pass


bot = Lajezinho()


# --- Comandos gerais ----------------------------------------------------------
@bot.command(aliases=["help", "comandos"])
async def ajuda(ctx: commands.Context):
    """Lista os comandos."""
    comandos = sorted(bot.walk_commands(), key=lambda c: c.qualified_name)
    linhas = [f"`{f'!{c.qualified_name} {c.usage or ""}'.strip()}` - {c.short_doc}" for c in comandos]
    await ctx.send("**Comandos do bot**\n" + "\n".join(linhas))


@bot.command(aliases=["teste"])
async def ping(ctx: commands.Context):
    """Mostra se o bot está respondendo."""
    await ctx.send(f"🏓 Pong! Latência: `{bot.latency * 1000:.0f}ms`")


@bot.command(usage="[assunto]")
async def faq(ctx: commands.Context, *, assunto: str = ""):
    """Informações e links da Liga."""
    topicos = {nome: texto for nome, texto in FAQ.items() if texto}
    busca = assunto.strip().lower()
    achados = {n: t for n, t in topicos.items() if busca in n.lower()} or topicos
    embed = discord.Embed(title="📚 FAQ da Liga", color=discord.Color.teal())
    for nome, texto in list(achados.items())[:5]:
        embed.add_field(name=nome, value=cortar(texto, 1024), inline=False)
    if len(achados) > 5:
        embed.set_footer(text="Mais assuntos: " + cortar(", ".join(list(achados)[5:]), 500))
    await ctx.send(embed=embed)


@bot.command()
async def diagnostico(ctx: commands.Context):
    """Confere o canal, os cargos e as permissões do bot."""
    canal = ctx.channel.parent if isinstance(ctx.channel, discord.Thread) else ctx.channel
    perms = ctx.bot_permissions
    itens = {
        "Este é o canal de suporte": eh_canal_suporte(canal),
        "Criar tópicos públicos": perms.create_public_threads,
        "Enviar mensagens em tópicos": perms.send_messages_in_threads,
        "Gerenciar tópicos (para fechar tickets)": perms.manage_threads,
        "Ver histórico de mensagens": perms.read_message_history,
        "Inserir links": perms.embed_links,
        "IA configurada": config.IA_ATIVA,
    }
    for cargo_id in config.CARGOS:
        cargo = ctx.guild.get_role(cargo_id)
        nome = f"Mencionar o cargo {cargo.name}" if cargo else f"Cargo {cargo_id} existe"
        itens[nome] = bool(cargo and (cargo.mentionable or perms.mention_everyone))
    linhas = [f"{'✅' if ok else '❌'} {nome}" for nome, ok in itens.items()]
    await ctx.send("📊 **Diagnóstico**\n" + "\n".join(linhas))


TIPOS_STATUS = {
    "jogando": discord.ActivityType.playing,
    "assistindo": discord.ActivityType.watching,
    "ouvindo": discord.ActivityType.listening,
    "competindo": discord.ActivityType.competing,
}


@bot.command(aliases=["mudarstatus", "setstatus"], usage=f"<{'|'.join(TIPOS_STATUS)}> <texto>")
@commands.has_permissions(administrator=True)
async def status(ctx: commands.Context, tipo: str, *, texto: str):
    """Muda o status do bot (administradores)."""
    if tipo.lower() not in TIPOS_STATUS:
        raise commands.BadArgument
    await bot.change_presence(
        activity=discord.Activity(type=TIPOS_STATUS[tipo.lower()], name=cortar(texto, 128))
    )
    await ctx.send(f"✅ Status atualizado: **{tipo.capitalize()} {texto}**")


def main():
    discord.utils.setup_logging()
    if not config.DISCORD_TOKEN:
        raise SystemExit("Falta configurar DISCORD_TOKEN no arquivo .env")
    try:
        bot.run(config.DISCORD_TOKEN, log_handler=None)
    except discord.LoginFailure:
        raise SystemExit("O Discord recusou o DISCORD_TOKEN. Confira o valor no .env")
    except discord.PrivilegedIntentsRequired:
        raise SystemExit("Ative 'Message Content Intent' no Discord Developer Portal > Bot")


if __name__ == "__main__":
    main()
