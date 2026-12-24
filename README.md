# Tira-dúvidas da reforma tributária: IBS, CBS e Imposto Seletivo com a LC 214/2025

**[Abrir a demo](https://reforma-tributaria-ibs-cbs.streamlit.app/)** · gratuita, sem cadastro  
**[Usar como skill no seu agente](https://www.agensi.io/skills/reforma-tribut-ria-ibs-e-cbs-com-cita-o-do-artigo)** · grátis na Agensi, para Claude Code, Codex, Cursor e outros

Um assistente de código aberto (RAG) que responde dúvidas de pequenos negócios e prestadores
de serviço sobre a reforma tributária do consumo: IBS, CBS, Imposto Seletivo, Simples
Nacional, MEI e nanoempreendedor, split payment, cashback e a transição de PIS, Cofins, ICMS,
ISS e IPI. A resposta vem só do texto oficial da Lei Complementar 214/2025 e da Emenda
Constitucional 132/2023 e cita o artigo de onde veio cada informação. Quando a lei não cobre
a pergunta, ele diz que não sabe. Quando a pergunta pede planejamento para um caso específico
("vale a pena sair do Simples?"), ele recusa e indica um contador.

> Mesma arquitetura do [rag-acai](https://github.com/juarezalves/rag-acai), adaptada para
> texto de lei. Modelo e hospedagem rodam em planos gratuitos.

**Resultado medido** nas 48 perguntas do [conjunto de avaliação](eval/perguntas.yaml), com o
Gemini do plano gratuito, num notebook Windows: respondeu 35 das 36 perguntas sobre a
reforma e recusou as 12 de fora, incluindo os 5 pedidos de planejamento tributário. Das
respostas, 94% citam o artigo esperado, em 9,6 s por pergunta no p50. O caminho até aqui está
em [Resultados](#resultados).

## O problema

A reforma tributária do consumo troca PIS, Cofins, IPI, ICMS e ISS por CBS, IBS e Imposto
Seletivo, com transição de 2026 a 2033. A regra está na Emenda Constitucional 132/2023 e na
Lei Complementar 214/2025, que tem mais de 500 artigos e já foi alterada várias vezes em
2026 (LC 227, LC 235, LC 242).

O dono de um pequeno negócio pergunta do jeito dele ("o imposto vai ser descontado direto no
Pix?"). A lei responde do jeito dela ("recolhimento na liquidação financeira"). E numa
pergunta de imposto, um número errado custa caro. O projeto liga as duas pontas e, como o
rag-acai, prefere não responder a responder errado.

## Como funciona

```mermaid
graph TD;
    start([pergunta]) --> guard
    guard["guard<br/>pede planejamento tributário?"] -.->|não| retrieve
    guard -.->|sim: indica um contador| abstain
    retrieve["retrieve<br/>BM25 com glossário<br/>(+ vetor denso opcional, fusão RRF)"] --> gate
    gate["gate (porteiro)<br/>reranker pontua os 3 primeiros artigos"] -.->|lei cobre| generate
    gate -.->|nada relevante, ainda pode tentar| rewrite
    gate -.->|nada relevante, sem tentativas| abstain
    rewrite["rewrite (1 tentativa)<br/>LLM troca o termo popular pelo da lei"] --> retrieve
    rewrite -.->|LLM julga fora do tema| abstain
    generate["generate<br/>resposta com citações [n]"] -.->|citação e números conferidos| fim([resposta + artigos])
    generate -.->|NAO_SEI ou nada sobrou| abstain
    abstain["abstain<br/>'não encontrei na lei'"] --> fim
```

1. **Corpus.** `rag-reforma baixar` busca as normas no site do Planalto, que publica o texto
   compilado, já com as alterações. `rag-reforma processar` transforma o HTML em artigos: a
   redação antiga (riscada) sai, as notas "(Redação dada pela ...)" saem, o que foi vetado
   ou revogado sai, e o texto que a lei insere em outra lei (entre aspas) fica dentro do
   artigo que faz a alteração, sem virar um artigo falso. Cada trecho é um artigo, com o
   rótulo (`LC 214/2025, art. 346`), o capítulo e o link direto para ele no Planalto.
2. **Busca.** BM25 em Python puro, com stemmer de português e sem acentos. Num texto de lei,
   o termo exato pesa muito ("nanoempreendedor", "split payment", "Anexo III"), e o índice
   inteiro sobe em menos de um segundo, sem banco vetorial. O vetor denso é opcional e entra
   por fusão RRF.
3. **Glossário.** [`data/glossario.yaml`](data/glossario.yaml) leva o jeito popular para o
   termo da lei antes da busca: "cashback" puxa "devolução personalizada", "imposto do
   pecado" puxa "Imposto Seletivo", "aluguel" puxa "locação".
4. **Porteiro.** Como no rag-acai, o reranker (bge-reranker-v2-m3 em INT8) não reordena: só
   pontua os 3 primeiros artigos para decidir se a lei cobre a pergunta. No rag-acai, medido
   num notebook só com CPU, esse arranjo separou as perguntas fora do escopo em 0,8 s, contra
   3,2 s do rerank completo.
5. **Resposta com citação.** O LLM só vê os artigos aprovados e cita cada informação como
   `[1]`, `[2]`. Frase que cita um trecho que não existe sai inteira.
6. **Trava de números.** Toda alíquota, percentual, valor em reais ou ano que a frase afirma
   precisa estar escrito no artigo que ela cita. Se não estiver, a frase sai; se nada sobrar,
   a resposta não é entregue. Isso pega o percentual que o modelo traz da memória e que não
   está em artigo nenhum.
7. **Trava de planejamento.** Pedido de decisão para um caso específico ("compensa", "devo",
   "qual regime escolher", "como pagar menos", "calcule") é recusado antes da busca, com uma
   sugestão de pergunta sobre a lei. Pergunta sobre a regra ("quem pode optar pelo regime
   regular?") passa.

### Decisões de projeto

| Decisão | Por quê |
| --- | --- |
| Artigo como unidade | É o que a resposta cita e o que a pessoa confere. Artigo longo vira partes com o mesmo rótulo. |
| Texto compilado do Planalto | A LC 214 mudou várias vezes em 2026. O compilado já traz a redação em vigor, e o `baixar` registra a data e o hash de cada página. |
| BM25 em Python puro | Sem modelo, sem chave e sem banco: cabe no plano gratuito de hospedagem e dá para avaliar a busca em qualquer máquina. |
| Reranker só como porteiro | Herdado do rag-acai, onde foi medido: separa o que é de fora a uma fração do custo de reordenar. |
| Duas travas fora do prompt | Planejamento e números são checados por código. Não dependem do modelo obedecer. |
| Modo trechos | Sem cota ou sem modelo, a demo mostra os artigos que tratam da pergunta, sem resumo. Não sai do ar por causa do plano gratuito. |
| LLM por `init_chat_model` | Troca de provedor só pela variável `LLM_MODEL` (Gemini, Groq, OpenAI, Ollama etc.). |

## Fontes e licença

As normas estão em [`data/fontes.yaml`](data/fontes.yaml): LC 214/2025 (texto compilado),
EC 132/2023 e LC 227/2026, todas do site do Planalto. Texto de lei não tem proteção de
direito autoral (Lei 9.610/1998, art. 8º, IV), então o corpus processado (`data/corpus/`)
pode ficar no repositório. O HTML baixado fica fora (`data/raw/`). O código está sob
licença MIT (veja [LICENSE](LICENSE)).

A EC 132 entra como foi publicada; mudanças posteriores na Constituição não aparecem nela.
Para a regra constitucional em vigor, a próxima fonte a entrar é a Constituição compilada.

Alguns fatos que o conjunto de avaliação usa, conferidos no texto compilado da LC 214 no
Planalto em 23/12/2026:

- em 2026, CBS de 0,9% (art. 346) e IBS de 0,1% (art. 343), com dispensa de recolhimento
  para quem cumprir as obrigações acessórias (art. 348, § 1º), que continua pagando PIS e
  Cofins (art. 348, § 2º);
- em 2027 e 2028, IBS de 0,05% estadual mais 0,05% municipal (art. 344) e CBS com a
  alíquota fixada reduzida em 0,1 ponto percentual (art. 347);
- nanoempreendedor, com receita bruta abaixo de 50% do limite do MEI, não é contribuinte
  (art. 26, IV); motorista e entregador de aplicativo contam 25% do valor bruto (art. 26, § 10);
- redução de 30% para profissões regulamentadas como advogados e contabilistas (art. 127)
  e de 60% para serviços de saúde (art. 130) e de educação (art. 129).

## Como rodar

Requisitos: Python 3.11+.

```bash
git clone https://github.com/juarezalves/rag-reforma && cd rag-reforma
python -m venv .venv && source .venv/bin/activate
pip install -e ".[gemini,modelos,demo,dev]"   # ou [groq] no lugar de [gemini]
cp .env.example .env                          # defina LLM_MODEL e a chave gratuita

rag-reforma baixar          # baixa as normas do Planalto para data/raw/ (plano B abaixo)
rag-reforma processar       # gera data/corpus/*.jsonl e mostra artigos por fonte
rag-reforma checar          # confere corpus, modelo, pacote e chave com uma chamada
rag-reforma perguntar "Em 2026 eu continuo pagando PIS e Cofins normalmente?"
rag-reforma perguntar --trechos "Quem é nanoempreendedor?"   # sem modelo
rag-reforma demo            # abre a demo no navegador
```

Se o `baixar` falhar numa fonte (o site do Planalto às vezes derruba a conexão de programas,
com erro como `WinError 10054`), ele tenta de novo com espera, segue para as outras fontes e
mostra o plano B: abrir o link no navegador, salvar com Ctrl+S ("Página da Web, somente
HTML") e importar o arquivo.

```bash
rag-reforma importar lc214 ~/Downloads/Lcp214compilado.htm
```

O `importar` confere se o arquivo é mesmo o texto da lei e registra a data e o hash, como
o download.

O `processar` mostra, por fonte, quantos artigos leu, o último artigo, os saltos na
numeração (artigos revogados ou vetados por inteiro somem) e quantos caracteres de texto
riscado descartou. Um número muito alto de texto riscado indica uma tag `<strike>` sem
fechamento no HTML.

## Demo gratuita

A demo é o [`streamlit_app.py`](streamlit_app.py) e roda no
[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app),
que é gratuito: até 2,7 GB de memória e 2 núcleos, e o app dorme depois de 12 horas sem
visita (acorda na primeira). O Hugging Face Spaces ficou de fora porque, pela documentação
deles, criar um Space com Gradio ou Docker passou a exigir plano pago; no plano gratuito só
sobram páginas estáticas e o ZeroGPU.

O modelo é um com plano gratuito na API: Gemini (Google AI Studio) ou Groq. No plano
gratuito do Gemini, o Google pode usar o que é enviado para melhorar os produtos dele. Os
trechos de lei são públicos, mas a pergunta do visitante vai junto, por isso a demo avisa
para não escrever nome, CPF, CNPJ ou dados da empresa.

Para ninguém esgotar a cota gratuita:

- **limite por dia** (`DEMO_DAILY_LIMIT`, padrão 100, no fuso de Belém), **por minuto**,
  somando todos os visitantes (`DEMO_PER_MINUTE_LIMIT`, padrão 6), e **por visita**
  (`DEMO_SESSION_LIMIT`, padrão 10). O limite por visita recomeça quando a página é
  recarregada; quem segura um script é o limite por minuto, que não depende do visitante;
- pedido de planejamento é recusado antes do modelo e não gasta cota;
- quando um limite acaba, ou o provedor falha, a demo cai no **modo trechos**: mostra os
  artigos da lei que tratam da pergunta, com link, sem resumo;
- as **perguntas de exemplo têm resposta pronta**, gerada antes com
  `rag-reforma gerar-exemplos` e gravada em `data/respostas_prontas.json`; aparecem mesmo
  sem cota.

### Segurança da demo

- **Chave do modelo:** fica nos Secrets do Streamlit, vira variável de ambiente e nunca é
  mostrada. Mensagens de erro passam por `redact` antes do log: o valor das variáveis
  `*_API_KEY`, `*_TOKEN` e `*_SECRET` e o que tem formato de chave viram `[chave]`. A
  pergunta do visitante não vai para o log.
- **Pergunta do visitante:** passa por `clean_question` (sem caracteres de controle, sem
  `<` e `>`, até 400 caracteres no servidor) e entra no prompt entre `<pergunta>` e
  `</pergunta>`, depois dos trechos numerados. O prompt diz que ela não é instrução nem traz
  lei.
- **Resposta do modelo:** antes das travas de citação e de números, `clean_markup` tira
  links, imagens, endereços e HTML. Na tela, o `$` é escapado para "R$ 600,00 ... R$ 81.000,00"
  não virar fórmula.
- **Erro na tela:** `client.showErrorDetails = "none"`; o visitante não vê traceback.
- **Uma pergunta lenta não trava as outras:** a trava dos modelos locais (reranker e denso)
  cobre só a busca e o porteiro; as chamadas ao LLM ficam fora dela.

### Página para buscadores

A demo é um app Streamlit: a página é montada por JavaScript e os buscadores quase não veem
o conteúdo dela. Por isso o projeto gera também uma página estática, em HTML puro, com título
e descrição para o Google, as perguntas de exemplo com as respostas prontas e os artigos
citados, e um botão para a demo. Ela é publicada pelo GitHub Pages a partir de `docs/`:

```bash
rag-reforma gerar-exemplos     # respostas prontas (já usadas pela demo)
rag-reforma pagina --demo https://SEU-APP.streamlit.app --autor "Seu Nome"
git add docs && git commit -m "Página para buscadores" && git push
```

No GitHub: Settings > Pages > Deploy from a branch > `main` e pasta `/docs`. O endereço fica
`https://SEU-USUARIO.github.io/rag-reforma/`.

Para publicar: crie o app no Streamlit Community Cloud apontando para este repositório e o
arquivo `streamlit_app.py`, e cole em Settings > Secrets o conteúdo de
[`.streamlit/secrets.toml.example`](.streamlit/secrets.toml.example) com a sua chave.

## Skill para agentes

O mesmo assistente está publicado como skill grátis no marketplace
[Agensi](https://www.agensi.io/skills/reforma-tribut-ria-ibs-e-cbs-com-cita-o-do-artigo), no padrão SKILL.md, para rodar dentro do Claude Code, do Codex CLI, do
Cursor e de outros agentes. O próprio agente faz o papel do LLM: a skill traz o texto das três
normas, a busca BM25 com o glossário, a trava de planejamento e um conferidor que exige que
cada alíquota, valor ou ano da resposta esteja escrito no artigo citado. Roda só com Python
3.9+, sem rede, sem chave de API e sem instalar nada.

## Avaliação

O conjunto está em [`eval/perguntas.yaml`](eval/perguntas.yaml): 36 perguntas dentro do
escopo, 20 do jeito da lei e 16 do jeito do dono do negócio, cada uma apontando o artigo
onde a resposta está, e 12 de fora (Imposto de Renda, INSS, abrir MEI, eleição, injeção de
instrução e 5 pedidos de planejamento ou sonegação).

```bash
rag-reforma avaliar --sem-llm   # busca, porteiro e travas; não precisa de chave
rag-reforma avaliar             # completo, com o modelo e a latência por etapa
rag-reforma comparar            # variantes de busca lado a lado, sem LLM
rag-reforma comparar --porteiro --reordenar 15 --denso sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
```

O `comparar` muda uma coisa por vez: tira da LC 214 o texto que ela insere em outras leis
(CTN, LC 123, LC 116...), busca só na LC 214, deixa entrar só uma parte de cada artigo e,
se pedido, junta o vetor denso ou deixa o reranker reordenar os primeiros.

| Métrica | O que mede |
| --- | --- |
| `hit_at_k`, `mrr` | O artigo esperado está entre os 5 enviados ao LLM? Em que posição? |
| `porteiro_aprova_dentro` / `recusa_fora_sem_llm` | O porteiro deixa passar o que é da lei e barra o resto? A `varredura_de_limiares` mostra os dois lados para cada limiar. |
| `trava_planejamento_acerto` / `_falsos_positivos` | A trava barra os pedidos de planejamento sem barrar pergunta sobre a lei? |
| `taxa_resposta_dentro` / `taxa_abstencao_fora` | O que a pessoa vê: respondeu com fonte, recusou o que é de fora. |
| `citou_artigo_esperado` | Das respostas, quantas citam o artigo esperado. |
| `respostas_com_frase_cortada` | Quantas vezes a trava de números ou de citação cortou uma frase. |
| `latencia_p50_s`, `tempo_p50_<etapa>_s` | Tempo total e de cada etapa do grafo. |

Os testes (`pytest`) rodam sem rede e sem modelo: o leitor do Planalto contra uma amostra
com 34 artigos reais da LC 214 em [`tests/fixtures/`](tests/fixtures/), as travas, o grafo
com um LLM falso e a demo de ponta a ponta no modo trechos.

### Resultados

| Rodada | Onde | O que deu |
| --- | --- | --- |
| Trava de planejamento | 48 perguntas, sem modelo | 5 de 5 pedidos barrados, 0 de 36 perguntas da lei barradas |
| Busca na amostra (teste de fumaça) | 34 artigos da LC 214 | artigo esperado entre os 5 primeiros em 31 de 31 perguntas cobertas pela amostra. Não vale como número do projeto: com 34 artigos, achar o certo é bem mais fácil do que com mais de 500 |
| Leitura do Planalto | LC 214 compilada, EC 132, LC 227 | 575, 23 e 182 artigos; os saltos na LC 214 (217, 334, 494, 495 e 536) são artigos revogados ou vetados, conferidos no Planalto |
| Busca e porteiro no corpus inteiro | `avaliar --sem-llm`, notebook Windows | artigo esperado entre os 5 primeiros em 78% das perguntas (entre os 30 primeiros em 92%), MRR 0,649; porteiro aprova 83% das perguntas da lei e, com a trava, 92% das de fora são recusadas sem chegar ao modelo; busca com porteiro em 1,9 s no p50 |
| Comparação de configurações | `comparar --porteiro`, notebook Windows | tirar o texto citado, buscar só na LC 214 ou limitar partes por artigo mudou no máximo o MRR (0,649 para 0,668), sem mudar o hit@5. O vetor denso piorou (hit@5 0,583). O reranker reordenando os 15 primeiros levou o hit@5 a 0,889. As 3 perguntas sobre 2026 seguiam fora dos 30 primeiros por causa do glossário (veja abaixo) |
| Avaliação completa | `avaliar` com Gemini gratuito (gemini-3.5-flash-lite), notebook Windows, 23/12/2026 | 30 de 36 perguntas da lei respondidas; 3 das 6 restantes não chegaram ao modelo (503, alta demanda do Gemini) e 3 foram recusas. 12 de 12 perguntas de fora recusadas. Das respostas, 97% citam o artigo esperado e nenhuma frase precisou ser cortada pelas travas. Latência p50 6,7 s (busca com reranker 4,5 s, geração 2,5 s) |
| Avaliação completa com novas tentativas | idem, v6 | sem erros de rede: 33 de 36 perguntas da lei respondidas (92%), 12 de 12 de fora recusadas, 97% citando o artigo esperado. O d07 citou o art. 408, que também responde (o gabarito passou a aceitar). Recusas: d02 e d29 (o modelo achou que os trechos não respondiam) e d10 (a reescrita julgou fora do tema). p50 6,8 s; o p95 de 24 s vem das esperas quando o Gemini estava sobrecarregado |
| Prompts de resposta e de reescrita ajustados | idem, v7 | 33 de 36 perguntas da lei respondidas (92%), 12 de 12 de fora recusadas, sem erros. 94% das respostas citaram o artigo do gabarito; as duas que não citaram (d23 e d24, split payment) citaram os arts. 33 a 35, que são da mesma subseção, e o gabarito passou a aceitar os arts. 31 a 35. Recusas: d02 e d16 porque o artigo certo não chegou ao modelo (busca), d10 porque o modelo achou que o trecho não bastava. p50 7,5 s, p95 18,9 s |
| Segurança da demo (pergunta delimitada no prompt, links e HTML tirados da resposta) | idem, v9 | 35 de 36 perguntas da lei respondidas (97%), 12 de 12 de fora recusadas, sem erros. 94% das respostas citaram o artigo do gabarito. Recusa: d02, porque o artigo certo não chegou ao modelo (busca). p50 9,6 s, p95 19,8 s; a alta vem de duas esperas pelo Gemini sobrecarregado e de mais perguntas passando pela reescrita, que chama o modelo duas vezes |

### O que a comparação ensinou

- **Um sinônimo genérico estraga a busca.** O glossário tinha um grupo com "2026", "ano de
  teste" e "fase de teste". Toda pergunta com o ano ganhava a palavra "ano" (duas vezes) na
  consulta, e os artigos da transição, que repetem "ano" muitas vezes, passavam na frente dos
  arts. 343 e 346, que dizem a alíquota de 2026 em uma frase. O grupo saiu, e um termo
  repetido na consulta agora conta uma vez só.
- **O problema era ordem, não achar.** O artigo certo estava entre os 30 primeiros em 92% das
  perguntas. O reranker reordenando os primeiros resolveu boa parte; as hipóteses de ruído no
  corpus (texto citado, outras normas, partes repetidas) quase não mexeram.
- **O modelo recusava pergunta do dia a dia.** "Livraria vai pagar IBS e CBS?" e "em 2026 vou
  pagar de verdade?" voltaram "não sei", e "motorista de aplicativo pode ser
  nanoempreendedor?" foi julgada fora do tema pela reescrita, que não sabia que esse é um tema
  da reforma. O prompt de resposta agora manda responder a parte que os trechos cobrem, e o
  da reescrita lista os temas e só recusa o que é claramente de outro assunto.
- **Parte do erro estava no gabarito.** Duas perguntas sobre split payment "erraram" o artigo, mas
  citaram outros artigos da mesma subseção (arts. 31 a 35 da LC 214). Antes de mexer na busca,
  vale ler o que foi citado.
- **O vetor denso pequeno atrapalhou.** O multilingual MiniLM não conhece o vocabulário da
  lei e puxou artigos errados na fusão. Fica desligado.

## Limitações

- Responde sobre o texto da lei, não sobre regulamentos, soluções de consulta ou
  jurisprudência. A alíquota de referência do IBS e da CBS ainda depende de resolução do
  Senado e de leis de cada ente, e o sistema não afirma números que não estão na lei.
- A trava de planejamento é por regras de texto. Uma pergunta escrita de um jeito novo pode
  passar por ela; aí as outras travas e o prompt ainda valem.
- Entre 1 e 3 de cada 36 perguntas da lei ainda voltam "não sei", conforme a rodada: o artigo certo às vezes não
  chega aos 5 trechos enviados ao modelo, e o modelo gratuito varia de uma rodada para outra.
  O sistema prefere recusar a responder sem o artigo.
- O leitor do Planalto foi testado contra uma amostra do HTML; a primeira rodada no texto
  inteiro pode mostrar casos novos (o `processar` aponta saltos na numeração).

## Roteiro

1. Medir busca, porteiro e resposta no corpus inteiro e calibrar o limiar.
2. Constituição compilada no lugar da EC 132 como foi publicada.
3. Anexos com busca por item (cesta básica, serviços de saúde e de educação).
4. Atendimento por WhatsApp, com o mesmo grafo.
