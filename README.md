<p align="center"><img src="assets/marca.svg" width="72" alt=""></p>

# Save Point Studio 1.0

Estúdio de arte 2D para jogos, no Windows. Você descreve e aprova; a sua IA desenha; o Studio guarda as referências, monta as poses, confere, separa os quadros e exporta para Godot, Unity ou outra engine.

![Painel do projeto](docs/imagens/painel.png)

> **Vai pedir para uma IA instalar?** Mande a ela o link deste repositório e diga: *"Leia o AGENTS.md e configure o Save Point Studio para mim"*. Está tudo lá: dependências, conexão e os dois métodos de arte.

## Instalar

Precisa de Windows 64 bits, [Python 3.14](https://www.python.org/downloads/) e [Git](https://git-scm.com/downloads/win). No PowerShell:

```powershell
git clone https://github.com/jhonnybr34/savepoint-studio.git
cd savepoint-studio
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

O instalador cria a pasta `.venv`, baixa as dependências de `requirements.txt` e confere o programa. **Sem essas dependências o Studio não abre.** Para abrir depois:

```powershell
.venv\Scripts\python.exe -m savepoint.studio
```

O Studio não gera imagens sozinho. Para isso, ligue a sua IA:

| IA | O que ela faz aqui |
|---|---|
| **GPT, pelo Codex** | Desenha personagem, cenário e animação. É o caminho principal. |
| **Claude Code** | Escreve pixel art em letras e corrige detalhes pixel a pixel. |
| **Outro chat** | Funciona copiando e colando o pedido. |

O instalador mostra, no fim, o comando para ligar cada uma. O programa não pede conta nem chave própria.

## Método 1: animar com o GPT

O GPT desenha bem, mas esquece qual perna vai à frente. Por isso o Studio manda junto um boneco 3D com as poses prontas.

| 1. Escolha a ação | 2. A guia vai no pedido |
|---|---|
| ![Boneco 3D](docs/imagens/boneco.png) | ![Guia de corrida](docs/imagens/guia-correr.gif) |

1. **Adicionar → Imagens**: traga o seu personagem e clique em **Aprovar**. É ele que manda no rosto, na roupa e nas cores.
2. **Animar → Boneco 3D de poses**: escolha a ação, o ângulo e quantos desenhos. Comece com **4**.
3. **Pedir ao GPT**, confira a função de cada imagem e clique em **Mandar ao GPT**. O Codex abre com o pedido escrito; aperte Enter.
4. O GPT desenha todos os quadros em **uma imagem só** e entrega. O Studio devolve a arte ampliada para ele conferir antes de aceitar.
5. A animação chega em **Para revisar**, já separada em quadros. Só você aprova.

![Pedido pronto](docs/imagens/pedido.png)

**Saiu um detalhe errado?** Não refaça tudo. Em **Marcar erros**, circule o defeito e escreva o que é. A IA recebe só aquele pedaço e o Studio não mexe no resto.

![Marcar erros](docs/imagens/marcar-erros.png)

**O que mais ajuda na qualidade**

- Marque no máximo três imagens. Uma só como Personagem já basta.
- Folha 2 × 2 guarda mais detalhe que uma folha com oito quadros pequenos.
- Descreva só o que deve aparecer.
- O **ms** é o tempo de cada quadro. Número maior deixa mais lento, e dá para mudar no editor sem gerar de novo.

## Método 2: pixel art em letras

Aqui a IA não gera imagem: ela **escreve** o desenho. Cada letra é uma cor, cada caractere é um pixel e o ponto é vazio.

<table><tr>
<td><img src="exemplos/cogumelo-andando.gif" width="200" alt="Cogumelo andando"></td>
<td><img src="exemplos/pocao.png" width="180" alt="Poção"></td>
<td>

```text
......KKKK......
.....KCCBBK.....
.....KCCBBK.....
.....KKKKKK.....
......KWGK......
......KWGK......
.....KKGGKK.....
....KWGGGGGK....
...KWGGGGGGGK...
...KPPPPRRRRK...
..KPWPRRRRRRDK..
..KPWRRRRRRDDK..
..KPRRRPRRRDDK..
...KRRRRRRDDK...
....KDDDDDDK....
.....KKKKKK.....
```

</td></tr></table>

O cogumelo e a poção foram escritos assim, letra por letra. Os arquivos estão em [exemplos](exemplos/).

O resultado é pixel de verdade: sem borrão, com poucas cores e fácil de editar. Trocar a cor de uma letra muda a peça inteira.

![Tela de letras](docs/imagens/letras.png)

- **Pelo pedido:** em **Pedir arte ao GPT**, escolha **Pixel art por letras**, descreva e mande.
- **Colando:** em **Desenhar → Pixel art por letras → Colar resposta da IA**, cole o JSON de qualquer chat. Experimente com [exemplos/pocao.json](exemplos/pocao.json).
- **De uma arte pronta:** **Passar uma arte para letras** converte uma imagem aprovada. Personagem detalhado pede altura 128 a 160 e 32 a 40 cores.

| Use o GPT para | Use letras para |
|---|---|
| Personagem com muito detalhe | Ícone, item e criatura pequena |
| Arte pintada e cenário | Pixel art com poucas cores |
| Animação com pose complexa | Animação curta, de 2 a 4 quadros |

## O que mais tem dentro

![Editor](docs/imagens/editor.png)

- **Editor** com camadas, linha do tempo, carimbo, recorte por cor, giro pelos cantos e exportação para PNG, GIF, folha e Aseprite.
- **Personagens**: ações por direção, espelhar, versões com outra roupa ou cor e exportação para o jogo.
- **Testar no jogo**: ande com o personagem antes de abrir a engine.
- **Ajustar pixels**: transforma arte gerada em grade de pixels real, com paleta limitada.
- **82 estudos de arte 2D**, em português, com link dos tutoriais originais. O pedido leva só os que combinam.
- **Kit de interface** para painéis, botões e barras no mesmo estilo.

Em **Ajuda**, cada assunto tem um guia que aponta os botões na tela. O manual completo está em [docs/LEIA-ME.txt](docs/LEIA-ME.txt).

## Seus dados

As artes ficam em `%LOCALAPPDATA%\Save Point Studio`, no seu computador, fora desta pasta. A IA só vê os projetos que você ligar em **Mais opções → Agentes e pedidos**. O que você manda para uma IA segue as regras do serviço dela.

## Limites

- Só foi testado no Windows, com Python 3.14.
- A qualidade depende do gerador que você usa. Confira mãos, pernas e enfeites de cada quadro.
- O programa não tem assinatura digital. Se você gerar o `.exe`, o Windows pode mostrar um aviso.

## Para quem vai mexer no código

[AGENTS.md](AGENTS.md) explica as pastas, os testes e como gerar o executável. As imagens desta página são refeitas com `scripts/capturas.py`.

## Créditos

- Boneco e animações: [Universal Animation Library, de Quaternius](https://quaternius.com/packs/universalanimationlibrary.html), CC0.
- Ajuste de pixels: [Sprite Fusion Pixel Snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper), licença MIT.
- Interface em Qt e PySide6. Cada estudo leva os links das próprias fontes.

A licença do código deste repositório ainda não foi escolhida.
