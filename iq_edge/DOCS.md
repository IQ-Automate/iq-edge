# IQ Edge

O IQ Edge conecta esta casa à plataforma IQ Autom8. Com ele, a IQ cuida das automações da casa sem Nabu Casa e sem abrir porta
na internet: o add-on chama a plataforma por HTTPS e busca o que ela pede. A aba **IQ** do Home Assistant traz o **Bom dia**, que
você edita.

## O que o add-on faz

- Lê a casa para a IQ: versão do Home Assistant, entidades, automações, scripts e cenas.
- Aplica na casa só as propostas que a IQ aprovou na plataforma (automações, scripts e cenas), com backup e reversão na plataforma.
- As tarefas da plataforma nunca ligam, desligam ou abrem nada: elas não chamam serviços do Home Assistant. Isso não mudou: o canal de
  tarefas ainda não pode agir sozinho (a tarefa nova da 0.4.0 só abre um pedido igual ao da voz, e só com `whatsapp_brain` ligada).
- **Desde a 0.3.0, só com a opção `voice_brain` ligada:** um pedido falado nesta casa pode fazer o assistente do centro **agir na
  casa**, só pela **lista fechada** de ações e com uma confirmação falada para abrir portão, garagem, porta ou janela e para
  destrancar. Também é preciso que a chave da casa esteja ligada no centro (ela vem desligada). Com a opção desligada, nada mudou.
  Veja **Voz pelo centro**.
- **Desde a 0.4.0, só com a opção `whatsapp_brain` ligada:** um membro desta casa cadastrado pela IQ, que escreve ao WhatsApp da IQ,
  pode fazer a casa agir pela mesma lista fechada. Por mensagem, a casa nunca abre portão, garagem ou porta nem destranca, a não ser
  com `direct` e para o membro que a IQ liberou. Veja **WhatsApp da família**. Desde a 0.4.1, o membro com mais de uma casa também
  escolhe, na aba **Estado**, em que casa as mensagens dele agem (**WhatsApp age em**).
- **Desde a 0.5.0, só com a opção `automations_panel` ligada:** um administrador do Home Assistant pede automações por texto ou voz no
  cartão do painel da casa. O centro escreve a proposta; nada muda na casa antes de ele aprovar. Veja **Automações pelo painel**.
- Fala o Bom dia no alto-falante que você escolher, no horário e nos dias que você escolher, ou quando uma automação do Home
  Assistant dispara o evento `iq_bom_dia`.
- Pede à plataforma o texto do Bom dia escrito por IA. A chave da IA fica só na plataforma: a casa manda só os dados do resumo
  (nomes de quem está em casa, clima, o que está aberto, alarme e as manchetes candidatas). Sem plataforma ou sem resposta, o
  texto é montado por regra, como antes.
- Prepara o Bom dia antes do horário, para a fala sair na hora.
- Repete o último Bom dia (0.2.6) com o mesmo áudio, sem gerar a voz de novo. Veja **Repetir o último Bom dia**.
- Roteia a voz do assistente da casa (0.2.5): recebe os pedidos do assistente de voz, pergunta à plataforma para onde cada
  um vai e manda ao assistente local do Home Assistant ou ao assistente que a casa já usava. Só liga quando você escolhe esse
  assistente (`voice_agent_url` ou `voice_agent`). Desde a 0.2.7, a conversa e as perguntas gerais são respondidas pelo
  centro (Claude) ou por um agente só de conversa da própria casa (`voice_chat_agent`), sem controle da casa. Veja **Roteador de
  voz**.

## Instalar

1. Abra **Configurações → Apps → Instalar app**.
2. No menu do canto (⋮), toque em **Repositórios**.
3. Cole `https://github.com/IQ-Automate/iq-edge` e toque em **Adicionar**.
4. Feche a janela. Procure **IQ Edge** e toque em **Instalar**. A instalação monta o add-on neste aparelho e leva alguns minutos.
5. Ative **Mostrar na barra lateral**.

## Parear com a plataforma

1. Peça à IQ o código de pareamento desta casa. O código tem 6 dígitos e vale 15 minutos.
2. Digite o código de um destes dois jeitos:
   - Na aba **IQ** → **Estado**, no campo **Código de pareamento**. Toque em **Parear**.
   - Ou em **Configuração** do add-on, no campo **Código de pareamento**. Salve e reinicie o add-on.
3. Confira que a aba **Estado** mostra **Pareado** e o nome da casa.

O código vale uma vez e por 15 minutos; vencido, usado ou cancelado na plataforma, peça outro. Depois do pareamento o add-on apaga o código
das opções. Ele guarda a credencial própria em `/data` (só o add-on lê) e troca a credencial a cada 30 dias.

### Desparear

1. Abra a aba **IQ** → **Estado**.
2. Toque em **Desparear** e confirme.

A plataforma deixa de alcançar a casa. Para voltar, peça um código novo e pareie de novo. A IQ também pode desparear pela plataforma.

## Bom dia

Na aba **IQ** → **Bom dia** você escolhe:

- **Ler o estado da casa** (portas, janelas e alarme) e **Falar o clima**.
- **Fontes**: uma por linha, no formato `Nome = endereço RSS`. Fontes com o mesmo nome se juntam.
- **Quantas de cada fonte** (0 a 6), no formato `Nome = 2`. Sem linha, vale 1.
- **Total** de notícias (mínimo e máximo), **Máximo de palavras** e **Regras de relevância**.
- **Alto-falante** (um `media_player` da casa), **Volume**, **Motor de voz**, **Idioma** e **Unidade**.
- **Fala automática**: horário e dias. Sem dias marcados, ela fica desligada.

Botões:

- **Testar** mostra o texto com os valores da tela. Nada é falado e nada é salvo.
- **Salvar** guarda nesta casa e envia à plataforma. Sem internet, a plataforma recebe quando a conexão voltar.
- **Falar agora** fala o Bom dia salvo no alto-falante escolhido. Sem alto-falante, fala no aparelho de voz de reserva (opção
  `satellite`).
- **Repetir o último** toca de novo o áudio do último Bom dia falado (0.2.6). Veja **Repetir o último Bom dia**.

### Bom dia preparado antes

O add-on lê as notícias, o clima e pede o texto à IA antes da hora. Assim a fala sai na hora.

- Com **Fala automática** ligada: ele prepara 30 minutos antes do horário (opção `prepare_minutes`).
- Sem **Fala automática**, numa casa que usa o evento `iq_bom_dia`: ele prepara a partir das 06:00 (opção `prepare_at`). Ele só
  faz isso depois que o evento chegou uma vez nos últimos 14 dias.
- Ele prepara uma vez no começo. Até o Bom dia ser falado, ele prepara de novo só quando o texto passa de 90 minutos, no
  máximo 2 vezes. Ele para 4 horas depois do horário e apaga o texto preparado.
- Um horário logo depois da meia-noite (por exemplo, 00:10) é preparado na noite anterior.
- Quem está em casa e o que está aberto (portas, janelas e alarme) não entram no texto preparado. Eles entram na hora da fala,
  com frases fixas, para nunca ficarem velhos.
- Um texto preparado vale por 2 horas. Depois disso, ou se você mudou o Bom dia, o add-on monta o texto na hora, como antes.
- Quando o texto preparado muda, o add-on pede ao Home Assistant para gerar o áudio da voz e guardar em cache. Nada toca
  nessa hora. Se a casa não mudou até a fala, o áudio já está pronto.
- `prepare_minutes: 0` desliga a preparação.

## Bom dia por uma automação do Home Assistant (evento `iq_bom_dia`)

O add-on escuta o evento `iq_bom_dia` do Home Assistant. Quando o evento chega, ele fala o Bom dia na hora, como **Falar agora**.
Ele não abre porta nova: o add-on conecta no Home Assistant pelo Supervisor.

Para disparar o Bom dia por uma automação:

1. Abra **Configurações → Automações e cenas → Criar automação → ⋮ → Editar em YAML**.
2. Cole o exemplo abaixo. Troque `binary_sensor.porta_do_quarto` pelo sensor que marca o começo do dia na sua casa.
3. Toque em **Salvar**.
4. Na aba **IQ** → **Bom dia**, deixe os dias da **Fala automática** desmarcados. Assim o Bom dia não fala duas vezes.

```yaml
alias: Bom dia IQ
mode: single
triggers:
  - trigger: state
    entity_id: binary_sensor.porta_do_quarto
    to: "on"
conditions:
  - condition: time
    after: "05:30:00"
    before: "11:00:00"
  # uma vez por dia
  - condition: template
    value_template: >
      {{ this.attributes.last_triggered is none
         or as_local(this.attributes.last_triggered).date() != now().date() }}
actions:
  - event: iq_bom_dia
    event_data:
      language: pt   # opcional: pt ou en; sem ele, vale o idioma salvo
```

Dois eventos com menos de 1 minuto de diferença falam uma vez só.

### Depois da fala

Quando o Bom dia termina de falar, o add-on dispara o evento `iq_bom_dia_done` no Home Assistant. Isso vale para **Falar agora**, para o
horário e para o evento `iq_bom_dia`. O evento leva `spoken` (`true` se o Bom dia foi falado) e `language` (`pt` ou `en`). Se nada foi
falado (sem alto-falante nem aparelho de reserva, falha na voz ou alto-falante ocupado), o evento sai na hora com `spoken: false`: a
automação que espera não fica presa. Se o alto-falante responde antes de a fala acabar (como o Sonos), o add-on espera o tempo
estimado da fala. Use o evento para começar a música ambiente só depois da fala:

```yaml
- event: iq_bom_dia
- wait_for_trigger:
    - trigger: event
      event_type: iq_bom_dia_done
  timeout: "00:03:00"
  continue_on_timeout: true
```

## Repetir o último Bom dia (0.2.6)

Para ouvir o Bom dia de novo (por exemplo, as notícias do dia), use o botão **Repetir o último**, ao lado de **Falar agora**, na aba
**IQ** → **Bom dia**. Ou dispare o evento `iq_bom_dia_repeat` numa automação ou num script.

- A repetição toca o **mesmo áudio** que foi falado. O add-on **não gera a voz de novo**. Por isso a repetição **não gasta** a
  ElevenLabs.
- Depois de cada Bom dia falado no alto-falante, o add-on guarda o áudio na pasta de mídia do Home Assistant, no arquivo
  `iq-edge/bom-dia.mp3`. Para ver o arquivo, abra **Mídia** no Home Assistant e procure a pasta `iq-edge` nas suas mídias locais.
- O add-on guarda só o **último** Bom dia, por **20 horas**. Um Bom dia novo troca o anterior. O texto da fala não é guardado,
  só o áudio.
- A repetição fala no alto-falante escolhido agora e no volume do Bom dia. Depois o volume volta ao que era. Ela não dispara o
  evento `iq_bom_dia_done`.
- Nada toca quando não há Bom dia guardado, quando ele tem mais de 20 horas, quando o arquivo sumiu ou quando um Bom dia está
  falando. Sem áudio para repetir, a aba **Bom dia** deixa o botão desligado e diz o motivo. O evento só escreve o motivo no
  registro do add-on.
- Se um Bom dia saiu só pelo aparelho de voz de reserva (`satellite`), não há áudio para guardar. O áudio de antes é apagado, para
  a repetição nunca tocar um Bom dia mais velho.
- Dois eventos `iq_bom_dia_repeat` com menos de 1 minuto de diferença tocam uma vez só.
- Depois de atualizar para a 0.2.6, o primeiro Bom dia falado guarda o primeiro áudio. Até lá, o botão fica desligado.

Exemplo de script para disparar a repetição (por exemplo, por um botão do painel):

```yaml
alias: Repetir o Bom dia
sequence:
  - event: iq_bom_dia_repeat
```

## Opções do Bom dia (aba Configuração do add-on)

Todas são opcionais. Toque em **Mostrar opções não usadas** para ver. Depois de mudar, reinicie o add-on.

Deixar uma opção vazia usa o **padrão IQ** (coluna da direita). Escreva um valor só quando uma casa precisar de outro
comportamento.

| Opção | O que faz | Vazio (padrão IQ) |
| --- | --- | --- |
| `weather_entity` | A entidade `weather.*` da previsão. | a primeira da casa |
| `temp_sensor` | Um `sensor.*` que dá a temperatura agora (por exemplo, o de fora). | o `weather.*` |
| `satellite` | Um `assist_satellite.*` de reserva: fala quando o alto-falante ou a voz falham, ou quando não há alto-falante. | nenhum |
| `tts_voice` | O id da voz em português no motor de voz (por exemplo, ElevenLabs). | com a ElevenLabs, a voz padrão da IQ; com outro motor, a voz do motor |
| `tts_voice_en` | O id da voz em inglês. | a voz de `tts_voice` (que, vazio, segue a regra da linha acima) |
| `speaker_delay` | Segundos de espera antes de tocar (0 a 15). A fala automática não espera. | 2 |
| `speaker_wait` | Segundos que espera um alto-falante indisponível voltar (0 a 30). | 8 |
| `speaker_busy` | Alto-falante tocando (TV ou música): `interrupt` fala por cima; `voice` fala no aparelho de reserva, sem interromper. | `interrupt` (fala por cima) |
| `card_seconds` | Segundos que os cartões ficam no painel (10 a 300). | 40 |
| `prepare_minutes` | Minutos antes do horário para preparar o Bom dia (0 a 180; 0 desliga). | 30 |
| `prepare_at` | Hora de começar a preparar numa casa sem horário que usa o evento (`HH:MM`). | 06:00 |
| `greet_names` | Cumprimenta pelo nome de quem está em casa. Com `true`, fala os nomes. Sem nomes (vazio ou `false`), fala só "Bom dia." e os nomes também saem do cartão Casa e do pedido à plataforma. | sem nomes |
| `trash_organic_days` | Os dias da semana do lixo orgânico. Escreva-os em inglês: `monday` = segunda, `tuesday` = terça, `wednesday` = quarta, `thursday` = quinta, `friday` = sexta, `saturday` = sábado, `sunday` = domingo. Nos dias marcados, todo Bom dia termina com um lembrete para colocar o lixo para fora. | sem lembrete |
| `trash_recycling_days` | Os dias da semana do lixo reciclável, escritos do mesmo jeito. Se os dois lixos caem no mesmo dia, o lembrete fala dos dois. | sem lembrete |

**Lembrete do lixo (0.2.4).** O lembrete é uma frase fixa, no fim da fala. Por exemplo: "E não esqueça: hoje é dia do lixo orgânico.
Coloque o lixo orgânico para fora." O dia vale no fuso da casa (o do Home Assistant). A IA não escreve a frase e a plataforma não
a recebe. O botão **Testar** também mostra o lembrete.

## Roteador de voz (aba Assistente, 0.2.5)

O roteador recebe cada frase do assistente de voz da casa e pergunta à plataforma para onde ela vai:

- **Pedido simples** (por exemplo, acender uma luz): vai ao assistente local do Home Assistant. Se ele não entender, o pedido vai
  ao assistente.
- **Conversa e perguntas gerais** (0.2.7): são respondidas pelo **centro** (o Claude da plataforma, com busca na internet) quando
  o dono liga isso em Ajustes do centro, ou pelo **agente de conversa** da casa (`voice_chat_agent`), se você escolheu um. Se
  quem responde falhar, ou se nada disso estiver ligado, o pedido vai ao assistente, como antes.
- **Qualquer outro pedido** (composto, de configuração, pergunta sobre a casa que depende de histórico ou de câmeras, ou um tipo
  que a plataforma ainda não classifica): vai ao **assistente** que você escolheu (o que a casa já usava).
- **Pedido sensível** (tranca, alarme, garagem, apagar tudo): vai sempre ao assistente. O add-on nunca troca isso, e o agente de
  conversa nunca o recebe.

A casa nunca fica sem assistente. Sem pareamento, sem internet, com a plataforma lenta (mais de 2 segundos), com erro ou com
resposta estranha, o pedido vai ao assistente. Sem assistente escolhido, o roteador responde em voz que não há assistente
configurado.

No resumo, **quem recebe cada pedido** (com `voice_route` em `on`):

| Pedido | Destino |
| --- | --- |
| Simples | Home Assistant (assistente local). Se ele não entender, o assistente principal. |
| Conversa e perguntas gerais | O agente de conversa da casa (`voice_chat_agent`), se houver; sem ele, o centro (Claude). Se quem responde falhar, o assistente principal. |
| O resto, e todo pedido sensível | Assistente principal (`voice_agent_url` ou `voice_agent`). |

Só o tipo "conversa", e só quando o pedido não é sensível, vai ao agente de conversa ou ao centro. Pedido composto, de
configuração, pergunta sobre a casa que depende de histórico ou de câmeras e qualquer tipo que a plataforma passe a usar no futuro
vão ao assistente principal.

### Conversa geral pelo centro (Claude)

Sem `voice_chat_agent`, o roteador pergunta ao centro (`voice-chat`) e fala a resposta. **Não há opção para ligar isso na casa:** o
centro decide. Enquanto o dono não liga a conversa em **Ajustes** do centro, ele responde "desligado" e o pedido vai ao assistente
principal, como antes (a aba conta como "conversa sem resposta", motivo `center:off`).

- **A casa não recebe chave nenhuma.** O texto do pedido vai ao centro e à Anthropic e **não é guardado** lá.
- Para entender "não, eu perguntei...", o roteador manda junto as últimas trocas da mesma conversa (até 3 trocas; cada texto é
  cortado em 600 caracteres). Esse histórico fica **só na memória** do add-on, por 30 minutos, por número de conversa: nunca em
  arquivo, nunca no registro, nunca na aba. Uma troca que foi ao assistente principal não entra nele.
- Texto com mais de 500 caracteres não é enviado ao centro. O pedido ao centro tem no máximo 8.000 bytes: se o histórico fizer passar
  disso, as trocas mais antigas saem primeiro (até ficar sem histórico), e o histórico sempre começa por uma fala de quem pergunta.
  O centro tem até 25 segundos para responder (3 para conectar).
- Pedido sensível nunca vai ao centro. No modo `observe`, o centro não é consultado para a conversa: a aba só conta quantas
  conversas iriam.
- O motivo da última conversa sem resposta aparece na aba **Assistente** como código: `center:off` (desligado nos Ajustes),
  `center:no_key` (o centro está sem chave), `center:limit` (limite de uso), `center:timeout`, `center:error`, `center:empty`,
  `center:offline` (a casa não chegou ao centro), `center:unpaired` (casa não pareada), `center:http_5xx`.

### Agente de conversa da própria casa (`voice_chat_agent`)

Alternativa: uma entidade `conversation.*` do Home Assistant só para conversar. Se ela estiver preenchida, **ela vale mais que o
centro** (o centro não é consultado para a conversa). Se ela não responder, o pedido vai ao assistente principal; não há uma
segunda tentativa no centro. O motivo aparece na aba como `home:...` (por exemplo `home:http_500` ou `home:itself`).

**Aviso:** o agente de conversa **não deve ter controle da casa**. Crie-o sem a opção de controlar o Home Assistant e sem
entidades expostas, porque ele só deve conversar. A classificação da plataforma pode errar; o que protege a casa é esse agente não
poder agir. O agente de conversa também não recebe quem está falando nem o aparelho: só as palavras, o idioma e o número da
conversa.

**O roteador só liga quando você escolhe um assistente**: `voice_agent_url` ou `voice_agent` (ou, desde a 0.3.0, `voice_brain` em
`on`: veja **Voz pelo centro**). Com as opções de voz todas vazias, o
add-on é o que era na 0.2.4: não abre a porta 8098 e não cria arquivo novo. A opção `voice_route` sozinha não liga o roteador. A aba
**Assistente** diz que o roteador está desligado e quais opções ligam.

O roteador não guarda o texto dos pedidos: nem no registro, nem na aba, nem na memória depois da resposta. Ele guarda só os números
de conversa, por 30 minutos, para a frase seguinte continuar a mesma conversa. Também não registra o endereço, o usuário e a senha
do assistente.

### Dois jeitos de escolher o assistente

- **Por endereço** (`voice_agent_url`): o roteador chama o endereço do webhook do assistente e entrega o pedido **sem mudar nada**,
  com os mesmos bytes que o Home Assistant enviou. Assim o assistente continua sabendo quem está falando (`user_id`), de qual
  aparelho (`device_id`, `device_info`) e quais entidades estão expostas. A resposta do assistente volta ao Home Assistant sem
  mudar (código, tipo e corpo). Serve para a casa que já usa a integração **Webhook Conversation** com um assistente próprio.
- **Por entidade** (`voice_agent`): o roteador chama uma entidade `conversation.*` do Home Assistant. Só as palavras do pedido
  chegam a ela: o assistente **não** sabe quem está falando nem de qual aparelho. Serve para um assistente que é uma entidade do
  próprio Home Assistant.

Se as duas opções estiverem preenchidas, vale o endereço. Isso vale para todo pedido que vai ao assistente: no modo `off`, no modo
`observe`, quando a plataforma manda ao assistente, quando a plataforma não responde, quando o texto passa de 500 caracteres e
quando o assistente local não entende.

### Opções do roteador

Todas são opcionais. Depois de mudar, reinicie o add-on. A coluna da direita diz o que vale quando a opção fica vazia.

| Opção | O que faz | Vazio |
| --- | --- | --- |
| `voice_agent_url` | O endereço do webhook do assistente que a casa já usava (`http` ou `https`). Não escreva usuário nem senha dentro do endereço: use as duas opções abaixo. O pedido vai sem mudar nada e a resposta volta sem mudar. | não usa endereço |
| `voice_agent_user` | O usuário desse endereço, se o assistente pedir. É o mesmo usuário da entrada antiga. | sem login |
| `voice_agent_password` | A senha desse usuário. É a mesma senha da entrada antiga. | nenhuma |
| `voice_agent` | A entidade `conversation.*` que recebe os pedidos que não são simples. Só as palavras chegam a ela. Nunca escolha o agente do próprio roteador. | nenhuma entidade |
| `voice_chat_agent` | (0.2.7) A entidade `conversation.*` da casa que recebe só a conversa e as perguntas gerais, no lugar do centro. Só as palavras, o idioma e o número da conversa chegam a ela. **Não deve ter controle da casa.** Só vale com `voice_agent_url` ou `voice_agent` preenchida (sozinha, não liga o roteador). Se ela não responder, o pedido vai ao assistente principal. Nunca escolha o agente do próprio roteador. | o centro (Claude) responde, quando ligado em Ajustes do centro |
| `voice_route` | `on`: a plataforma decide para onde vai cada pedido. `observe`: tudo vai ao assistente, mas a plataforma ainda é consultada e a decisão é contada na aba (inclusive quantas conversas iriam ao centro ou ao agente de conversa, sem que nenhuma seja desviada). `off`: tudo vai ao assistente e a plataforma nunca é consultada. Só vale com `voice_agent_url` ou `voice_agent` preenchida. | `on` |

O roteador recusa o endereço quando ele não é `http` nem `https`, quando tem usuário ou senha escritos dentro, ou quando aponta para
o próprio roteador (o nome deste add-on, ou `localhost` e `127.0.0.1` na porta 8098). Nesse caso ele diz em voz que o assistente
está errado, não chama ninguém e não usa `voice_agent` no lugar. Se o assistente estiver fora do ar, não responder em 90 segundos ou
responder com erro 5xx, o roteador diz em voz que não conseguiu falar com ele, e a aba conta uma falha.

Para começar com segurança, use `observe`: a casa fala como antes e a aba **Assistente** mostra quantos pedidos a plataforma teria
mandado ao assistente local e quantas conversas teria mandado ao centro (ou ao agente de conversa). Quando os números parecerem
bons, deixe o modo vazio (ou `on`).

### Casa que já usa a integração (passos do dono)

Estes passos servem para a casa que já tem uma entrada da integração **Webhook Conversation** com um assistente próprio. A entrada
antiga não muda. Ela é o caminho de volta.

1. Mantenha a entrada antiga da integração como está.
2. Nas opções do add-on, preencha `voice_agent_url`, `voice_agent_user` e `voice_agent_password` com o **mesmo endereço, o mesmo
   usuário e a mesma senha** que a entrada antiga usa. Deixe `voice_agent` vazio.
3. Reinicie o add-on.
4. Abra a aba **IQ** → **Assistente**. Anote o **Endereço** e o **Usuário** do roteador. Toque em **Mostrar a senha** e depois em
   **Copiar**.
5. No Home Assistant, abra **Configurações → Dispositivos e serviços → Webhook Conversation** e adicione uma entrada **nova** (um
   agente de conversa novo; o nome do botão muda com a versão da integração). Preencha com os dados da aba:
   - **Nome**: `IQ Roteador`.
   - **URL do webhook**: o **Endereço** da aba, no formato `http://<nome do add-on>:8098/v1/conversation`.
   - **Tempo limite**: 90 segundos (o padrão, 30, é curto para o assistente de IA).
   - **Tipo de autenticação**: `basic_auth`. Usuário `iq` e a senha que você copiou.
   - **Campo de saída**: `output` (o padrão). O roteador responde bem com a resposta em fluxo ligada ou desligada.
6. Abra **Configurações → Assistentes de voz**. No assistente que vai usar o roteador, escolha o agente novo em **Agente de
   conversa**. Fale uma frase para testar.
7. Para voltar atrás, escolha de novo o agente antigo no assistente de voz. Nada mais precisa mudar.

**Limite conhecido:** o caminho local não sabe de qual aparelho nem de qual cômodo veio a frase. Um pedido que depende de "este
cômodo" (por exemplo, "apague a luz") o assistente local não resolve. Esse pedido cai no assistente, que sabe o aparelho.

### Casa cujo assistente é uma entidade do Home Assistant

1. Nas opções do add-on, escreva em `voice_agent` a entidade `conversation.*` do assistente. **Não** escreva o agente novo do
   roteador: ele chamaria a si mesmo. Se isso acontecer, ele avisa em voz e não chama ninguém.
2. Faça os passos 3 a 6 da seção anterior. O assistente recebe só as palavras do pedido.

A porta 8098 fica só na rede interna do Home Assistant: o Supervisor não a publica no aparelho (em **Configuração → Rede** ela
aparece desligada; deixe assim). O Home Assistant chega nela pelo nome do add-on. Toda chamada pede usuário e senha. A senha nasce
na primeira partida do roteador e fica em `/data` (só o add-on lê).

A aba **Assistente** mostra os números desde que o add-on iniciou: quantos pedidos foram ao assistente local, quantos ao assistente,
quantas conversas o centro respondeu, quantas o agente de conversa da casa respondeu, quantas ninguém respondeu (e foram ao
assistente, com o último motivo em código), quantos foram pelo plano B (a plataforma ou o assistente local não responderam),
quantos ninguém respondeu e o tempo médio da consulta à plataforma. Ela mostra o tipo de assistente escolhido: a entidade, ou só as
palavras "agente por endereço" (nunca o endereço), e quem responde a conversa geral ("pelo centro" ou a entidade do agente de
conversa). Nunca mostra o texto de um pedido.

## Voz pelo centro (`voice_brain`, 0.3.0)

**A promessa mudou.** Até a 0.2.7, a plataforma nunca pedia ao add-on que agisse na casa. Desde a 0.3.0, quando as duas chaves estão
ligadas, um pedido falado nesta casa pode fazer o assistente do centro (o Claude da plataforma) **agir na casa**:

- a opção `voice_brain` do add-on em `on` (vazia ou `off` = desligada); e
- a chave **Voz que age na casa** desta casa, no centro (só a IQ liga; ela vem desligada, e tem um teto de gasto por dia).

**Com a opção desligada, nada mudou:** o add-on é o da 0.2.7 e não executa nada para o centro, mesmo que o centro peça. O canal de
tarefas da plataforma **ainda não pode agir** sozinho: ele só lê a casa e grava as automações, scripts e cenas que a IQ aprovou (a
tarefa `text_turn` da 0.4.0 só abre um pedido de mensagem; veja **WhatsApp da família**).

### As quatro guardas

1. **Só em resposta a um pedido falado nesta casa.** O centro nunca começa nada: quem começa é sempre o add-on, quando o Home
   Assistant entrega uma frase ao roteador.
2. **Lista fechada.** Só estas ações, e só nos aparelhos expostos à voz que o add-on mandou ao centro naquele pedido:

   | Tipo | Ações (campos aceitos) |
   | --- | --- |
   | `light` | ligar (`brightness_pct` 0 a 100, `color_temp_kelvin` 1000 a 12000, `rgb_color`), desligar, alternar |
   | `switch`, `input_boolean`, `humidifier` | ligar, desligar, alternar |
   | `fan` | ligar (`percentage`), desligar, alternar, mudar a velocidade (`percentage`) |
   | `climate` | ligar, desligar, mudar a temperatura (`temperature` -40 a 130, `hvac_mode`), mudar o modo (`hvac_mode`) |
   | `media_player` | ligar, desligar, alternar, volume (subir, descer, `volume_level` 0 a 1, `is_volume_muted`), tocar, pausar, parar, próxima, anterior, mudar a fonte (`source`) |
   | `remote` | ligar (`activity`), desligar, alternar |
   | `cover` | abrir, fechar, parar, mudar a posição (`position` 0 a 100) |
   | `lock` | trancar, destrancar |
   | `scene`, `script` | ativar |

   Nada de alarme (nem armar), configuração, automação, evento, modelo de texto (template), botão, `lock.open` ou `cover.toggle`.
3. **Confirmação falada, conferida no código.** Abrir um cover que não é cortina ou persiana (pela `device_class`: `shade`, `curtain`,
   `blind`, `awning` e `shutter` abrem sem pergunta; portão, garagem, porta, janela e **cover sem `device_class`** pedem o sim),
   destrancar uma fechadura e ligar um relé, cena ou script com nome de portão, garagem, fechadura, alarme ou interfone **nunca
   acontecem no mesmo pedido**. O assistente pergunta ("Confirma abrir o Portão? Diga sim ou não?") e só um "sim" claro, na mesma
   conversa e em até 30 segundos, libera **exatamente** aquela ação, **uma vez**. Fechar, parar e trancar não pedem confirmação.
4. **Duas chaves:** a do centro, por casa e desligada por padrão, e esta opção.

### O que o add-on confere sozinho

O add-on não confia só no centro. Antes de chamar o Home Assistant, ele confere cada ação de novo:

- a ação está na lista fechada acima (a mesma do centro, copiada no add-on);
- cada aparelho foi mandado ao centro neste pedido e **ainda está exposto** ao assistente de voz (o add-on lê de novo a lista de
  exposição do Home Assistant antes de cada grupo de ações; sem conseguir ler, nada é feito);
- os campos são só os aceitos por aquela ação, dentro dos limites;
- uma ação que pede confirmação só passa quando o próprio add-on lembra que o centro fez a pergunta nesta conversa há no máximo 30
  segundos, e quando a ação é igual à que foi perguntada. Cada pergunta libera a ação uma vez só.

Qualquer outra coisa é recusada: nada é chamado, e o centro recebe "recusado". O add-on só chama `POST /api/services/<tipo>/<ação>`
da lista fechada e só lê estados (`GET /api/states`). Ele nunca chama eventos, modelos de texto, configuração ou outro caminho.

### O caminho de um pedido

1. **Primeiro, o assistente local do Home Assistant** (até 5 segundos), como no pedido simples da 0.2.5. Assim um comando exato
   continua rápido e funciona sem internet. A regra:
   - o Home Assistant agiu ou respondeu (`action_done` ou `query_answer`): o add-on fala a resposta dele, e o centro não é chamado;
   - o Home Assistant não entendeu ou não achou o aparelho (erro `no_intent_match` ou `no_valid_targets`): o pedido vai ao centro;
   - o Home Assistant entendeu e falhou (outro erro, como `failed_to_handle`): o add-on fala a frase dele, e o centro **não** é
     chamado (uma segunda tentativa poderia agir duas vezes);
   - sem resposta (fora do ar, erro HTTP, mais de 5 segundos): o pedido vai ao centro.
2. **O assistente local é pulado** (o pedido vai direto ao centro) quando há uma pergunta de confirmação esperando nesta conversa.
   Numa casa que expõe à voz **pelo menos um aparelho que pede confirmação para abrir** (ou quando o add-on não consegue ler o que está
   exposto), ele também é pulado quando a frase tem:
   - um verbo de abrir, subir, destrancar ou desarmar (abre, sobe, levanta, ergue, destranca, desarma; sube, alza; open, raise, lift,
     up, unlock, disarm);
   - uma palavra como portão, garagem, porta, janela, fechadura ou alarme;
   - "tudo", "todas", "all" ou "everything" junto com um verbo de cover ("fecha tudo", "liga todas");
   - o nome, um apelido ou o id de um aparelho que pede confirmação.

   Numa casa que só expõe cortinas e persianas, o assistente local recebe esses pedidos ("sobe a persiana" continua rápido). Motivo:
   o assistente local do Home Assistant não pergunta nada antes de abrir. Sem isso, "abre o portão" ou "levanta a porta da garagem"
   abririam na hora.
3. **Depois, o centro.** O add-on manda ao centro: as palavras, o idioma, o número da conversa do Home Assistant, a área do aparelho
   que ouviu, o nome de quem falou (quando o Home Assistant sabe), o fuso da casa, a cidade (`voice_city`) e os aparelhos expostos à
   voz (nome, área, estado e poucos atributos, como `device_class`, brilho e temperatura; no máximo 400). Texto com mais de 500
   caracteres não vai: o add-on pede uma frase mais curta.
4. O centro responde com a fala final ou com ações. O add-on confere e executa as ações (até 10 segundos cada, 12 no grupo) e
   devolve o resultado, até o centro mandar a fala final. O pedido inteiro tem até 45 segundos.
5. O classificador, a conversa geral e o assistente antigo (`voice_route`, `voice_chat_agent`, `voice_agent`, `voice_agent_url`)
   **não são usados** com `voice_brain` ligada. Não há assistente de reserva: se o centro falha, o add-on fala uma frase curta na
   hora.

### Conversa aberta e o "sim"

O Home Assistant só volta a ouvir sem a palavra de ativação quando a resposta termina com um ponto de interrogação (é a regra do
registro de conversa que a integração Webhook Conversation usa). Por isso, quando o centro pede para manter a conversa aberta (a
pergunta de confirmação, ou uma pergunta do assistente), o add-on faz a fala terminar com "?". O aparelho de voz precisa aceitar
"continuar a conversa". Se ele não aceitar, diga a palavra de ativação e "sim" em até 30 segundos: o Home Assistant mantém o mesmo
número de conversa por alguns minutos, e o "sim" vale do mesmo jeito.

### Frases de falha

| Quando | O add-on fala |
| --- | --- |
| O centro não respondeu a tempo, ou o pedido venceu (404 `turn`) | "Desculpe, demorei demais. Pode repetir?" |
| Muitos pedidos seguidos (429 `rate`) | "Muitos pedidos seguidos. Espere um pouco." |
| Casa não pareada, sem internet, credencial recusada (401), casa excluída (410), qualquer outro erro (400, 409, 413, 422, 5xx) ou resposta estranha | "Desculpe, o assistente não está disponível agora." |

As frases saem em português, inglês ou espanhol, pelo idioma do pedido. As respostas do próprio centro (chave desligada, teto do dia,
centro ocupado...) são faladas como vêm.

### O que fica registrado

Só números e códigos: no registro do add-on, uma linha por pedido (`Voz (voice_brain): <resultado> em <ms>; idas e voltas, ações
feitas, ações recusadas`) e, na aba **Assistente**, os totais. **Nunca** as palavras, a fala, os nomes ou os estados dos aparelhos.
Na memória, por 30 segundos, ficam só as chaves das ações que esperam o "sim" (tipo, ação e ids dos aparelhos).

### Opções

| Opção | O que faz | Vazio |
| --- | --- | --- |
| `voice_brain` | `on`: liga a voz pelo centro, que **pode agir na casa** (também precisa da chave da casa ligada no centro). `off`: desligada. Sozinha, ela já liga o roteador (não precisa de `voice_agent`). | desligada (`off`) |
| `voice_city` | A cidade da casa, mandada ao centro com cada pedido (para o clima e perguntas da região). | nenhuma cidade |

### Ligar a voz pelo centro (passos)

1. Peça à IQ para ligar a chave **Voz que age na casa** desta casa no centro.
2. Nas opções do add-on, escolha `voice_brain` = `on`. Se quiser, escreva a cidade em `voice_city`.
3. Reinicie o add-on.
4. Se a casa ainda não tem a entrada **IQ Roteador** na integração **Webhook Conversation**, faça os passos 4 a 6 de **Casa que já
   usa a integração** (o endereço, o usuário e a senha estão na aba **Assistente**). Use o **Tempo limite** de 90 segundos.
5. Fale um pedido para testar. Na aba **Assistente**, confira os números em **Voz pelo centro**.
6. Para desligar: escolha `voice_brain` = `off` e reinicie o add-on. Ou escolha de novo o agente antigo no assistente de voz.

**Limites conhecidos:** se o assistente local do Home Assistant demorar mais de 5 segundos, o pedido vai ao centro, mas o Home
Assistant pode terminar a ação dele depois; uma ação de alternar pode então acontecer duas vezes. A confirmação depende da classe e
dos nomes: um relé (`switch`) que abre um portão e cujo nome não diz isso (por exemplo, "Motor") não pede o "sim", nem no centro nem
no add-on. Dê nomes claros a esses aparelhos (com "portão", "garagem"...), ou não os exponha ao assistente de voz.

## WhatsApp da família (`whatsapp_brain`, 0.4.0)

Um membro desta casa cadastrado pela IQ escreve ao WhatsApp da IQ ("apaga as luzes da sala", "liga o ar em 22"). Com as duas chaves
ligadas, o assistente do centro entende o pedido e **a casa age**, pela mesma lista fechada da voz:

- a opção `whatsapp_brain` do add-on em `on` ou `direct` (vazia ou `off` = desligada); e
- a chave **Família no WhatsApp** desta casa, no centro (só a IQ liga; ela vem desligada, e tem um teto de gasto por dia só dela).

**Com a opção vazia ou `off`, nada mudou:** o add-on recusa o pedido e não executa nada. Ela não liga o roteador de voz.

| Opção | O que a casa faz por mensagem |
| --- | --- |
| `off` (ou vazia) | Nada. O membro recebe uma frase dizendo que a casa ainda não atende pelo WhatsApp. |
| `on` | Luzes, relés, ventiladores, ar, som, controles, cortinas, cenas e scripts da lista fechada. **Nunca** abre portão, garagem, porta ou janela, nunca destranca e nunca liga relé, cena ou script com nome de portão, garagem, fechadura ou alarme: o membro recebe a resposta dizendo para usar o painel. |
| `direct` | O mesmo e, **só para o membro que a IQ liberou** ("Pode abrir portão e fechadura sem confirmar"), também essas ações, na hora e sem pergunta. Para os outros membros, como em `on`. |

### Como funciona

1. O centro recebe a mensagem e confere, para a casa em que o membro está: a chave da casa, o add-on pareado e com contato, na versão
   0.4.0 ou mais nova, a opção `whatsapp_brain` (que o add-on diz no heartbeat) e o teto do dia. Faltando algo, o membro recebe uma
   frase curta dizendo o quê, e nada vai à IA.
2. O centro guarda o texto **só na memória** e manda ao add-on a tarefa `text_turn`, com um código de uso único (`origin`): **nunca o
   texto**.
3. O add-on lê os aparelhos expostos ao assistente de voz e abre um pedido ao centro igual ao da voz (`voice-turn`), com o código, o
   fuso, a cidade (`voice_city`) e os aparelhos: sem o assistente local, sem cômodo e sem nome de quem escreveu.
4. Cada ação que o centro pede é conferida pelo add-on como na voz (lista fechada, aparelhos deste pedido e ainda expostos, campos e
   limites). Uma ação de portão, garagem, porta, janela, fechadura ou alarme só passa quando vem marcada como direta pelo centro **e** a
   opção é `direct`. O resto é recusado e nada é chamado.
5. O add-on responde a tarefa só com o resultado. A resposta ao membro é escrita pelo centro e sai pelo WhatsApp: **nunca passa pela
   casa**.

Cada pedido por mensagem roda numa linha própria do add-on (no máximo 2 ao mesmo tempo), então a busca de tarefas nunca espera. O pedido
inteiro tem até 50 segundos; o centro espera até 60.

### Em que casa a mensagem age (**WhatsApp age em**, 0.4.1)

Um membro com **mais de uma casa** na lista dele tem um "lugar atual": é nele que o pedido age. Ele troca mandando "lugar" ao WhatsApp
da IQ ou, desde a 0.4.1, **aqui**, na aba **Estado**, no bloco **WhatsApp age em**:

- O bloco mostra **só o membro cujo nome é o do usuário do Home Assistant** que abriu a aba. Compara-se o nome de exibição do usuário
  com o nome do membro, sem diferença de maiúsculas nem de acentos: iguais, ou com a primeira palavra igual. Se mais de um membro servir,
  nenhum aparece. **Nunca lista outros membros.**
- Com par, o bloco mostra os lugares dele em botões de escolha, o atual marcado, e o botão **Salvar**. Depois de salvar, a página lê o
  centro de novo e mostra o lugar que está valendo; a próxima mensagem já age nele.
- Sem par, com um lugar só, com a opção `whatsapp_brain` desligada, ou se o centro não responder (ou for mais antigo), o bloco é uma frase
  simples, sem formulário. Se o salvar falhar, nada é dado como salvo: a página mostra o lugar que o centro tem.
- O add-on lê os lugares **toda vez** que a página abre, então uma troca feita por mensagem aparece aqui. O centro só responde para esta
  casa (os membros que têm esta casa como base) e nunca manda telefone. Para quem tem mais de um lugar, a resposta a um pedido começa com
  o nome da casa onde o pedido agiu ("Casa da Praia: ...").
- Como o bloco acha a pessoa pelo nome, cada pessoa da casa deve entrar no Home Assistant com o próprio usuário, com o nome dela.

### O que fica registrado

Só números e códigos: uma linha por pedido no registro do add-on (`WhatsApp (whatsapp_brain): <resultado> em <ms>; idas e voltas, ações
feitas, ações recusadas`) e, na aba **Estado**, a linha **WhatsApp da família** (a opção, os pedidos desde o início e o último
resultado). **Nunca** o texto da mensagem, a resposta, nomes ou estados.

### Ligar o WhatsApp da família (passos)

1. Peça à IQ para cadastrar os membros e ligar a chave **Família no WhatsApp** desta casa no centro.
2. Nas opções do add-on, escolha `whatsapp_brain` = `on` (ou `direct`, se a IQ for liberar portão e fechadura para algum membro).
3. Reinicie o add-on. Na aba **Estado**, confira a linha **WhatsApp da família**.
4. Para desligar: escolha `whatsapp_brain` = `off` e reinicie o add-on. Ou peça à IQ para desligar a chave da casa.

## Automações pelo painel (`automations_panel`, 0.5.0)

Um administrador da casa abre a página **Automações** do cartão do painel e escreve (ou fala) o que a casa deve fazer sozinha ("quando a
porta da frente abrir depois das dez da noite, acende a luz da sala"). O centro IQ monta a proposta em frases simples (quando, se,
então). A pessoa confere, ajusta se quiser e toca em **Aprovar e ligar**. Só então o centro grava a automação na casa, com backup e
desfazer. Precisa das duas chaves:

- a opção `automations_panel` do add-on em `on` (vazia ou `off` = desligada); e
- a chave **Automações pelo painel** desta casa, no centro (só a IQ liga; ela vem desligada e tem um teto de gasto por dia só dela).

**Com a opção vazia ou `off`, nada mudou:** o add-on responde às chamadas do cartão só com "desligado" e não pergunta nada ao Home
Assistant nem ao centro. A opção não liga o roteador de voz e não abre porta nova.

### Como funciona

1. O cartão acha o add-on pelo Supervisor, abre a sessão de ingress com o usuário que está logado e chama o add-on em `/painel/v1/...`,
   na mesma origem. Ninguém de fora chega: o add-on só aceita o proxy de ingress do Supervisor.
2. O add-on confere, nesta ordem: a opção ligada; o token anti-CSRF em todo `POST` (cabeçalho `X-IQ-Csrf`, que a chamada `state`
   entrega e que vale só para aquele usuário do Home Assistant); e se o usuário é **administrador**. Para isso ele pergunta ao próprio
   Home Assistant (websocket `config/auth/list`): vale o dono ou quem está no grupo de administradores, ativo, e nunca um usuário do
   sistema. A resposta fica guardada por 1 minuto. **Se não der para conferir, a resposta é "só administrador"**: nunca libera.
3. Cada chamada do cartão vira **uma** rota do centro, no contrato 2, com o usuário (id e nome de exibição: o nome vira o autor da
   proposta no centro):

   | Chamada do cartão | Rota do centro | O add-on |
   | --- | --- | --- |
   | `GET state` | `POST automation-state` | acrescenta o token; responde "desligado", "só administrador" ou "central sem resposta" quando não dá para usar |
   | `POST draft` `{text, base?}` | `POST automation-draft` | repassa (texto de 3 a 600 caracteres) |
   | `GET draft?id=` | `POST automation-draft-get` | repassa "montando", "pronta" ou "falhou"; valida na casa quando o centro pede (abaixo) |
   | `POST act` `{id, action, name?}` | `POST automation-act` | repassa (aprovar, descartar, incluir a sugestão, renomear, desfazer, excluir) |
   | `GET list` | `POST automation-list` | repassa as automações criadas pelo painel, com o `entity_id` de cada uma |

4. **Validação na casa.** Quando a IA termina, o centro pede ao add-on para conferir a proposta (e a sugestão, se houver). O add-on roda o
   `validate_config` do Home Assistant nos gatilhos, condições e ações de cada uma e manda o resultado ao centro na mesma hora. A proposta
   só aparece no cartão se o Home Assistant aceitou; a sugestão recusada some. Se o Home Assistant não responder agora, o cartão continua
   esperando e o add-on tenta de novo na próxima pergunta (o centro desiste de um rascunho parado há 2 minutos).
5. **Aprovar, desfazer e excluir** gravam na casa pelas tarefas de sempre do centro (backup, escrita pela API de configuração, leitura
   de volta e reversão). Cada chamada do cartão roda numa linha própria do servidor da aba; a busca de tarefas continua na linha dela, então
   a casa responde às tarefas enquanto o cartão espera (até cerca de 1 minuto).
6. O centro não sabe o `entity_id` que o Home Assistant dá à automação. O add-on o acha nos estados da casa (a automação cujo
   `attributes.id` é o id dela) e preenche, para o cartão mostrar a chave e o **Testar agora**. A chave e o teste são do próprio cartão,
   com a sessão de quem está logado; o add-on nunca liga nem dispara nada.
7. Recusas do centro (teto do dia, outro pedido em andamento, mudou na casa, a gravação falhou...) chegam ao cartão com a frase do
   centro. Um centro mais antigo, sem essas rotas, ou sem resposta vira uma frase simples, e nada muda na casa.

### O que fica registrado

As palavras do pedido passam pelo add-on **só na memória**, durante a chamada (o centro guarda o pedido junto da automação, como o dono
decidiu). Nada do pedido, da proposta ou do erro do Home Assistant vai ao registro do add-on ou a arquivo: o registro guarda só códigos
(por exemplo, `a central não respondeu bem a automation-list (http_404)`).

### Ligar as automações pelo painel (passos)

1. Peça à IQ para ligar a chave **Automações pelo painel** desta casa no centro.
2. Nas opções do add-on, escolha `automations_panel` = `on`.
3. Reinicie o add-on. Na aba **Estado**, confira a linha **Automações pelo painel**.
4. Confira que quem vai usar a página é administrador no Home Assistant (**Configurações → Pessoas → Usuários**).
5. Para desligar: escolha `automations_panel` = `off` e reinicie o add-on. Ou peça à IQ para desligar a chave da casa.

## Problemas comuns

- **"A plataforma recusou o código"**: o código está errado, venceu ou já foi usado. Peça outro.
- **"Sem contato com a plataforma"**: confira a internet da casa. O add-on tenta de novo sozinho.
- **"A plataforma desconectou esta casa"**: a casa foi despareada. Peça um código novo.
- **Falar agora não fala**: escolha o alto-falante e o motor de voz e toque em **Salvar** antes.
- **Repetir o último está desligado**: ainda não houve um Bom dia falado no alto-falante desde a atualização, ou o último tem mais de
  20 horas. Toque em **Falar agora** e, depois da fala, o botão liga. Se a aba diz que o áudio não está mais na pasta de mídia,
  confira se alguém apagou a pasta `iq-edge` e se o add-on está na versão 0.2.6 ou mais nova.
- **"IA pelo centro: sem resposta"** na aba **Estado**: o Bom dia saiu com o texto por regra. Confira a internet da casa e o
  pareamento. A plataforma aceita 6 pedidos por hora e 30 por dia de cada casa.
- **"Evento iq_bom_dia: sem conexão com o Home Assistant"**: o add-on tenta de novo sozinho. Se continuar, reinicie o add-on.
- **Voz: "Error contacting webhook: HTTP 401"**: o usuário ou a senha da entrada estão errados. Copie de novo na aba **Assistente**.
- **Voz: "Cannot connect to host"**: o endereço está errado ou o add-on está parado. O nome do add-on também aparece na página
  **Informações** dele.
- **Voz: tempo esgotado**: aumente o **Tempo limite** da entrada (90 segundos ou mais).
- **O roteador fala que não há assistente configurado**: preencha `voice_agent_url` (ou `voice_agent`) e reinicie o add-on. Se o
  endereço já está preenchido, o roteador o recusou: veja as regras em **Opções do roteador**. O registro do add-on diz que o
  endereço foi recusado (sem mostrá-lo).
- **O roteador fala que o assistente escolhido é ele mesmo**: o endereço aponta para o próprio roteador. Use o do assistente antigo.
- **O roteador fala que não conseguiu falar com o assistente**: o assistente por endereço não respondeu. Na aba **Assistente**, o
  **Último problema** diz o motivo: `agent:offline` (fora do ar), `agent:timeout` (mais de 90 segundos), `agent:http_5xx` (erro do
  assistente) ou `agent:http_401` (usuário ou senha do assistente errados).
- **"Plano B" alto na aba Assistente**: a plataforma está lenta ou fora, ou o assistente local não entendeu os pedidos simples.
- **"Conversa sem resposta" alta na aba Assistente**: quem responde a conversa falhou, e os pedidos foram ao assistente principal
  (nada se perde). O **último motivo** diz por quê. `center:off` é normal enquanto o dono não liga a conversa nos Ajustes do centro.
  `center:limit`, `center:no_key` e `center:error` são do centro. `center:offline` e `center:timeout` são de rede. `home:...` é do
  agente de conversa da casa (fora do ar, erro, mais de 30 segundos ou o agente do próprio roteador: `home:itself`).
- **Voz pelo centro fala "O controle por voz ainda não está ligado nesta casa"**: a opção `voice_brain` está ligada, mas a chave da
  casa no centro não. Peça à IQ para ligar.
- **Voz pelo centro: "Ações recusadas pelo add-on" sobe na aba Assistente**: o centro pediu algo que o add-on não aceitou (aparelho
  que não está mais exposto, ação fora da lista ou sem a confirmação). Nada foi feito. Se a aba **Último resultado** mostra
  `error:...`, o centro não respondeu (o código diz o motivo, por exemplo `error:offline` ou `error:rate`).
- **Automações pelo painel: "Só um administrador pode criar automações por aqui"**: o usuário logado não é administrador, ou o add-on
  não conseguiu perguntar ao Home Assistant (o registro diz `não consegui conferir no Home Assistant se o usuário é administrador`).
- **Automações pelo painel: "desligadas nesta casa"**: a opção `automations_panel` está vazia ou `off`, ou a chave da casa no centro está
  desligada, ou o add-on não está pareado. O registro do add-on diz o motivo que o centro deu (`option_off`, `off`, `old_addon`...).
- **Automações pelo painel: "A central da IQ ainda não tem as automações pelo painel"**: o centro é mais antigo que o add-on. Nada muda
  na casa; espere a atualização do centro.

## Contrato v2 (para a equipe técnica)

Todas as chamadas vão do add-on para `{center_url}/api/edge/v1/` por HTTPS, com o cabeçalho `X-IQ-Edge-Contract: 2`. Depois do
pareamento: `Authorization: Bearer <credencial>` e `X-IQ-Edge-Home: <id da casa>`.

| Rota | Corpo | Resposta |
| --- | --- | --- |
| `POST pair` | `{code, hostname, addon_version, arch, ha_version}` | `{home_id, home_name, credential, poll_wait: 25, heartbeat_every: 300, contract: 2}` · 400/403 `code` |
| `GET jobs?wait=25` | — | 200 `{id, kind, request, deadline, contract}` ou 204 (sem tarefa; `Retry-After` quando o centro está cheio) |
| `POST jobs/<id>/result` | `{ok: true, status, data}` ou `{ok: false, error, detail}` | 200 · 404 tarefa desconhecida · 409 vencida ou já respondida |
| `POST heartbeat` | `{ha_version, addon_version, health: ok\|ha_unreachable, programs, whatsapp_brain, automations_panel: on\|off}` | 200 `{ok, heartbeat_every}` |
| `POST prefs` | `{prefs, user: {id, name}}` | 200 `{ok, version}` · 422 preferências inválidas |
| `POST rotate` | `{}` | 200 `{credential, previous_valid_until}` (a anterior vale mais 5 min) |
| `POST family-places` (0.4.1) | `{}` | 200 `{members: [{id, name, places: [{id, name}], current}]}` (só membros desta casa com mais de um lugar; nunca telefone) · 404 `route` num centro mais antigo |
| `POST family-place-set` (0.4.1) | `{member_id, place}` | 200 `{ok, current: {id, name}}` · 422 `invalid`, `member` ou `place` (nada muda) |
| `POST automation-state` (0.5.0) | `{}` | 200 `{ok, on: true, why: "", cap_usd, spent_today_usd, busy}` ou `{ok, on: false, why: "off", reason}` |
| `POST automation-draft` (0.5.0) | `{text, base?, user: {id, name}}` | 200 `{ok: true, draft}` · 200 `{ok: false, error, message}` |
| `POST automation-draft-get` (0.5.0) | `{id, results?: {main: {valid, error?}, suggestion?: {valid, error?}}}` | 200 `{ok: true, status: working\|checking\|ready\|failed, check?, proposal?, error?, message?}` · 200 `{ok: false, error, message}` |
| `POST automation-act` (0.5.0) | `{id, action, name?, user: {id, name}}` | 200 `{ok: true, proposal?}` · 200 `{ok: false, error, message}` |
| `POST automation-list` (0.5.0) | `{}` | 200 `{ok: true, items}` · 200 `{ok: false, error, message}` |
| `POST unpair` | `{user: {name}}` | 200 `{ok}` |
| `POST briefing-compose` | `{language, max_words, rules, house_state, facts: {names, weather, open, alarm}, candidates: [{source, limit, titles}], total_min?, total_max?}` (≤ 64 KiB) | 200 `{text, picks: [{source, indices}], model, words}` · 401/410 · 422 `invalid` · 429 `rate` · 502 `ai_failed` · 503 `no_key` |
| `POST voice-route` | `{text (1 a 500 caracteres), language}` | 200 `{route: local\|agent, category: simple\|compound\|config\|chat\|unknown, sensitive, confidence, engine: jev\|simulated\|none, reason, ms}` · 401/410/413/422/429/5xx |

Tipos de tarefa: `ha` (`{method, path, body?}`, só a lista abaixo), `prefs` (`{version, prefs}`), `preview` (`{prefs, language}`),
`ping` e, desde a 0.4.0, `text_turn` (`{origin}`: abre um `voice-turn` com `{origin, direct, time_zone?, city?, entities}`, sem `text`;
resposta `{ok: true, data: {outcome}}`, ou `refused` com `whatsapp_brain` desligada; ver **WhatsApp da família**). Lista permitida para `ha`, conferida de novo no add-on: `GET /api/config`, `GET /api/states`, `GET /api/states/<entidade>`,
`GET /api/services`, `GET/POST/DELETE /api/config/{automation,script,scene}/config/<id>` e `POST /api/config/core/check_config`.
Qualquer outra resposta é `forbidden`. Tarefa vencida (`deadline`) nunca roda. Erros: 401 credencial desconhecida ou revogada (o
add-on esquece a credencial), 429 limite (`Retry-After`), 413 corpo grande demais. As preferências seguem o formato v1 da
plataforma mais `schedule` `{time: "HH:MM", days: [0..6]}` (0 = segunda).

`briefing-compose` (0.2.0): uma tentativa, até 45 s (dentro de uma tarefa `preview`, termina antes do prazo dela). Qualquer erro
vira o texto por regra; o log guarda só o motivo curto (`rate`, `no_key`...), nunca o corpo. O add-on corta os campos nos
limites do centro antes de enviar (20 fontes, 30 títulos de 300 caracteres, 20 nomes de 80, 60 itens abertos de 120, clima e
alarme de 40, unidade só `C`/`F`) e manda `total_min`/`total_max` quando o Bom dia tem total de notícias. Em `facts.weather`
vão também `say_unit` (`false` no modo de unidade pelo idioma: a fala diz só "graus") e, com as duas unidades, `high2`/`low2`.
Fontes com o mesmo nome vão juntas, como uma fonte só. O Bom dia preparado manda `names`
vazio e `house_state: false`: o cumprimento e a casa entram na hora da fala.

**Contrato v3 (0.3.0, só com `voice_brain` em `on`):** uma rota a mais, `POST voice-turn`, a única chamada feita com
`X-IQ-Edge-Contract: 3` (as outras continuam com `2`). Começar: `{text (1 a 500), language?, conversation_id, room?, speaker?,
time_zone?, city?, entities: [{id, name?, area?, state, attrs?}]}` (até 400 aparelhos; todo `cover` leva `attrs.device_class`, `null`
quando o Home Assistant não tem; corpo até 480 KiB, cortando os últimos aparelhos). Continuar: `{turn_id, results: [{id, ok, states? |
entities? | error}]}`. Resposta: `{status: "calls", turn_id, calls}` ou `{status: "done", outcome, speech, continue_conversation,
pending?}`. Cada ida e volta tem até 35 s; o pedido inteiro, 45 s; cada chamada ao Home Assistant, 10 s. Erros 400, 401, 404, 409,
410, 413, 422, 429 e 5xx viram uma frase curta (tabela em **Frases de falha**). O add-on confere de novo, antes de chamar o Home
Assistant, a lista fechada, os aparelhos deste pedido e ainda expostos, os campos e a confirmação (ver **O que o add-on confere
sozinho**). O texto, os aparelhos e a fala vão só no corpo da chamada: nunca no registro, em contador ou em erro.

**Automações pelo painel (0.5.0, só com `automations_panel` em `on`):** o cartão chama o add-on em `/painel/v1/<nome>` (ingress, JSON; todo
`POST` com `X-IQ-Csrf`; 401 para token errado, 403 para quem não é o proxy do Supervisor, 404 e 405 para nome e método errados; as recusas
legíveis são 200 `{ok: false, error, message}` com os códigos `off`, `not_admin`, `center`, `cap`, `busy`, `invalid`, `gone`, `changed`,
`failed`). Cada chamada é uma das cinco rotas acima, uma tentativa: 8 s de espera (`automation-act`: 75 s, porque aprovar, desfazer,
excluir e renomear uma automação ligada esperam as tarefas `ha` desta casa). Em `checking`, o add-on roda `validate_config` (websocket do Home Assistant) em `triggers`,
`conditions` e `actions` de cada `config` e chama `automation-draft-get` de novo com `results`; o cartão nunca recebe `checking`. Um
centro sem as rotas (404 `route`), sem resposta ou não pareado vira `center` (ou `off`, sem pareamento) com uma frase.

`voice-route` (0.2.5): uma tentativa e cerca de 2 s no total; depois disso o pedido segue para o assistente. Qualquer erro (401, 410,
413, 422, 429, 5xx, tempo esgotado, resposta fora do formato) vira "assistente". Texto com mais de 500 caracteres nem vai à
plataforma. `sensitive: true` nunca fica local, e o add-on nunca troca `agent` por `local`. O texto vai só no corpo da chamada:
nunca no registro, em contador ou em erro.

## English

IQ Edge connects this home to the IQ Autom8 platform (no Nabu Casa, no open port: the add-on calls the platform over HTTPS). Install
it from the repository `https://github.com/IQ-Automate/iq-edge`, then type the 6-digit pairing code from IQ in the **IQ** tab →
**Status** (or in the add-on's options). The **Good morning** page edits the spoken morning summary, its speaker and its schedule.
The platform's jobs can read the home and apply only approved automations, scripts and scenes; they never call a service (still true
in 0.3.0: the jobs channel still cannot act). Since 0.3.0, only when the option `voice_brain` is `on` AND the home's switch is on in the
center (off by default), a request spoken in this home can make the center's assistant act in the home (see the last paragraph).
Since 0.2.0 the good morning text is written by the platform's AI (the key stays on the platform; the home sends only the
summary's data) and falls back to the rule text; it is prepared ahead so it is spoken at once; and an automation can trigger it
with the event `iq_bom_dia` (optional `event_data: {language: en}`). When the speech ends, the add-on fires the event
`iq_bom_dia_done` (`spoken`: true or false, `language`), so an automation can wait for it, for example to start the background
music. The good morning options (`weather_entity`, `temp_sensor`, `satellite`, voices, waits, `card_seconds`, `prepare_minutes`,
`prepare_at`, `greet_names`, `trash_organic_days`, `trash_recycling_days`) are in the add-on's configuration. Since 0.2.4, on the
weekdays marked in `trash_organic_days` and `trash_recycling_days` (written in English: `monday` to `sunday`), every good
morning ends with a fixed reminder to take the trash out (in the home's time zone); empty means no reminder. Since 0.2.3 an empty option means the IQ default: the speech
plays over the TV or music (`speaker_busy: interrupt`), says only "Good morning." with no names (in the speech, on the Home card
or in the request to the platform), and, with ElevenLabs, uses the IQ voice. `speaker_busy: voice`, `greet_names: true` and a
voice id in `tts_voice` bring back the old behavior.

Since 0.2.6 the add-on keeps the audio of the last good morning it spoke on the speaker (in Home Assistant's media folder, file
`iq-edge/bom-dia.mp3`, for 20 hours; never the text) and can play it again with the button **Repeat the last one** (next to **Speak now**)
or with the event `iq_bom_dia_repeat` (an automation or script step `- event: iq_bom_dia_repeat`). The repeat plays that same file with
`media_player.play_media` and never asks the voice engine for anything, so it costs nothing on ElevenLabs. It plays on the speaker chosen now,
at the good morning volume, and does not fire `iq_bom_dia_done`. It plays nothing when no good morning is saved, when the saved one is
over 20 hours old, when the file is gone or while a good morning is being spoken (the tab says why). Two repeat events less than a minute
apart play once.

Since 0.2.5 the add-on is also a voice router. It runs only when `voice_agent` (an entity) or `voice_agent_url` (an address) is set;
with every voice option empty, or with only `voice_route`, the add-on is what 0.2.4 was (no listener, no new file), and the
**Assistant** tab says the router is off. It listens on port 8098 (only on Home Assistant's internal network; the Supervisor
does not publish it on the host) for the community integration Webhook Conversation, with Basic authentication (user `iq`, a
password made on the first start and shown in the **Assistant** tab). For each spoken request it asks the platform (`voice-route`,
about 2 s at most) where it goes: simple requests go to Home Assistant's local assistant, the others (and every sensitive one: lock,
alarm, garage, turn everything off) go to the agent. If the platform cannot answer, or the local assistant does not understand, the
request goes to the agent: the home never loses its assistant. The agent is chosen by address (`voice_agent_url`, with
`voice_agent_user` and `voice_agent_password` if it asks) or by entity (`voice_agent`); the address wins. With an address, the request
is handed over untouched (the same bytes Home Assistant sent, so the agent keeps `user_id`, `device_id`, `device_info` and the exposed
entities) and the agent's answer goes back unchanged. With an entity only the words go: who is speaking and the device are lost.
The address must be `http` or `https`, with no user or password inside and not this add-on's own listener; an agent that is down, slow
(90 s) or answers 5xx gives a spoken sentence. `voice_route` is `on` (default), `observe`
(always the agent, the platform's decision is only counted) or `off` (the platform is never asked). The text of a request is never
logged, shown or kept, and neither are the agent's address, user and password.

For a home that already uses Webhook Conversation: keep the old entry as it is; fill `voice_agent_url`, `voice_agent_user` and
`voice_agent_password` with the same address, user and password the old entry uses; restart the add-on; open the **Assistant** tab
to get the router's address, user and password; add a NEW entry of the integration with them (timeout 90 s); choose the new agent in
the voice assistant. To go back, choose the old agent again. Known limit: the local path does not know the speaker's device or room,
so a request that depends on "this room" falls back to the agent.

Since 0.2.7 chat and general questions have their own destination. With `voice_route` on, where each request goes: simple requests go
to Home Assistant's local assistant; chat and general questions are answered by the center's Claude (with web search; it needs no option:
the center decides and says "off" until the owner turns it on in the center's Settings) or, if the optional `voice_chat_agent` (a
`conversation.*` entity) is set, by that chat agent instead (only the words, the language and the conversation id reach it); everything
else (compound, configuration, questions about the house that depend on history or cameras, any category the platform does not classify
yet) and every sensitive request goes to the main agent (`voice_agent_url` or `voice_agent`). If whoever answers the conversation does
not (off, no key, limit, error, slow, offline, not paired, or the chat agent is the router itself) the request goes to the main agent at
once and the **Assistant** tab counts it, with the last reason as a code. The home gets no key: the text goes to the center and to
Anthropic and is not stored there. To follow a conversation the router sends the center the last 3 exchanges of the same conversation id
(600 characters each), kept only in memory for 30 minutes (never in a file, log or the tab); an exchange that went to the main agent is
not in it. Text over 500 characters is not sent to the center, which has 25 s to answer. With `observe` nothing is diverted, the center is
not asked for the conversation, and the tab counts how many conversations would go; with `off` nothing changes. `voice_chat_agent` on its
own does not turn the router on. The chat agent must NOT be able to control the house: create it without Home Assistant control and with
no exposed entities.

Since 0.3.0 (contract v3) the option `voice_brain` (`off` when empty) changes the promise for this home: with `on`, each spoken request
goes first to Home Assistant's local assistant (5 s; its answer is spoken when it acted or answered, or when it understood and failed; the
request goes on only when it did not understand, found no such device or did not answer) and then to the center's brain (`voice-turn`,
the only call sent with contract 3), which may make the home ACT, only through the closed list of actions (lights, switches, fans,
climate, media players, remotes, covers, locks, scenes and scripts, with fixed data fields and limits; never alarms, configuration,
events or templates) and only on the devices exposed to voice that this request sent. Opening a cover that is not a shade, curtain,
blind, awning or shutter (by its `device_class`; a cover without one counts), unlocking, and a relay, scene or script named for a
gate, garage, lock or alarm need a spoken yes in the next request of the same conversation within 30 s; closing, stopping and locking
do not. The add-on checks all of this again on its own before calling Home Assistant (the closed list, the devices of this request and
still exposed, read fresh from Home Assistant's expose list, the data fields, and its own memory of the question), refuses anything
else, and, in a home that exposes a device needing a yes (or whose exposure cannot be read), keeps the local assistant away from
open, raise, unlock and disarm verbs (sobe, levanta, alza, lift, up...), words such as gate or garage, "all" with a cover verb and the
names of those devices (it has no confirmation step). It sends the words, the
language, the conversation id, the area of the device that heard, the speaker's name, the time zone, the city (`voice_city`) and the
exposed devices (name, area, state, a few attributes; at most 400). When the center asks to keep listening, the speech is made to end
with "?" (that is what makes Home Assistant listen again). The classifier, the chat answerer and the old agent are not used; a failure is
a short spoken sentence, with no other agent. Only numbers and codes are logged. With the option off nothing changed, and the jobs
channel still cannot act.

Since 0.4.0 the option `whatsapp_brain` (`off` when empty) lets a member of this home registered by IQ, writing to the IQ business
WhatsApp, make the home act through the same closed list, when the home's switch is on in the center too. The center sends a job
`text_turn` with a one-time `origin` (never the words); the add-on opens a `voice-turn` with it (no local assistant, no room, no speaker),
checks every call as for voice and answers the job with the outcome only (the reply to the member never comes to the home). With `on`,
opening a gate, a garage or a door, unlocking and a relay, scene or script named for them are never done by message; with `direct`, they
are, only when the center marks the call `direct` (a member IQ allowed) and the option is `direct`. Each text turn runs in its own thread
(at most 2), the heartbeat reports the option, and the **Status** page shows it. With the option off nothing changed.

Since 0.4.1 the **Status** page has a block **WhatsApp acts in** (with the option on): a family member who has more than one place picks
where his WhatsApp requests act. The block shows only the member whose name is the signed-in Home Assistant user's (display name against
member name, lower case and accents ignored; equal, or the same first word; if two members fit, none), never another member. It reads the
places from the center every time the page opens, so a change made by message shows there; after saving it reads again and shows the
place in force. With no match, one place only, the option off, or a center that does not answer (or is older), it is one plain line and no
form; a failed save is never assumed saved.

Since 0.5.0 the option `automations_panel` (`off` when empty) lets an ADMINISTRATOR of this Home Assistant ask for an automation by text or
voice on the home dashboard card (page **Automações**), when the home's switch is on in the center too. The center drafts it in plain words
and nothing changes in the home before he approves it (the write has a backup and an undo, through the center's usual jobs). The card calls
this add-on through ingress (`/painel/v1`: `state`, `draft`, `draft?id=`, `act`, `list`; no new port); each call becomes one edge route of
contract 2 (`automation-state`, `automation-draft`, `automation-draft-get`, `automation-act`, `automation-list`). The add-on accepts only
the Supervisor's ingress proxy, only with the option on, only with the anti-CSRF header `X-IQ-Csrf` on every POST (tied to the Home
Assistant user), and only for an admin: it asks Home Assistant itself (websocket `config/auth/list`: the owner or the administrators group,
active, not a system user; kept 1 minute) and refuses when it cannot tell. Before a proposal is shown, the add-on runs Home Assistant's own
`validate_config` on its triggers, conditions and actions (and the suggestion's) and sends the results to the center; it fills the
automation's `entity_id` from the home's states. Since 0.5.1 a proposal may carry `change` (`{name, text}`, or `null` for a new automation:
the proposal changes an automation that already exists); it passes only with `name` (1 to 120 characters) and `text` (0 to 200), else `null`.
Each panel call runs in its own thread of the tab's server, so the job poll keeps running
the center's jobs while an approval waits. The words of a request stay only in memory during the call; the log gets codes only. With the
option off nothing changed.
