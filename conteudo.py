"""Textos do bot. Edite à vontade e reinicie o bot para valer."""

# Informações da Liga. O !faq mostra e a IA usa nas respostas.
# Tópicos vazios ficam escondidos; crie outros se quiser.
FAQ = {
    "Regras": "",
    "Horários": "",
    "Projetos": "",
    "Links úteis": (
        "• [Documentação da Godot](https://docs.godotengine.org/)\n"
        "• [Unity Learn](https://learn.unity.com/)\n"
        "• [Manual do Blender](https://docs.blender.org/manual/)"
    ),
}

# Áreas dos tickets: edite os textos à vontade (até 25 áreas).
# chave: (emoji, nome, dicas)
AREAS = {
    "programacao": (
        "💻",
        "Programação",
        "• Qual engine e versão você usa (Godot, Unity...)?\n"
        "• Copie a **primeira** mensagem de erro do console; as outras costumam ser consequência dela.\n"
        "• Cole o trecho do código entre três crases (```) para facilitar a leitura.\n"
        "• Conte o que você esperava que acontecesse e o que aconteceu.",
    ),
    "arte": (
        "🎨",
        "Arte",
        "• Diga o programa usado e mande um print ou o arquivo.\n"
        "• Pixel art borrada? Use o filtro **Nearest** (Godot) ou **Point** (Unity) na textura.\n"
        "• Modelo 3D estranho na engine? No Blender, aplique a escala (Ctrl+A) e confira as normais.",
    ),
    "audio": (
        "🎵",
        "Áudio",
        "• Diga o formato do arquivo e em que momento o som deveria tocar.\n"
        "• Em geral, WAV serve bem para efeitos curtos e OGG para músicas.\n"
        "• Não sai som? Confira o volume do canal (bus/mixer) e se o som é mesmo acionado.",
    ),
    "projetos": (
        "🎲",
        "Projetos da Liga",
        "• Diga o nome do projeto e a sua função nele.\n"
        "• Quer entrar em um? Conte o que gosta de fazer e sua disponibilidade.\n"
        "• Se houver prazo, informe a data.",
    ),
    "servidor": (
        "🛠️",
        "Servidor",
        "• Diga qual canal, cargo ou recurso está com problema.\n"
        "• Mande um print do que aparece para você.\n"
        "• Problema com outra pessoa? Fale em particular com a diretoria, pois este tópico é público.",
    ),
}

# Temas que o !jam tema pode sortear
TEMAS = [
    "Tudo está conectado",
    "Só um botão",
    "O chão não é seguro",
    "Você é o vilão",
    "Dez segundos",
    "Duas realidades",
    "Quanto menor, melhor",
    "Não olhe para trás",
    "Último dia de aula",
    "Som é visão",
    "Troca de papéis",
    "Folclore brasileiro",
    "Gravidade opcional",
    "Perdido na tradução",
    "Cresce sem parar",
    "Luz e sombra",
]
