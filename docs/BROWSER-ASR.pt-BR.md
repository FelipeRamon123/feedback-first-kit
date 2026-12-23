# Transcrição no navegador (experimental)

O padrão continua sendo Whisper.cpp na infraestrutura do aplicativo (servidor/VPS), sem baixar modelo no aparelho do usuário. A alternativa experimental usa Whisper Small por Transformers.js (CPU/WASM), dentro de um worker do navegador. Nenhuma API paga ou chave é necessária para transcrever.

## Configuração

```sh
sh scripts/prepare-browser-asr.sh
```

O script prepara os arquivos opcionais do motor e modelo; eles não entram no Git. Depois, disponibilize `src/` no servidor de arquivos estáticos do seu aplicativo, com HTTPS e as políticas indicadas no [guia técnico](BROWSER-ASR.md). A configuração é feita pelo desenvolvedor:

```js
// padrão: servidor
await initFeedbackKit({transcriptionMode: 'server', transcriptionFallback: 'off'});

// servidor principal; navegador como alternativa
await initFeedbackKit({transcriptionMode: 'server', transcriptionFallback: 'browser'});

// navegador principal; servidor como alternativa
await initFeedbackKit({transcriptionMode: 'browser', transcriptionFallback: 'server'});
```

O fallback fica **desativado por padrão**: em caso de falha comum, o áudio é preservado para tentar novamente. Se configurado, o fallback é **voluntário**: não baixa o modelo de forma automática após erro no servidor, nem transmite áudio ao servidor sem o clique explícito em "Transcrever no servidor".

### Para testar localmente

Depois de preparar os arquivos, execute `FEEDBACK_BROWSER_ASR=1 python backend/server.py`. Se o sidecar também estiver ativo, use `FEEDBACK_LOCAL_ASR=1` como no guia original.

- `http://127.0.0.1:8000/browser-asr`: navegador como principal.
- `http://127.0.0.1:8000/browser-asr-fallback`: servidor como principal.

A demonstração regular em `/` continua igual.

## Limitações

- Primeiro uso no navegador pode baixar aproximadamente **260 MiB**; seguintes usos reutilizam o cache quando disponível.
- O tempo depende do dispositivo. Nos testes controlados, Transformers.js transcreveu 53,6 s de amostras em português em 28,4 s, com 3,7 s adicionais para carregar o modelo na rede local. Isso não representa desempenho garantido em celulares.
- A gravação fica no aparelho no modo local. O texto revisado e o print opcional seguem para o servidor apenas no envio do relato.
- Se o navegador for fechado ou suspenso pelo sistema operacional, a transcrição local pode ser interrompida e o áudio pode precisar ser regravado. O servidor continua sendo a opção com trabalhos retomáveis.
- A alternativa experimental usa detecção automática de idioma, com gravações de até 2 minutos. Não é streaming em tempo real. Modelos, precisão e compatibilidade em vários dispositivos são pontos de validação.

Teste do fluxo integrado: o componente transcreveu um áudio de teste no navegador, sem POST de áudio, e o relato foi salvo no SQLite com o ID `dashboard.summary`. Foram simuladas falhas dos dois provedores para conferir os fallbacks explícitos. Ainda falta validar microfone físico e Android.

Detalhes da arquitetura, CSP, licenças e metodologia de teste: [guia técnico em inglês](BROWSER-ASR.md).
