# Guia de configuração

O boletim funciona sem nenhuma chave: publica a página com o texto padrão e não envia e-mail. As três partes abaixo são opcionais e independentes.

As chaves ficam no GitHub, em **Settings → Secrets and variables → Actions**. Nunca coloque uma chave em um arquivo do projeto.

## Publicar a partir de uma cópia

1. Em **Settings → Pages**, escolha **GitHub Actions** como **Source**.
2. Em [`config.yaml`](../config.yaml), troque `site.endereco` e `site.repositorio` pelos seus.
3. Na aba **Actions**, ative os fluxos, se o GitHub pedir.
4. Rode o fluxo **Boletim** em **Run workflow**.

## Resumo com IA

Crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey) e cadastre como `GEMINI_API_KEY`. O modelo fica em `ia.modelo`, no `config.yaml`.

Para testar no seu computador:

```powershell
$env:GEMINI_API_KEY = "sua-chave"
.venv\Scripts\python -m macrobrief.ia
.venv\Scripts\python -m macrobrief.boletim
```

## E-mail

O envio usa o [Brevo](https://www.brevo.com) e roda depois que a página é publicada:

| E-mail | Quando sai |
|---|---|
| Completo, com a surpresa e o gráfico | No dia do IPCA, depois que o número é publicado |
| Curto, com o resumo, o dólar e a Selic | Nos outros dias úteis, se houve cotação no dia útil anterior |

| Nome do secret | Valor |
|---|---|
| `BREVO_API_KEY` | Chave de API com acesso só a e-mails transacionais |
| `EMAIL_REMETENTE` | Endereço verificado no Brevo |
| `EMAIL_DESTINATARIO` | Quem recebe. Para mais de uma pessoa, separe por vírgula |

- **Privacidade:** cada pessoa recebe uma mensagem separada, sem ver os outros endereços. Inclua só quem pediu para receber.
- **Teste:** em **Actions → Boletim → Run workflow**, escolha o tipo em "E-mail de teste". Ele vai só para o primeiro endereço.
- **Bloqueio de IP:** no Brevo, deixe desativado o bloqueio de IPs não autorizados para chaves de API, porque o endereço do GitHub muda a cada execução.
- **Validade:** a chave tem data de vencimento e também expira após 90 dias sem uso. Se os e-mails pararem, confira isso primeiro.

Para ver os modelos sem enviar, abra `dados/previa_email.html` e `dados/previa_email_curto.html`, criados por `macrobrief.boletim`.

## Alertas

No fim de cada execução agendada, o robô manda um sinal ao [Healthchecks.io](https://healthchecks.io). O serviço avisa por e-mail se uma etapa falhar ou se nenhum sinal chegar no horário.

1. Crie um check do tipo **Cron**, com a expressão `17 7 * * 1-5`, o fuso `America/Sao_Paulo` e tolerância (grace time) de 4 horas.
2. Cadastre o endereço do check como `HEALTHCHECKS_URL`.
3. Para testar, rode o fluxo **Boletim** com "Simular falha" marcado. Depois, rode sem marcar, para o monitor voltar ao normal.

A tolerância de 4 horas dá tempo para as execuções seguintes da manhã corrigirem uma que falte.
