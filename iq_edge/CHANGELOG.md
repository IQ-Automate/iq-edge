# Changelog

## 0.5.1

- **A página Automações agora também muda uma automação que já existe.** Quando o pedido muda uma automação da casa (feita na tela de
  automações, pela plataforma ou por este painel), a proposta traz o aviso `change` (`name`: o nome de antes; `text`: uma frase do que
  muda). O add-on repassa o aviso ao cartão: só quando ele traz `name` (1 a 120 caracteres) e `text` (até 200); qualquer outra coisa vira
  `null`. Um centro mais antigo, que não manda o aviso, continua igual. **Sem opção nova.**

## 0.5.0

- **Automações pelo painel, só com a opção nova `automations_panel` ligada.** Com `automations_panel` em `on` **e** com a chave da casa
  ligada no centro (ela vem desligada), um **administrador** do Home Assistant pede uma automação por texto ou voz no cartão do painel da
  casa (página **Automações**). O centro escreve a proposta em frases simples; **nada muda na casa antes de ele tocar em "Aprovar e
  ligar"**, e toda mudança tem backup e desfazer no centro. **Com a opção vazia ou `off`, nada mudou**: o add-on responde a essas chamadas
  só com "desligado" e não pergunta nada ao Home Assistant nem ao centro.
- O add-on é a ponte entre o cartão e o centro. O cartão chama o add-on pelo ingress do Home Assistant (`/painel/v1`, na mesma origem, com
  a sessão de quem está logado; **sem porta nova**). Cada chamada vira **uma** rota do centro, no contrato 2: `state` →
  `automation-state`, `draft` → `automation-draft`, `draft?id=` → `automation-draft-get`, `act` → `automation-act`, `list` →
  `automation-list`. As recusas do centro chegam ao cartão com o código e a frase dele; um centro mais antigo (sem as rotas) ou sem
  resposta vira uma frase simples (`center`).
- **Só administrador.** O add-on só aceita a chamada do proxy de ingress do Supervisor, com a opção ligada e quando o usuário do Home
  Assistant é administrador: ele pergunta ao próprio Home Assistant (websocket `config/auth/list`: dono ou grupo de administradores,
  ativo, que não seja usuário do sistema) e guarda a resposta por 1 minuto. **Se não der para conferir, recusa.** Todo `POST` leva o
  token anti-CSRF que `state` entrega (cabeçalho `X-IQ-Csrf`, ligado ao usuário do Home Assistant); token errado = 401, e o cartão abre
  outra sessão e tenta de novo uma vez.
- **Validação na casa.** Antes de a proposta aparecer, o add-on roda o `validate_config` do próprio Home Assistant (websocket) nos
  gatilhos, condições e ações da proposta e da sugestão, e manda o resultado ao centro. A sugestão recusada some; a proposta recusada vira
  uma frase de falha. Se o Home Assistant não responder agora, o cartão continua esperando e o add-on tenta na próxima pergunta.
- O add-on preenche o `entity_id` da automação (`automation.…`) pelos estados do Home Assistant, para o cartão mostrar a chave e o
  "Testar agora". Aprovar, desfazer e excluir esperam o centro gravar na casa pelas tarefas de sempre (backup, escrita, leitura de
  volta): a chamada do painel roda numa linha própria do servidor da aba, e a busca de tarefas continua na linha dela, sem esperar.
- O heartbeat diz ao centro a opção `automations_panel`. A aba **Estado** ganha a linha **Automações pelo painel**. As palavras do pedido
  passam pelo add-on só na memória, durante a chamada: nunca vão ao registro nem a arquivo. O registro guarda só códigos.

## 0.4.1

- **"WhatsApp age em", na aba Estado.** Um membro da família que tem **mais de um lugar** (mais de uma casa) escolhe aqui em que casa os
  pedidos dele por WhatsApp agem. O bloco só tem formulário com a opção `whatsapp_brain` em `on` ou `direct`. Ele mostra **só o membro
  cujo nome é o do usuário do Home Assistant** que abriu a aba: o nome de exibição e o nome do membro, sem diferença de maiúsculas nem de
  acentos, iguais ou com a primeira palavra igual (se mais de um membro servir, nenhum). Sem par, com um lugar só ou com a opção
  desligada, o bloco é **uma frase simples e não tem formulário**. Nunca lista outros membros.
- Com par: os lugares dele em botões de escolha, o atual marcado, e um botão **Salvar**. O add-on lê os lugares no centro **toda vez** que a
  página abre (uma troca feita por mensagem aparece aqui) e, depois de salvar, lê de novo e mostra o lugar que está valendo. Se o centro
  não responder, recusar ou for mais antigo (sem as rotas novas), aparece uma frase de falha e nada é dado como salvo.
- Duas chamadas novas ao centro, no contrato 2: `family-places` (lê os membros desta casa com mais de um lugar) e `family-place-set`
  (troca o lugar de um deles). O centro só responde para a casa que chama; o telefone de ninguém vem. **Sem opção nova** e sem
  mudança para quem usa a 0.4.0: o add-on continua a fazer o que fazia.

## 0.4.0

- **WhatsApp da família, só com a opção nova `whatsapp_brain` ligada.** Com `whatsapp_brain` em `on` **e** com a chave da casa ligada no
  centro (ela vem desligada), um membro desta casa cadastrado pela IQ que escreve ao WhatsApp da IQ pode fazer o assistente do centro
  **agir na casa**, pela mesma **lista fechada** da voz. Por mensagem não há pergunta de confirmação: com `on`, a casa **nunca** abre
  portão, garagem ou porta nem destranca por mensagem; com `direct`, isso também, só quando o centro marca a ação como direta (membro que a
  IQ liberou) e o add-on confere de novo que a opção é `direct`. **Com a opção vazia ou `off`, nada mudou**: o add-on recusa o pedido e
  não executa nada.
- Como funciona: o centro manda uma tarefa nova, `text_turn`, que leva só um código de uso único (`origin`), **nunca o texto** da
  mensagem. O add-on abre um pedido igual ao da voz (`voice-turn`, contrato 3) com esse código, o fuso, a cidade e os aparelhos expostos
  ao assistente, sem o assistente local, sem cômodo e sem nome. O centro tem o texto; o add-on confere cada ação como na voz e responde a
  tarefa só com o resultado. A resposta ao membro nunca passa pela casa. O canal de tarefas **ainda não pode agir** sozinho: a única
  tarefa nova só abre esse pedido, e só com a opção ligada.
- Cada pedido por mensagem roda numa linha própria (no máximo 2 ao mesmo tempo): a busca de tarefas nunca espera por ele.
- O heartbeat diz ao centro a opção `whatsapp_brain`, para a tela da casa mostrar se ela pode agir por mensagem.
- A aba **Estado** ganha a linha **WhatsApp da família** (opção e números desde o início). O registro guarda só números e códigos:
  `WhatsApp (whatsapp_brain): <resultado> em <ms>; ...`. Nunca o texto, a resposta, nomes ou estados.

## 0.3.0

- **A promessa mudou, só com a opção nova `voice_brain` ligada.** Com `voice_brain` em `on` **e** com a chave da casa ligada no centro
  (ela vem desligada), um pedido falado nesta casa pode fazer o assistente do centro **agir na casa**, só pela **lista fechada** de
  ações (luzes, relés, ventiladores, ar, som, controles, covers, fechaduras, cenas e scripts, com campos e limites fixos; nunca alarme,
  configuração, evento ou modelo de texto) e com uma **confirmação falada** para abrir portão, garagem, porta ou janela (todo cover que
  não é cortina ou persiana pela `device_class`, e o cover sem classe), destrancar e ligar um relé, cena ou script com nome de portão,
  garagem, fechadura ou alarme. Fechar, parar e trancar não pedem confirmação. **Com a opção desligada, nada mudou**: o add-on é o da
  0.2.7 e não executa nada para o centro. O canal de tarefas da plataforma **ainda não pode agir**: ele só lê a casa e grava
  configuração aprovada.
- O caminho de um pedido com `voice_brain` ligada: primeiro o **assistente local** do Home Assistant (até 5 s; a resposta dele é
  falada quando ele agiu, respondeu ou entendeu e falhou; o pedido segue só quando ele não entendeu, não achou o aparelho ou não
  respondeu); depois o **centro** (`voice-turn`, contrato 3). Numa casa que expõe um aparelho que pede confirmação para abrir, o
  assistente local é pulado quando a frase tem um verbo de abrir, subir, destrancar ou desarmar (abre, sobe, levanta, ergue, sube,
  alza, open, raise, lift, up...), uma palavra como portão ou garagem, "tudo"/"todas"/"all" com um verbo de cover, ou o nome de um
  desses aparelhos, porque ele abre sem perguntar. Numa casa só com cortinas e persianas, ele recebe esses pedidos. O classificador, a conversa geral e o
  assistente antigo não são usados nesse modo, e não há assistente de reserva: uma falha vira uma frase curta na hora.
- **O add-on confere tudo de novo, sozinho,** antes de chamar o Home Assistant: a lista fechada (a mesma do centro), os aparelhos
  mandados neste pedido e **ainda expostos** à voz (lidos de novo no Home Assistant antes de cada grupo de ações), os campos e os
  limites, e a confirmação (ele mesmo lembra da pergunta por 30 s e libera a ação perguntada uma vez só). O resto volta ao centro como
  recusado e nada é chamado.
- Vão ao centro: as palavras, o idioma, o número da conversa, a área do aparelho que ouviu, o nome de quem falou, o fuso, a cidade
  (opção nova `voice_city`) e os aparelhos expostos à voz (nome, área, estado e poucos atributos; no máximo 400).
- A pergunta de confirmação (e toda resposta que pede para continuar) termina com "?", para o Home Assistant ouvir de novo sem a
  palavra de ativação. Sem isso, o "sim" com a palavra de ativação em até 30 s também vale.
- `voice_brain` sozinha liga o roteador (porta 8098), sem `voice_agent`. A aba **Assistente** ganha o bloco **Voz pelo centro**
  (respondidos pelo assistente local, pedidos ao centro, ações feitas, ações recusadas, sem resposta, tempo médio, último resultado).
  O registro guarda só números e códigos, nunca palavras, nomes ou estados.

## 0.2.7

- **Conversa e perguntas gerais** (o que a plataforma classifica como conversa, e que não é sensível) agora têm um destino próprio, em
  vez do assistente principal. Quem responde, nesta ordem:
  1. o **agente de conversa da casa**, se a opção nova `voice_chat_agent` (uma entidade `conversation.*` do Home Assistant) estiver
     preenchida. Só as palavras, o idioma e o número da conversa chegam a ele (como em `voice_agent`);
  2. com `voice_chat_agent` vazia, o **centro**: a plataforma responde com o Claude, com busca na internet. É o padrão IQ e não tem
     opção nova: o centro decide, e responde "desligado" enquanto o dono não ligar a conversa em Ajustes do centro. **A casa não
     recebe chave nenhuma.** O texto do pedido vai ao centro e à Anthropic e não é guardado lá;
  3. se 1 ou 2 não responder (sem resposta, erro, tempo esgotado, "desligado", sem limite, casa não pareada, ou o agente ser o
     próprio roteador), o pedido vai **ao assistente principal na mesma hora**, como antes, e a aba conta isso.
- O pedido simples continua indo direto ao assistente local do Home Assistant. Todo o resto vai ao assistente principal, como antes:
  pedido composto, de configuração, pergunta sobre a casa que depende de histórico ou de câmeras e qualquer tipo que a plataforma
  ainda não classifica. **Pedido sensível (tranca, alarme, garagem, apagar tudo) nunca vai ao agente de conversa nem ao centro**:
  vai sempre ao assistente principal.
- Para o Claude entender "não, eu perguntei...", o add-on manda ao centro as últimas trocas da mesma conversa (até 3 trocas, cada
  texto cortado em 600 caracteres). Esse histórico fica **só na memória** do add-on, por 30 minutos, por número de conversa: nunca em
  arquivo, nunca no registro, nunca na aba. Uma troca que foi ao assistente principal não entra nele. Texto com mais de 500
  caracteres não é enviado ao centro (vai ao assistente principal). O pedido ao centro tem no máximo 8.000 bytes: se o histórico
  passar disso, saem primeiro as trocas mais antigas, e o histórico sempre começa por uma fala de quem pergunta. O centro tem até 25
  segundos para responder.
- Modo `observe`: nada é desviado (tudo vai ao assistente principal) e o centro não é consultado para a conversa; a aba conta quantos
  pedidos de conversa **iriam**. Modo `off`: nada muda, a plataforma nunca é consultada. Sem `voice_agent` nem `voice_agent_url`, o
  roteador continua desligado: `voice_chat_agent` sozinha não liga nada.
- Aba **Assistente**: a linha **Conversa geral** diz "pelo centro" ou a entidade do agente de conversa. Números novos: conversa pelo
  centro, conversa pelo agente da casa, conversa sem resposta (foi ao assistente principal) com o **último motivo** em código
  (`center:off`, `center:limit`, `center:timeout`, `home:http_500`...) e, no modo `observe`, quantas iriam.
- O registro da partida cita o agente de conversa quando há um (a opção e a entidade, nunca senha nem endereço) e diz se a conversa
  vai "pelo centro". O texto dos pedidos, o histórico e as respostas nunca vão ao registro, à aba nem a contador.
- Cuidado: o agente de conversa da casa **não deve poder controlar a casa**. Crie-o sem a opção de controlar o Home Assistant e sem
  entidades expostas. A plataforma pode errar uma classificação, e o que protege a casa é o agente de conversa não ter controle.
  (O Claude do centro também não controla nada: só devolve uma frase.)
- **O que muda ao atualizar:** o roteador continua desligado sem `voice_agent` ou `voice_agent_url`. Com ele ligado e a conversa ainda
  desligada nos Ajustes do centro, o pedido de conversa faz uma consulta a mais ao centro (resposta "desligado") e vai ao assistente
  principal, como na 0.2.6; a aba mostra isso como "conversa sem resposta" com o motivo `center:off`.

## 0.2.6

- Botão novo **Repetir o último**, na aba **Bom dia**, ao lado de **Falar agora**: toca de novo o Bom dia que acabou de ser
  falado (por exemplo, para ouvir as notícias do dia outra vez). É o **mesmo áudio**: o add-on não gera a voz de novo e, por isso,
  a repetição **não gasta** a ElevenLabs.
- Evento novo `iq_bom_dia_repeat`: uma automação ou um script do Home Assistant dispara a mesma repetição (`- event:
  iq_bom_dia_repeat`). Dois eventos com menos de 1 minuto de diferença tocam uma vez só. O pedido é ignorado enquanto um Bom dia
  está falando. A repetição não dispara `iq_bom_dia_done`.
- Depois de cada Bom dia falado no alto-falante, o add-on guarda o áudio do que foi falado na pasta de mídia do Home Assistant
  (`iq-edge/bom-dia.mp3`) e os dados em `/data/briefing-last.json` (só o add-on lê): idioma, alto-falante, volume, hora, tamanho,
  um resumo do arquivo e a duração estimada. **O texto da fala não é guardado.** O áudio vem do próprio Home Assistant, com o mesmo
  pedido que o Bom dia preparado já usa, depois que a fala terminou: ele responde do cache dele.
- Só o último Bom dia fica guardado, por 20 horas. Se guardar o áudio de hoje falhar, o de antes é apagado: a repetição nunca toca
  um Bom dia mais velho. O mesmo vale quando o Bom dia saiu só pelo aparelho de voz de reserva.
- A repetição usa `media_player.play_media` (com `announce`) no alto-falante escolhido **agora**, com o volume do Bom dia (depois o
  volume volta). Nunca chama `tts.speak`, `tts_get_url` nem o aparelho de voz. Quando não há o que repetir (nada guardado, mais de 20
  horas, arquivo sumido) ou um Bom dia está falando, nada toca. Sem áudio para repetir, a aba deixa o botão desligado e diz o
  motivo.
- O add-on ganha acesso de leitura e escrita à pasta de mídia (`map: media:rw`). Só a pasta `iq-edge` dentro dela é usada.
- **O que muda ao atualizar:** nada no Bom dia: mesma fala, mesmos eventos, mesmo horário. A repetição só passa a existir depois do
  primeiro Bom dia falado na 0.2.6.

## 0.2.5

- Roteador de voz (lote J1b): o add-on recebe os pedidos do assistente de voz da casa (pela integração Webhook Conversation),
  pergunta à plataforma para onde cada um vai e manda ao assistente local do Home Assistant (pedidos simples) ou ao assistente
  que a casa já usava (os outros). Quem decide é a plataforma. O add-on nunca troca "assistente" por "local": pedido sensível
  (tranca, alarme, garagem, apagar tudo) vai sempre ao assistente.
- A casa nunca fica sem assistente: sem pareamento, sem plataforma, com a plataforma lenta (2 segundos no máximo), com erro ou
  com resposta fora do formato, o pedido vai ao assistente. Se o assistente local não entender, o pedido também vai ao
  assistente. Sem assistente escolhido, o roteador responde em voz que não há assistente configurado.
- Entrega fiel por endereço: três opções novas, `voice_agent_url` (o endereço do webhook do assistente antigo),
  `voice_agent_user` e `voice_agent_password`. Com o endereço preenchido, o pedido vai ao assistente exatamente como o Home
  Assistant o enviou (mesmos bytes, com `user_id`, `device_id`, `device_info` e as entidades expostas), com autenticação Basic só
  quando há usuário e 90 segundos de limite. A resposta do assistente volta ao Home Assistant sem mudar (código, tipo e corpo).
  Vale para todo caminho do assistente: modo `off`, modo `observe`, plataforma mandando ao assistente, plataforma sem resposta,
  texto com mais de 500 caracteres e plano B do assistente local. O endereço vale mais que `voice_agent`.
- O endereço só vale se for `http` ou `https`, sem usuário nem senha dentro e sem apontar para o próprio roteador. Endereço
  recusado, assistente fora do ar, tempo esgotado ou erro 5xx viram uma frase falada e contam como falha. O endereço, o usuário, a
  senha e o texto dos pedidos nunca vão ao registro.
- Porta nova 8098, só na rede interna do Home Assistant (o Supervisor não a publica no aparelho), com usuário `iq` e uma senha
  que o add-on cria na primeira partida (`/data/voice.json`, só o add-on lê). Só aceita `POST /v1/conversation` com essa senha.
  **A porta só abre, e o arquivo só nasce, quando `voice_agent` ou `voice_agent_url` está preenchida.**
- Cinco opções novas, todas opcionais: `voice_agent` (a entidade `conversation.*` que recebe os pedidos que não são simples; só as
  palavras chegam a ela, sem saber quem fala nem o aparelho), `voice_route` (`on`, `observe` ou `off`; vazio = `on`; sozinha, não
  liga o roteador), `voice_agent_url`, `voice_agent_user` e `voice_agent_password`. Em `observe`, tudo vai ao assistente e a
  decisão da plataforma só é contada.
- Aba nova **Assistente**: com o roteador desligado, diz isso e quais opções da aba Configuração ligam. Com o roteador ligado,
  mostra o endereço, o usuário e a senha (só depois do botão) para criar a entrada na integração, o modo, o tipo de assistente
  (a entidade, ou só "agente por endereço", nunca o endereço) e os números desde que o add-on iniciou (local, assistente, plano B,
  sem resposta e o tempo médio da consulta à plataforma).
- O texto dos pedidos nunca é guardado: nem no registro, nem na aba, nem na memória depois da resposta.
- Limite conhecido: o caminho local não sabe de qual aparelho nem de qual cômodo veio a frase; um pedido que depende de "este
  cômodo" cai no assistente.
- **O que muda ao atualizar:** com as cinco opções de voz vazias, nada muda: o add-on não abre a porta 8098, não cria
  `/data/voice.json` e se comporta como a 0.2.4 (a aba só ganha a seção Assistente, que diz que o roteador está desligado). Para
  ligar numa casa que já usa a integração, veja os passos no DOCS (**Casa que já usa a integração**).

## 0.2.4

- Duas opções novas, `trash_organic_days` e `trash_recycling_days`: os dias da semana do lixo orgânico e do lixo reciclável
  (escritos em inglês: `monday` a `sunday`). Nos dias marcados, todo Bom dia termina com uma frase fixa de lembrete, por
  exemplo "E não esqueça: hoje é dia do lixo orgânico. Coloque o lixo orgânico para fora." (em inglês: "And don't forget:
  today is trash day. Take the trash out."). Se os dois lixos caem no mesmo dia, a frase fala dos dois.
- O dia vale no fuso da casa (o do Home Assistant). A frase vem depois do limite de tamanho da fala, não vai à plataforma e não
  é escrita pela IA. O botão Testar também mostra o lembrete, e o áudio preparado antes já leva a frase.
- **O que muda ao atualizar:** nada. Com as duas opções vazias, o Bom dia fica exatamente como era.

## 0.2.3

- Padrão IQ: o que ficava vazio na aba Configuração agora vale o comportamento da empresa, sem preencher nada em cada casa.
  Os campos continuam existindo para trocar numa casa.
- **O que muda ao atualizar, para quem deixou os campos vazios:**
  - `speaker_busy` vazio: com o alto-falante tocando (TV ou música), o Bom dia **fala por cima**. Antes falava no aparelho de
    voz de reserva, sem interromper.
  - `greet_names` vazio: o Bom dia **não fala nomes** (só "Bom dia."; também sem a linha "Em casa" no cartão Casa). Antes
    falava os nomes de quem estava em casa.
  - `tts_voice` vazio **com a ElevenLabs**: usa a **voz padrão da IQ**, em português e em inglês. Antes usava a voz do motor.
    Com outro motor de voz, nada muda. Se a fala com a voz padrão falhar, o add-on tenta uma vez sem escolher a voz.
- **Para voltar ao que era:** `speaker_busy: voice`, `greet_names: true` e, em `tts_voice`, o id de outra voz (a voz que a
  casa usava). Um valor escrito sempre vale mais que o padrão.

## 0.2.2

- Opção nova `greet_names`: com `false`, o Bom dia fala só "Bom dia." e não usa o nome de ninguém (nem na fala, nem no cartão
  Casa, nem no pedido à IA). Sem a opção, nada muda.
- Evento novo `iq_bom_dia_done`: o add-on avisa o Home Assistant quando o Bom dia termina de falar (`spoken`: `true` ou
  `false`, e `language`). Uma automação pode esperar por ele, por exemplo para começar a música depois da fala.

## 0.2.1

- Correção: falar o Bom dia não estoura mais aos 30 s. `tts.speak` e o anúncio no aparelho de voz só respondem depois da fala;
  a espera agora é a duração estimada do texto + 30 s (no máximo 240 s). Se mesmo assim o Home Assistant não responder a tempo,
  o registro tem uma linha de aviso (a fala pode ter sido tocada), sem o rastro de erro.
- Correção: o motor de voz que o centro manda como nome curto (ex.: `elevenlabs`) vira a entidade `tts.*` real do Home Assistant
  (ex.: `tts.elevenlabs_text_to_speech`), em vez de `tts.elevenlabs`, que não existe. A lista de entidades fica guardada por
  10 minutos; sem achar (ou com o Home Assistant fora do ar), vale o comportamento antigo.

## 0.2.0

- Bom dia com IA pela plataforma (lote A5): a casa manda só os dados do resumo (`POST briefing-compose`, contrato v2) e usa o
  texto e as manchetes escolhidas. A chave da IA fica só na plataforma. Sem plataforma ou sem resposta, vale o texto por regra.
- Evento `iq_bom_dia` do Home Assistant: uma automação dispara o Bom dia na hora (websocket do Core pelo Supervisor, sem porta
  nova; `language` opcional). Dois eventos em menos de 1 minuto falam uma vez.
- Bom dia preparado antes: uma vez, 30 minutos antes do horário (ou a partir das 06:00 numa casa que usa o evento); renovado
  só depois de 90 minutos, no máximo 2 vezes, até ser falado. Quem está em casa e o que está aberto entram na hora da fala.
  O áudio da voz fica em cache no Home Assistant antes da hora, só quando o texto muda (melhor esforço).
- Opções novas (todas opcionais): `weather_entity`, `temp_sensor`, `satellite`, `tts_voice`, `tts_voice_en`, `speaker_delay`,
  `speaker_wait`, `speaker_busy`, `card_seconds`, `prepare_minutes`, `prepare_at`.
- Aba Estado: "IA pelo centro" (ok ou sem resposta, com a hora), "Bom dia preparado às hh:mm" e o estado do evento.
- **Falar agora** sem alto-falante fala no aparelho de voz de reserva (`satellite`).
- Correção: limpar o código de pareamento das opções não apaga mais as outras opções (e, sem ler as opções, nada é gravado).

## 0.1.0

- Primeira versão (lote A4 da plataforma IQ).
- Pareamento com a plataforma por código de 6 dígitos (opções ou aba IQ); credencial própria em `/data`, trocada a cada 30 dias.
- Agente da casa pelo contrato v2: busca as tarefas na plataforma (long-poll HTTPS de saída), lê a casa e aplica só propostas aprovadas
  (automações, scripts e cenas); nunca chama serviço a pedido da plataforma.
- Saúde a cada 5 minutos (versão do Home Assistant, contagem de automações, scripts e cenas).
- Aba IQ (ingress): Estado e Bom dia editável (fontes, quantidades, palavras, regras, alto-falante, volume, voz, idioma, unidade,
  horário e dias da fala automática), Testar, Salvar e Falar agora.
