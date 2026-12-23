# Feedback First Kit

**v1.0.0**

[English](README.md) | [Português](README.pt-BR.md) | [← Voltar ao portfólio](https://feliperamon123.github.io/)

Uma alternativa open source, leve e auto-hospedada ao [Marker.io](https://marker.io/). Receba feedback por componente: selecione elementos ou delimite áreas da interface ou use botões predefinidos opcionais. Cada relato chega vinculado ao componente, com texto revisado e, se necessário, um print.

![Demonstração do Feedback First Kit](docs/assets/overview.gif)

[English GIF](README.md) · [Experimente localmente](#como-testar) · [Instale no seu app](#como-integrar) · [Instruções para agentes de IA](docs/AGENT-INTEGRATION.md)

## Por que este projeto?

Criei este kit para incorporar o feedback ao ciclo de desenvolvimento: publicar cedo, coletar feedbacks precisos e orientar as próximas versões. Queria uma ferramenta simples, com prioridade para o áudio, que funcionasse nas minhas próprias aplicações e com meus agentes de programação assistida por IA.

- Gravar áudios, anexar imagens de referência e, opcionalmente, transformar a fala informal em um relato claro com IA.
- Coletar feedback de usuários ou durante os próprios testes, por seleção livre ou com bandeiras predefinidas para orientar a avaliação de elementos específicos.
- Enviar relatos sem exigir nome ou e-mail no formulário de feedback.
- Executar como serviço independente via Docker Compose, com SQLite próprio e qualquer backend web, ou integrar diretamente com Python.

[Marker.io](https://marker.io/) e [SitePing](https://github.com/siteping/siteping) são referências em feedback visual. O kit tem implementação própria e um foco diferente: feedback leve, priorizando áudio, para evolução rápida e desenvolvimento assistido por IA.

## Exemplos

Experimente os três exemplos fictícios localmente, sem conta ou chave de API.

### 1. Seleção livre via widget

Permita que os usuários cliquem em um elemento ou delimitem uma área do sistema, como um gráfico do dashboard ou o botão de compra de uma loja.

![Seleção livre em um dashboard e uma loja online](docs/assets/free-feedback-pt.gif)

### 2. Feedback guiado por bandeiras predefinidas

Posicione botões de feedback junto aos itens que deseja avaliar, como faixas em um sistema de recomendação musical.

![Feedback sobre uma música recomendada por meio de uma bandeira predefinida](docs/assets/music-feedback-pt.gif)

**Avaliação humana de resultados de IA:** use bandeiras para revisar classificações geradas por IA ou recomendações de machine learning em escala. Os feedbacks por item podem subsidiar:

- Aprimoramento de prompts de LLMs.
- Bases de avaliação.
- Dados rotulados para treinamento, após revisão.

O kit coleta feedbacks; não retreina modelos automaticamente.

Consulte os [modos de seleção](docs/WIDGET.md#two-targeting-modes) para configurar IDs estáveis e integrar os controles.

## Coleta e revisão

A pessoa escreve ou anexa uma imagem. Com os adaptadores opcionais configurados, pode também ditar e transcrever com Whisper no servidor, ou organizar o texto por meio do OpenRouter. O Whisper no servidor é o padrão. A opção experimental de transcrição no navegador e os fallbacks configuráveis são descritos no [guia de transcrição](docs/BROWSER-ASR.pt-BR.md). Ela mantém o controle do relato e confirma o envio. O vídeo bilíngue ilustra o fluxo completo; os exemplos executáveis usam o componente real com suporte a inglês e português do Brasil. A detecção de idioma da fala é automática por padrão, e a reescrita preserva o idioma do relato.

## Arquitetura

![Arquitetura: seleção livre ou bandeira, formulário revisável, assistência opcional por Whisper e OpenRouter, API de feedback, SQLite e acesso autorizado por desenvolvedor ou agente.](docs/assets/architecture-pt.png)

## Como testar

Com Python 3.12 recomendado, na pasta do repositório:

```bash
python -m venv .venv
# Ative o ambiente virtual de acordo com o seu sistema.
pip install -r requirements.txt
python backend/server.py
```

Abra http://127.0.0.1:8000. O SQLite cria um arquivo de banco local: não é necessário abrir conta em um servidor SQL. O exemplo não chama serviços externos por padrão. As funções de voz e reescrita dependem dos adaptadores opcionais. Veja [como integrar](docs/INTEGRATION.md).

## Serviço independente

Use [Docker Compose e o guia de hospedagem](docs/SELF-HOSTING.md) para integrar o widget sem reescrever o backend do aplicativo. Configure a origem HTTPS e o token do gateway em .env; execute docker compose up -d --build. Para voz, configure FEEDBACK_LOCAL_ASR=1 e execute docker compose --profile voice up -d --build.

## Como integrar

### 1. Widget (recomendado)

Copie a pasta `src/` para um diretório servido pelo seu próprio site (por exemplo, `/feedback/`). Adicione uma vez ao HTML:

```html
<script src="/feedback/feedback-widget.js"
        data-feedback-init
        data-feedback-namespace="my-app"
        defer></script>
```

O widget carrega o formulário e os estilos e oferece seleção livre: toque em um elemento ou pressione e arraste para delimitar uma área. Para vincular itens dinâmicos a um ID estável, use `data-feedback-anchor`. Para guiar o usuário a pontos específicos, acrescente botões com `data-feedback-target` e um ID registrado no backend. Não é necessário escrever JavaScript para cada bandeira.

### 2. Integração direta (avançada)

Se quiser definir seus próprios controles, use o elemento `<report-composer>` e o método `.open()`. O [guia de integração](docs/INTEGRATION.md) mostra o HTML e o adaptador de envio.

### Idioma da interface

Por padrão, o widget acompanha o atributo `<html lang>`: português seleciona português do Brasil; outros idiomas usam inglês. Para escolher explicitamente, adicione `data-feedback-locale="pt-BR"` ou `data-feedback-locale="en"` à tag de instalação (ou use `locale` no inicializador JavaScript). Essa configuração altera apenas a interface, não o idioma falado ou escrito no feedback. Veja o [guia de configuração](docs/WIDGET.md#interface-language).

### Backend e recursos opcionais

O widget espera as rotas `/api/feedback` e `/api/report-assist` no backend da mesma origem (HTTPS ou localhost). Na integração direta, conecte seus próprios adaptadores de envio e, se desejar, de assistência. O repositório inclui um servidor Python/SQLite para testes locais; em produção, integre autenticação, autorização, limites e persistência do seu aplicativo.

- Texto e imagem: sem uma chave de IA.
- Voz: serviço opcional Whisper local, isolado do banco e das credenciais; não exige chave de API. Um comando Docker Compose inicia toda a estrutura.
- Reescrita com IA: chave OpenRouter em variável privada do servidor, com uma primeira rota gratuita sem raciocínio prolongado, alternativas elegíveis priorizadas por latência e teto de preço zero. Após o limite local de 30 segundos, preserva o texto original. Não há fallback pago.

Consulte o [guia do widget](docs/WIDGET.md) e o [guia de integração](docs/INTEGRATION.md) para configurações e limites.

## Organização

- `src/`: o componente web, seus estilos e adaptador de retomada.
- `backend/`: servidor Python + SQLite, validação de imagem e adaptadores opcionais.
- `examples/`: três interfaces fictícias.
- `docs/`: integração, arquitetura, instruções para agentes e mídia.
- `tests/`: verificações do servidor local e regressão de interface.

## Validação

Veja [a validação e as limitações atuais](docs/VALIDATION.md) e [como executar os testes](CONTRIBUTING.md).

## Limitações

Aplicações web, não SDK nativo. As coordenadas de uma área correspondem à visualização no momento da seleção e podem mudar com o layout. O print é anexado manualmente; não há gravação da navegação. Rascunho local com expiração; após recarregar é preciso anexar novamente a imagem. Jobs de voz e IA podem continuar após o upload aceito, enquanto o servidor estiver em execução; reinício interrompe jobs ativos. As rotas gratuitas podem ficar indisponíveis. O exemplo local é de um único usuário e não deve ser exposto à internet sem autenticação, autorização e controles do sistema hospedeiro. Triagem, criação de issues e implementação por agentes são possíveis integrações, não automações prontas.

## Licença

MIT para código e documentação originais, inclusive reutilização comercial e adaptação. Preserve o aviso de licença. Dependências e serviços externos têm condições próprias: [avisos de terceiros](docs/THIRD-PARTY.md).

