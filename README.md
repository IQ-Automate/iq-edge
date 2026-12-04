# IQ Autom8 — apps for Home Assistant

Repositório de apps (add-ons) da IQ Autom8 para o Home Assistant OS / Supervised.

| App | O que faz |
| --- | --- |
| [IQ Edge](iq_edge/) | Conecta a casa à plataforma IQ (pareamento por código, sem Nabu Casa), traz o Bom dia editável na aba IQ e um roteador da voz do assistente (porta 8098, só na rede interna e só quando um assistente está escolhido nas opções). Desde a 0.3.0, com a opção `voice_brain` ligada e a chave da casa ligada no centro, o assistente do centro pode agir na casa, só por uma lista fechada de ações e com confirmação falada para abrir e destrancar; com a opção desligada, nada muda, e as tarefas da plataforma continuam sem poder agir. Desde a 0.4.0, com a opção `whatsapp_brain` em `on` ou `direct` e a chave da casa ligada no centro, um membro da casa cadastrado pela IQ pode fazer a casa agir por mensagem no WhatsApp da IQ, pela mesma lista fechada (abrir e destrancar só com `direct` e para quem a IQ liberou); o texto nunca passa pela casa. Desde a 0.4.1, o membro com mais de uma casa escolhe, na aba Estado ("WhatsApp age em"), em que casa as mensagens dele agem. Desde a 0.5.0, com a opção `automations_panel` ligada e a chave da casa ligada no centro, um administrador do Home Assistant pede automações por texto ou voz no cartão do painel da casa; o centro escreve a proposta e nada muda na casa antes de ele aprovar (o add-on é a ponte, pelo ingress, e confere que a pessoa é administradora). |

## Instalar

Em **Configurações → Apps → Instalar app → ⋮ → Repositórios**, adicione:

```
https://github.com/IQ-Automate/iq-edge
```

Depois instale **IQ Edge** e siga a aba **Documentação** do app.

## Desenvolvimento

O pacote Python fica em `iq_edge/app/iq_edge` (só `requests`, `PyYAML` e a biblioteca padrão). Ele roda fora do Home Assistant com
variáveis de ambiente (`HA_URL`, `HA_TOKEN`, `IQ_CENTER_URL`, `IQ_DATA_DIR`, `IQ_MEDIA_DIR`, `IQ_PAIRING_CODE`, `IQ_HA_WS_URL`, `IQ_VOICE_PORT`). A voz
que age na casa (0.3.0, contrato v3) fica em `iq_edge/app/iq_edge/brain.py`; a lista fechada dele é a mesma do centro. O pedido por
mensagem da família (0.4.0, tarefa `text_turn`) usa o mesmo `brain.py` (`Brain.text_turn`). As automações pelo painel (0.5.0,
`/painel/v1`) ficam em `iq_edge/app/iq_edge/panel.py`. Testes, com
centro, Home Assistant e websocket falsos (nada sai da máquina):

```
cd iq_edge/app
python -m unittest discover -s tests
python -m compileall -q iq_edge
```

A imagem é construída no aparelho pelo Supervisor (`iq_edge/Dockerfile`, amd64 e aarch64); não há registro de imagens.
