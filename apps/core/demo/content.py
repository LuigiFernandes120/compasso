"""Textos fictícios da demonstração. As letras foram escritas para o projeto."""

from typing import NamedTuple


class Song(NamedTuple):
    slug: str
    title: str
    owner: str
    genre: str
    status: str
    stage: str
    key: str
    bpm: int | None
    tags: tuple
    age: int  # há quantos dias a música nasceu
    lyrics: tuple = ()  # (tipo, rótulo, texto)
    project: str = ""
    artist: str = ""
    explicit: bool = False
    notes: str = ""


SONGS = (
    Song(
        "janela",
        "Janela Aberta",
        "ana",
        "MPB",
        "finished",
        "finished",
        "G",
        92,
        ("violão", "manhã"),
        470,
        (
            ("intro", "", "(violão e assovio)"),
            ("verse", "Verso 1", "Deixei a janela aberta\npra ver se o dia entrava\nsem pedir"),
            ("pre_chorus", "", "E o vento mexeu nas cartas\nque eu nunca respondi"),
            (
                "chorus",
                "",
                "Entra, sol, não repara\na casa é pequena, mas cabe\ntudo o que eu quis dizer",
            ),
            (
                "verse",
                "Verso 2",
                "O rádio do vizinho\nerra a letra e acerta em cheio\no meu querer",
            ),
            (
                "chorus",
                "",
                "Entra, sol, não repara\na casa é pequena, mas cabe\ntudo o que eu quis dizer",
            ),
        ),
        "ep",
        "solo",
        notes="Afinação padrão, capotraste na 2ª casa.",
    ),
    Song(
        "cafe",
        "Café às Seis",
        "ana",
        "MPB",
        "finished",
        "finished",
        "D",
        84,
        ("violão", "cotidiano"),
        455,
        (
            ("verse", "Verso 1", "Seis da manhã, a chaleira canta\nantes de mim"),
            ("chorus", "", "Café às seis, saudade às sete\nàs oito eu finjo que esqueci"),
            ("bridge", "", "Se o relógio atrasar\neu não vou reclamar"),
            ("chorus", "", "Café às seis, saudade às sete\nàs oito eu finjo que esqueci"),
        ),
        "ep",
        "solo",
    ),
    Song(
        "rua",
        "Rua de Cima",
        "ana",
        "Samba",
        "finished",
        "finished",
        "Am",
        104,
        ("samba", "cavaquinho"),
        440,
        (
            ("verse", "Verso 1", "Na rua de cima mora a lua\nna de baixo moro eu"),
            ("chorus", "", "Sobe a ladeira, coração\nque o samba já começou"),
            ("verse", "Verso 2", "Dona Zefa varre a calçada\nno compasso do tambor"),
            ("chorus", "", "Sobe a ladeira, coração\nque o samba já começou"),
        ),
        "ep",
        "solo",
    ),
    Song(
        "julho",
        "Promessa de Julho",
        "ana",
        "Indie",
        "finished",
        "finished",
        "Em",
        118,
        ("guitarra", "inverno"),
        430,
        (
            ("verse", "Verso 1", "Julho prometeu voltar mais cedo\ne eu acreditei"),
            ("chorus", "", "Guarda o casaco na porta\nque eu ainda sei o caminho"),
            ("outro", "", "Ainda sei o caminho"),
        ),
        "ep",
        "solo",
    ),
    Song(
        "farol",
        "Farol",
        "ana",
        "Pop",
        "in_progress",
        "mastering",
        "C",
        110,
        ("single", "sintetizador"),
        120,
        (
            ("verse", "Verso 1", "Pisca de longe, me chama\nmesmo sem saber meu nome"),
            ("pre_chorus", "", "E eu remo, remo, remo"),
            ("chorus", "", "Farol, farol\nme ensina a ficar acesa"),
            ("bridge", "", "Se a noite apagar o mar\neu decorei a direção"),
            ("chorus", "", "Farol, farol\nme ensina a ficar acesa"),
        ),
        "",
        "solo",
        notes="Refrão dobrado na última volta. Conferir sibilância na voz.",
    ),
    Song(
        "segunda",
        "Segunda-feira",
        "ana",
        "Pop",
        "in_progress",
        "recording",
        "F",
        126,
        ("dançante",),
        75,
        (
            ("verse", "Verso 1", "Segunda-feira de salto alto\ntropeça e ri"),
            ("chorus", "", "Hoje ninguém me segura\nnem o despertador"),
        ),
        "",
        "solo",
    ),
    Song(
        "carta",
        "Carta para Dentro",
        "ana",
        "MPB",
        "in_progress",
        "composition",
        "Bm",
        72,
        ("piano", "balada"),
        30,
        (
            ("verse", "Verso 1", "Querida eu de ontem,\naqui já é amanhã"),
            ("chorus", "", "Dobra a carta, guarda o medo\nele não cabe mais na mala"),
        ),
        "",
        "solo",
        notes="Falta decidir se a ponte modula para Ré.",
    ),
    Song("bilhete", "Bilhete", "ana", "Lo-fi", "draft", "idea", "", None, (), 4),
    Song(
        "inverno",
        "Inverno em Manaus",
        "ana",
        "Reggae",
        "archived",
        "composition",
        "A",
        78,
        ("chuva",),
        300,
        (("chorus", "", "Inverno em Manaus é um dia só\ne chove à tarde"),),
    ),
    Song(
        "contramao",
        "Contramão",
        "bruno",
        "Rock",
        "in_progress",
        "mixing",
        "E",
        142,
        ("guitarra", "ao vivo"),
        150,
        (
            ("intro", "", "(riff, 4 voltas)"),
            ("verse", "Verso 1", "Placa torta, rua estreita\ne a pressa de chegar"),
            ("chorus", "", "Na contramão, na contramão\nmeu carro é um violão"),
            ("verse", "Verso 2", "Quem inventou essa cidade\nnunca teve que voltar, porra"),
            ("chorus", "", "Na contramão, na contramão\nmeu carro é um violão"),
        ),
        "banda",
        "banda",
        explicit=True,
    ),
    Song(
        "sinal",
        "Sinal Verde",
        "bruno",
        "Rock",
        "in_progress",
        "pre_production",
        "A",
        134,
        ("guitarra",),
        60,
        (
            ("verse", "Verso 1", "Três segundos de amarelo\npra mudar de opinião"),
            ("chorus", "", "Sinal verde, vai\nque atrás vem gente"),
        ),
        "banda",
        "banda",
    ),
    Song(
        "onibus",
        "Último Ônibus",
        "bruno",
        "Indie",
        "in_progress",
        "editing",
        "F#m",
        96,
        ("noite", "ao vivo"),
        95,
        (
            ("verse", "Verso 1", "O último ônibus passou vazio\ne levou o meu lugar"),
            ("chorus", "", "Volto a pé, volto cantando\na cidade é meu refrão"),
        ),
        "banda",
        "banda",
    ),
)

# (música, título, responsável, prazo em dias a partir de hoje, prioridade, status, etapa)
TASKS = (
    ("farol", "Aprovar masterização", "ana", -3, "high", "todo", "mastering"),
    ("farol", "Ajustar sibilância da voz", "bruno", -6, "high", "doing", "mixing"),
    ("farol", "Escolher a foto da capa", "ana", 2, "medium", "doing", ""),
    ("farol", "Enviar para a distribuidora", "ana", 6, "high", "todo", ""),
    ("farol", "Gravar vocal principal", "ana", -40, "high", "done", "recording"),
    ("farol", "Editar respirações", "bruno", -30, "low", "done", "editing"),
    ("segunda", "Gravar palmas do refrão", "ana", 1, "medium", "todo", "recording"),
    ("segunda", "Gravar baixo", "bruno", 5, "medium", "doing", "recording"),
    ("segunda", "Reservar estúdio", "ana", -10, "medium", "done", "pre_production"),
    ("segunda", "Definir participação especial", None, None, "low", "todo", ""),
    ("carta", "Terminar o segundo verso", "ana", -1, "medium", "todo", "composition"),
    ("carta", "Testar ponte em Ré", "ana", 12, "low", "todo", "composition"),
    ("carta", "Ouvir a demo e comentar", "bruno", 3, "low", "todo", ""),
    ("bilhete", "Gravar ideia no celular", "ana", 0, "medium", "todo", "idea"),
    ("contramao", "Equilibrar guitarras", "bruno", 2, "high", "doing", "mixing"),
    ("contramao", "Dobrar voz no refrão", "ana", -2, "medium", "todo", "recording"),
    ("contramao", "Regravar solo", "bruno", -20, "medium", "done", "recording"),
    ("contramao", "Preparar versão sem palavrão", "ana", 15, "low", "todo", "editing"),
    ("sinal", "Fechar arranjo com a banda", "bruno", 8, "medium", "todo", "pre_production"),
    ("sinal", "Escrever segundo verso", "ana", 4, "medium", "doing", "composition"),
    ("onibus", "Alinhar bateria", "bruno", 1, "medium", "todo", "editing"),
    ("onibus", "Limpar ruído do início", "bruno", -15, "low", "done", "editing"),
    ("onibus", "Gravar coro", "ana", 20, "low", "todo", "recording"),
)

# (música, autor, texto)
COMMENTS = (
    ("janela", "bruno", "O assovio da introdução ficou lindo. Não mexe mais!"),
    ("janela", "ana", "Combinado. Só baixei um pouco o volume dele."),
    ("cafe", "bruno", "Testei um piano elétrico na ponte, subi como instrumental."),
    ("rua", "bruno", "O cavaquinho pede um pouco mais de agudo."),
    ("farol", "bruno", "A mix 2 está nos arquivos. A voz ainda passa do ponto nos “s”."),
    ("farol", "carla", "Precisamos da master até sexta para cumprir a data do lançamento."),
    ("farol", "ana", "Ouço hoje à noite e respondo."),
    ("segunda", "bruno", "Que tal subir para 128 BPM?"),
    ("carta", "bruno", "Gosto da ponte sem modular. Deixa o texto respirar."),
    ("contramao", "ana", "O segundo verso é o melhor do disco."),
    ("contramao", "bruno", "Então fica. Faço uma versão limpa para o rádio."),
    ("onibus", "ana", "Consigo gravar o coro na semana que vem."),
)

STAGE_NOTES = {
    "composition": "Letra e harmonia tomando forma.",
    "recording": "Vozes e violões em estúdio.",
    "mixing": "Sessão enviada para mixagem.",
    "mastering": "Mix aprovada.",
}
