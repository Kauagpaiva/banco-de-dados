<div align="center">

**UNIVERSIDADE FEDERAL DO RIO DE JANEIRO**

Construção de Banco de Dados — 2026.2

Professor: Milton R. Ramirez

# Avaliação 2 — Indexação e Processamento de Consultas

## Relatório técnico

| Integrante | DRE |
|---|---|
| Kauã Gomes de Paiva da Costa | 122070496 |
| Emanuel Cardoso | 122033151 |
| Davi Richards Nascimento | 119022078 |
| Rodrigo Melo Dias | 119048189 |
| Ramon Silva Ramirez | 111205591 |
| Matheus de Sousa Oliveira | 123536584 |

Rio de Janeiro — 2026

</div>

---

> **Versão oficial: `relatorio/relatorio_tecnico.pdf`, gerada de `relatorio/relatorio_tecnico.tex`** (01/12/2026), que acrescenta a seção 5.5 (seeks e indicadores do buffer). Este Markdown é mantido como rascunho de trabalho.

> **Versão revisada — 01/12/2026.** Campanha completa após E15: 121 configurações, 580 observações com `ok_sqlite=True`. Base da revisão: [main 1a91287b](https://github.com/Kauagpaiva/banco-de-dados/tree/1a91287b98b132e2de921d1ea41de83b2c71fd27); campanha [821182f](https://github.com/Kauagpaiva/banco-de-dados/commit/821182fce0e472b826218b75314dae16a8a4e4b0). Integrantes conforme [PROGRESS.md](../PROGRESS.md). Estatísticas físicas complementares foram reproduzidas em [diagnóstico E18](https://github.com/Kauagpaiva/banco-de-dados/actions/runs/46707095783), separado da campanha original.

## Introdução

O objetivo deste trabalho é construir uma bancada de testes capaz de comparar configurações físicas de um sistema de banco de dados relacional em função de uma carga de trabalho e das características da base. O indicador central é o número de blocos transferidos entre a memória secundária e o buffer pool. A comparação considera a organização primária dos arquivos, os índices auxiliares, as políticas de substituição e os algoritmos empregados nas operações de seleção e junção.

O problema não se reduz à escolha isolada de uma estrutura de dados: um índice que reduz o custo de uma seleção pontual pode aumentar a ocupação em disco e o custo de manutenção; uma organização ordenada pode favorecer uma junção por intercalação, mas oferecer benefícios distintos conforme a distribuição das chaves e a memória disponível. A bancada procura isolar esses efeitos e confrontar as medidas observadas com os modelos de custo da literatura.

O escopo segue o [enunciado da Avaliação 2](../material/Avaliacao_2_v2_Indexacao_e_Processamento_de_Consultas.pdf), especialmente as seções 1–6 e 7.2.2. A implementação é educacional: não constitui um SGBD transacional completo, não possui analisador SQL nem otimizador automático. As primitivas são invocadas explicitamente com o método de acesso a ser avaliado.

## 1. Arquitetura do sistema

### 1.1. Organização em camadas

A bancada adota as quatro camadas propostas pelo enunciado. A direção das dependências é da camada superior para a imediatamente inferior, com tipos e configuração comuns compartilhados. O acesso físico aos arquivos passa pelo gerenciador de buffer, evitando que estruturas de armazenamento contornem a instrumentação de I/O.

```mermaid
flowchart TB
    C1["Camada 1 — Bancada de teste (src/bench)<br/>Gerador · loader · runner · modelo de custo · CSV"]
    C2["Camada 2 — Mini monitor de execução (src/executor)<br/>Seleção · sort · BNL · INL · SMJ · hash join"]
    C3["Camada 3 — Gerente de armazenamento (src/access)<br/>Catálogo · codec · Heap · B+ · Hash · índices · temporários"]
    C4["Camada 4 — Gerentes de arquivos e buffer (src/storage)<br/>BufferManager · substituição · FileManager · IOStats"]
    D[("Arquivos em blocos no SO")]
    O[("SQLite de referência")]
    C1 -->|"fachada / contratos"| C2
    C2 -->|"organizações / contexto"| C3
    C3 -->|"pin / unpin / páginas"| C4
    C4 --> D
    C1 -.->|"validação lógica, fora da medição"| O
```

*Figura 1 — Arquitetura lógica; a referência SQLite não integra o caminho físico de execução medido.*

| Camada | Componentes | Responsabilidade |
|---|---|---|
| Bancada de teste | `datagen.py`, `loader.py`, `runner.py`, `cost_model.py`, `sqlite_ref.py` | Geração reprodutível, montagem das configurações, execução, validação e registro dos indicadores. |
| Monitor de execução | `selection.py`, `sort.py`, `join_bnl.py`, `join_inl.py`, `join_smj.py`, `join_hash.py`, `memory.py`, `scan.py` | Avaliação das primitivas relacionais, orçamento de memória e delimitação da medição. |
| Gerente de armazenamento | `record.py`, `page.py`, `catalog.py`, `heap.py`, `bplus.py`, `hashfile.py`, `hash_index.py`, `secondary_bplus.py`, `access_methods.py`, `tempfile.py`, `context.py` | Codificação de registros, organizações físicas, índices, estatísticas, acesso a páginas e arquivos temporários. |
| Gerência de arquivos e buffer | `file_manager.py`, `buffer_manager.py`, `replacement.py`, `stats.py` | Alocação, leitura e escrita de blocos, fixação de páginas, substituição e contabilidade de I/O. |

A interface `src/executor/fachada.py` disponibiliza as fábricas e tipos necessários à bancada sem exigir importação direta das implementações de armazenamento. Os contratos em `src/*/contracts.py` padronizam as operações e permitem testar implementações reais e substitutas. O teste de arquitetura em `tests/test_arquitetura.py` inspeciona as importações e restringe o uso direto do gerenciador de arquivos. Esse mecanismo é uma salvaguarda estrutural, não uma prova de ausência de todos os desvios semânticos.

### 1.2. Fluxo de uma execução

1. A configuração-base é combinada com os parâmetros do perfil e do experimento, produzindo um objeto de configuração imutável.
2. O gerador produz os registros da base universitária; o loader monta a organização e os índices e atualiza o catálogo. Para B+, a carga pode usar ordenação externa e bulk loading.
3. O orquestrador seleciona a primitiva e o caminho de acesso, prepara a política do buffer e delimita a operação medida.
4. O executor consome as relações por suas interfaces e solicita páginas por intermédio do gerente de armazenamento. O buffer obtém os blocos necessários do gerente de arquivos.
5. A bancada consome a saída, coleta as métricas, calcula o custo teórico com parâmetros da configuração, compara o resultado lógico com SQLite e registra a observação no CSV.

A geração, a construção dos índices e a consulta de referência são distintas da medição de uma consulta. O experimento de manutenção mede explicitamente remoção e reinserção. O modelo de custo é um componente analítico: ele não escolhe o plano nem executa I/O por conta própria.

**Fontes:** [interfaces](../docs/INTERFACES.md), [decisões M0](../docs/decisoes/M0.md), [runner](../src/bench/runner.py), [arquitetura](../tests/test_arquitetura.py), loader no [PR #16](https://github.com/Kauagpaiva/banco-de-dados/pull/16).

## 2. Decisões de projeto e justificativas

Nesta seção, os valores numéricos são **parâmetros declarados ou propriedades do formato**, e não resultados de desempenho. A fundamentação utiliza Silberschatz, Korth e Sudarshan, *Database System Concepts*, 7ª edição, capítulos 12–15, e o registro de decisões do projeto.

### 2.1. Gerência de arquivos e modelo de disco

| Escolha | Justificativa | Alternativa preterida |
|---|---|---|
| Bloco de 4096 bytes como padrão; variações de 2048 e 8192 previstas | Unidade fixa para contabilizar transferências e comparar o efeito de capacidade de página, blocagem e fan-out. | Adotar exclusivamente blocos menores ou maiores, sem avaliação comparativa. |
| Alocação por extents de 8 blocos | Reserva blocos em grupos contíguos, permitindo crescimento incremental sem exigir o tamanho final do arquivo. | Alocação integralmente contígua ou puramente encadeada. |
| Um arquivo do SO por estrutura | Isola a ocupação e os contadores; simplifica a identidade dos blocos e a persistência de metadados. | Um arquivo global com diretório de estruturas e alocador central. |
| Bloco 0 reservado ao cabeçalho | Mantém identificação, tipo da organização, versão, quantidade de blocos reservados, próximo bloco, cabeça da lista livre e metadados específicos serializados em JSON. | Metadados em um catálogo separado para cada operação de alocação. |
| Lista livre encadeada em disco | Reutiliza blocos liberados; o cabeçalho contém a cabeça e cada bloco livre contém a ligação para o seguinte. Liberar uma página residente grava a marca de bloco livre **pelo buffer** (só vai ao disco se o quadro for expulso antes do reuso) e o reuso não relê o bloco: o próximo da cadeia vem do espelho em memória, validado contra o disco no `open` (E15-3/E15-4). Assim, as páginas de rascunho da memória de trabalho não custam transferências, como supõe o modelo do livro. | Bitmap integral no cabeçalho, limitado pelo espaço disponível; ou 1 escrita + 1 leitura por página de rascunho (versão anterior). |
| Cabeçalho write-back | Evita voltar ao bloco 0 a cada alocação; alterações persistem em sincronização ou fechamento. | Write-through a cada alteração. |
| Braço global simulado | Um acesso a (fid, b) é sequencial se sucede fisicamente (fid, b−1); mudanças de arquivo contam como acessos aleatórios. | Um braço independente por arquivo, que ocultaria a alternância entre estruturas. |

A estrutura binária do cabeçalho está definida em `file_manager.py`. A área fixa é seguida por metadados específicos da organização. O arquivo cresce por reserva de extents com `truncate`; o projeto não contabiliza essa reserva como transferência de conteúdo de bloco. A criação inicial do cabeçalho também é tratada como preparação. Tais convenções são relevantes para interpretar os resultados: os contadores representam o modelo de disco da bancada, e não necessariamente as operações do dispositivo físico do computador.

**Fontes:** [M0-base, D01–D05](../docs/decisoes/M0-base.md), [M1, E01-1–5](../docs/decisoes/M1.md), [file_manager.py](../src/storage/file_manager.py), SKS §§12.3, 12.6 e 13.2.

### 2.2. Buffer pool

| Escolha | Justificativa | Alternativa preterida |
|---|---|---|
| 256 páginas na configuração-base, uma página por bloco | Padroniza a capacidade inicial para comparação entre organizações. | Buffer proporcional ao tamanho de cada base. |
| Áreas fixas: catálogo 8, índice 64, dados 120, trabalho 64 | Isola a competição entre dados, metadados e espaço de execução. A configuração experimental pode redistribuir essas áreas. | Pool compartilhado sem reservas, sujeito a interferência entre tipos de acesso. |
| LRU padrão; comparação com MRU, FIFO e Clock | Permite investigar reutilização recente, varreduras repetidas e custo de estratégias distintas. | Fixar uma única política para todas as operações. |
| Contador de pins e exclusão de frames pinados da seleção de vítimas | Protege páginas ainda em uso, inclusive com referências aninhadas. | Pin booleano ou substituição de páginas em uso. |
| Dirty bit, write-back e forced output explícito | Evita gravações desnecessárias de páginas inalteradas e atribui a escrita de resultados à operação correspondente. | Gravar em cada unpin. |
| Toss-immediate opcional; prefetch desligado na base | Permite explorar padrões de acesso sem alterar a configuração de referência. | Descartar todas as páginas ou antecipar leituras indiscriminadamente. |
| Retenção preferencial por área | Evita que uma varredura de dados expulse diretamente páginas de índice ou catálogo. | Prioridade individual por frame. |

A política LRU mantém os acessos recentes, enquanto MRU pode favorecer uma varredura repetida de uma relação maior que o buffer ao preservar páginas que voltarão a ser necessárias. O efeito depende do padrão de acesso e da capacidade efetiva; a comparação experimental das políticas é necessária para estabelecer a recomendação.

O orçamento de memória dos operadores é expresso em páginas e bytes. As áreas reservadas ao trabalho não são equivalentes à quantidade efetivamente empregada por um operador: um valor de M inferior à capacidade da área pode deixar espaço para cache de temporários. Essa distinção deve ser considerada ao comparar o modelo analítico com a medição.

**Fontes:** [M0-base, D09–D16](../docs/decisoes/M0-base.md), [M1, E02](../docs/decisoes/M1.md), [M5, D-M5-01, 02, 08, 09, 14](../docs/decisoes/M5.md), [configuração-base](../config/base.yaml), SKS §13.5.

### 2.3. Registro, blocagem e páginas

O registro possui bitmap de nulos, parte fixa e área variável. Os inteiros e datas são codificados em 4 bytes, os valores de ponto flutuante em 8 bytes e os campos char(n) em n bytes. Para varchar e listas, a parte fixa contém um descritor de offset e comprimento, cada qual de 4 bytes. A lista registra a quantidade de elementos e o comprimento de cada item antes de seu conteúdo. A codificação em UTF-8 respeita os limites de tamanho em bytes declarados no esquema.

A blocagem é **não estendida (unspanned)**: um registro não atravessa blocos. Em páginas com slots, o cabeçalho de 8 bytes armazena quantidade de slots, início dos dados, tamanho reservado e assinatura. Cada slot ocupa 4 bytes e aponta para offset e tamanho do registro. O diretório cresce a partir do início da página; os registros ocupam a região a partir do final, respeitando a área reservada pelo chamador.

A remoção sinaliza o slot como livre, permitindo seu reaproveitamento sem renumerar os demais. A compactação reorganiza os registros e atualiza os offsets, preservando o número dos slots válidos. Assim, um RID (bloco, slot) é mais adequado que (bloco, offset) para Heap, onde os registros podem mudar de posição dentro da página.

| Escolha | Justificativa | Alternativa preterida |
|---|---|---|
| Formato binário com bitmap e descritores | Suporta atributos opcionais, multivalorados e de comprimento variável com localização explícita. | Delimitadores textuais e varredura para localizar campos. |
| Unspanned | Simplifica a recuperação do registro e a contabilização do acesso por bloco. | Spanned, com melhor aproveitamento potencial do espaço mas leitura de registros fragmentados. |
| Slotted page e RID por slot | Reutilização de slots e compactação sem invalidar referências aos registros remanescentes na página. | Referência por offset fixo. |
| Codec e página separados | Mantém a representação do registro independente da organização do arquivo. | Um formato duplicado em cada organização primária. |

A implementação da B+ primária emprega layout próprio, descrito a seguir, em vez de reutilizar o diretório não ordenado da SlottedPage.

**Fontes:** [M0-base, D06–D08](../docs/decisoes/M0-base.md), [record.py](../src/access/record.py), [page.py](../src/access/page.py), SKS §13.2.

### 2.4. Organizações primárias

#### Heap

A organização Heap não impõe ordem de chave. O Heap nunca libera blocos, de modo que os seus blocos são 1..`num_blocks` (o cabeçalho guarda só o número de registros; a versão anterior gravava a lista inteira de blocos no bloco 0 e estourava com ~1000 blocos de 4 KB). Um mapa de espaço livre em memória, reconstruído na abertura, indica quais blocos podem receber o registro; a inserção só pina esses candidatos e aloca uma nova página quando nenhum comporta o registro. A compactação é acionada quando a fração recuperável excede o limite configurado no construtor (padrão 0,25), ou quando a tentativa de inserção requer compactação forçada. Isso privilegia o reaproveitamento de espaço em vez de simplesmente acrescentar registros ao final.

A organização é adequada como referência para varreduras e não exige manutenção de uma ordem global, mas uma pesquisa sem índice pode percorrer todo o arquivo. Na revisão cruzada (E15) constatou-se que a primeira versão pinava **todos** os blocos a cada inserção (201 requests numa inserção com 201 blocos), tornando a carga quadrática; a consulta ao mapa de espaço livre corrigiu esse custo antes da campanha final.

#### Árvore B+ primária

A árvore armazena os registros nas folhas e chaves separadoras com ponteiros para filhos nos nós internos. Cada nó ocupa um bloco e o diretório das folhas é ordenado; as folhas são encadeadas para permitir varredura por faixa. A busca percorre os nós internos até a folha que contém a chave procurada.

A ordem da árvore resulta do tamanho do bloco e da largura da chave, e não de uma constante independente do formato. Para o nó interno com chaves de largura ks, o fan-out adotado é:

$$
n=1+\left\lfloor\frac{B-12}{ks+4}\right\rfloor.
$$

Para chaves não únicas, a ordenação usa o par (valor, uniquificador), aumentando a largura da chave interna. A ocupação mínima das folhas é definida em bytes devido ao tamanho variável dos registros; a implementação busca divisões balanceadas e redistribui ou funde nós quando necessário. A raiz possui tratamento específico. O bulk loading recebe registros ordenados e constrói a árvore a partir das folhas, equilibrando os últimos nós de cada nível.

Os campos de organização foram escolhidos conforme as consultas: DRE para busca pontual, CR para seleção por faixa e chaves estrangeiras para junções mestre-detalhe. Organizar pelo campo da consulta evita uma segunda busca por RID e permite recuperar intervalos na ordem da chave. Como alternativa, o Heap acompanhado de índice secundário mantém maior liberdade na organização física, mas requer recuperar o registro após a sondagem do índice.

#### Hash externo estático

A organização Hash utiliza buckets primários contíguos com endereço calculado por hash da chave. Cada bucket ocupa um bloco; colisões que excedem sua capacidade usam blocos de overflow encadeados. O ponteiro de overflow é armazenado na área reservada da página. O número de buckets é fixado na criação e persistido no cabeçalho.

Com nr registros, fator de blocagem estimado fr e fator de carga alvo f, a escolha de capacidade segue:

$$
n_B=\left\lceil\frac{nr}{fr\,f}\right\rceil.
$$

O valor-base de f é 0,8. Quando o tamanho médio não é conhecido, o construtor usa estimativa conservadora baseada no tamanho máximo do registro. A função-base FNV-1a de 64 bits é determinística, evitando a variação entre processos do hash nativo de Python. As funções soma e degenerada são alternativas disponíveis para investigação da dispersão e do pior caso. A busca de igualdade percorre o bucket e os blocos de overflow necessários; intervalos não são atendidos pela ordem do hash.

| Organização | Alternativa de projeto descartada | Razão |
|---|---|---|
| Heap | Ordenação global dos registros | Elimina o caso-base sem ordem e adiciona manutenção de ordenação. |
| B+ | Ordem fixa e inserção unitária na carga | Fan-out deve refletir a capacidade física; bulk load explora a entrada ordenada. |
| B+ | Remoção sem rebalanceamento | Pode violar as invariantes de ocupação e altura. |
| Hash | Hash extensível ou linear | O enunciado delimita hashing externo estático. |
| Hash | Diretório de buckets alocados sob demanda | Endereçamento por deslocamento direto é suficiente para buckets primários contíguos. |
| Hash | Ignorar ou manter overflow vazio indefinidamente | Prejudica a correção das consultas ou aumenta o comprimento das cadeias. |

**Fontes:** [heap.py](../src/access/heap.py), [decisões M3](../docs/decisoes/M3.md), [decisões M4](../docs/decisoes/M4.md), SKS §§13.3, 14.3–14.5. A fórmula do fan-out é uma propriedade do layout implementado, não uma medida experimental.

### 2.5. Índices secundários e composição dos métodos de acesso

O registry M8 prevê as seguintes famílias obrigatórias:

| Organização primária | Caminho auxiliar | Exemplo de configuração do registry |
|---|---|---|
| Heap | Sem índice | heap |
| Heap | Hash secundário UNIQUE | CPF |
| Heap | B+ secundária NOT UNIQUE | cod_curso |
| B+ | Primária UNIQUE | DRE |
| B+ | Primária NOT UNIQUE | cod_curso |
| B+ | B+ secundária clustering NOT UNIQUE | DRE primário; cod_curso secundário |
| Hash | Primária UNIQUE | DRE |
| Hash | Primária NOT UNIQUE | cod_curso |
| Hash | B+ secundária clustering NOT UNIQUE | DRE primário; cod_curso secundário |

O índice Hash secundário sobre Heap armazena chave e RID. O índice B+ secundário não repete chaves nas folhas: para cada valor existe uma entrada que referencia uma cadeia persistente de blocos de referências. Quando a chave tem **uma única** referência física, o RID fica embutido na própria entrada da folha e a cadeia só é criada na segunda referência (E15). Sem isso, um campo quase único como CR gastava uma página de referências por registro, e A4/A6 liam 2 blocos por registro (o dobro do estimado na primeira campanha). A composição com uma B+ UNIQUE reaproveita o balanceamento e o encadeamento já implementados na árvore primária. Os blocos do índice são acessados pela área de buffer destinada a índices.

Na B+ primária, o RID posicional pode mudar quando registros se deslocam após inserção, divisão ou remoção. Por esse motivo, o índice secundário guarda uma referência lógica à organização. No caso não único, a proposta M8 acrescenta a chave primária lógica ao valor de organização, permitindo distinguir registros do mesmo grupo. A resolução pode exigir uma nova travessia e busca dentro do grupo. A solução evita referências físicas obsoletas e foi aceita pelo líder na E15 (D-M8-5; [issue #17](https://github.com/Kauagpaiva/banco-de-dados/issues/17); `docs/INTERFACES.md`).

O clustering adotado é uma aproximação operacional: listas de RIDs são ordenadas por bloco e slot; sobre B+ primária, as referências são ordenadas logicamente, sem garantia de ordem física dos endereços. Isso não equivale a reorganizar a tabela pelo campo secundário. A seção 5.2 mostra o efeito da localidade no acesso secundário por DRE; isso não implica clustering físico em todos os métodos. As alternativas de duplicar chaves nas folhas ou armazenar toda a lista em RAM foram rejeitadas por incompatibilidade com a representação exigida e com a contabilidade de blocos.

Além das famílias obrigatórias, os experimentos opcionais do M9 motivaram suporte a B+ secundária UNIQUE em Heap, B+ secundária sem clustering e Hash secundário UNIQUE sobre B+ primária UNIQUE. A manutenção utiliza operações de inserção e remoção coordenadas com os índices, sem pretensão de oferecer transações ACID. O loader calcula estatísticas exatas após a carga; os conjuntos de valores distintos usados nessa etapa não são estruturas de acesso durante consultas, mas implicam consumo de memória que cresce com a cardinalidade.

**Fonte:** [decisões M8](../docs/decisoes/M8.md), [secondary_bplus.py](../src/access/secondary_bplus.py), [code review M8](../ia_log/code_review/M8.md).

### 2.6. Executor e modelo de custo

| Decisão | Justificativa | Alternativa preterida |
|---|---|---|
| Caminho explícito de seleção A1–A6 ou Hash | Isola o efeito do método de acesso; combinações inválidas são rejeitadas em vez de ocultadas por fallback. | Otimizador automático ou substituir silenciosamente o caminho por scan. |
| Ordenação externa por runs e intercalação | Respeita o orçamento de trabalho e usa arquivos temporários para entradas maiores que M. | Ordenação integral de uma lista em memória. |
| Block nested-loop (BNL) com blocos da externa | Amortiza a releitura da interna por grupo de blocos; permite comparação direta com o modelo do livro. | Nested-loop tupla a tupla como algoritmo principal. |
| Indexed nested-loop (INL) com sondagem da interna | Reaproveita caminhos de igualdade de seleção; só é executado quando existe método de acesso ao campo. | Varredura da interna a cada tupla sem índice, disfarçada de INL. |
| Sort-merge join (SMJ) | Usa a ordem de uma B+ primária sobre a chave (`find_ordered`) e ordena as demais entradas por `external_sort`. No merge, o grupo de s com a mesma chave fica nas M−2 páginas de trabalho; só se não couber vai para um temporário e é feito BNL por lotes de r (E15). | A primeira versão copiava cada grupo para 2 temporários e relia o grupo de s por tupla de r (até 36× o estimado). |
| Partition-hash join | Particiona as entradas, trata partições que cabem em memória e usa reparticionamento ou fallback quando necessário. A função de partição é determinística (FNV-1a para chaves não numéricas), de modo que as medições se repetem entre execuções. | Tabela hash integral em RAM independente de M; `hash()` nativo (aleatorizado para str). |
| Custo em transferências e seeks separados | Não depende de uma taxa de transferência ou latência de disco real não calibrada. | Usar apenas tempo de relógio ou uma soma de unidades incompatíveis. |

O modelo é analítico e contém simplificações. Por exemplo, a B+ primária economiza a leitura separada de um bloco de dados quando o registro está na folha; o Hash usa a cadeia média de overflow; os termos de blocos parciais do hash join são explicitados. O M6 também registra uma errata aritmética no exemplo de seeks do SMJ do livro. A validação deve confrontar os custos com parâmetros reais e explicar diferenças decorrentes de cache, temporários, ocupação, skew e implementação.

**Fontes:** [M5](../docs/decisoes/M5.md), [M6](../docs/decisoes/M6.md), [join_smj.py](../src/executor/join_smj.py), [join_hash.py](../src/executor/join_hash.py), [cost_model.py](../src/bench/cost_model.py), SKS §§15.3–15.5. As correções do SMJ e do hash join estão registradas em [code review M5J](../ia_log/code_review/M5J.md).

## 3. Base de dados e esquema físico

### 3.1. Esquema relacional

A base representa um ambiente universitário com relações mestre-detalhe, atributos de diferentes cardinalidades, atributos opcionais e multivalorados. Isso permite exercitar igualdade em chaves únicas, intervalos numéricos, junções PK–FK e equijoins em atributos que não definem a organização primária.

Na tabela abaixo, i = int, f = float, d = date, c(n) = char(n), v(n) = varchar(n), L(n,k) = lista de até k elementos varchar(n). O símbolo ? indica atributo anulável.

| Relação | Atributos e tipos | Chave primária |
|---|---|---|
| Curso | codigo i; nome v(60); escola v(40); carga_horaria i; prof_coordenador v(40); email v(40); endereco_secretaria v(100); telefones L(15,3) | codigo |
| Disciplina | codigo i; cod_curso i; nome v(60); ementa v(200); carga_horaria i; pre_requisitos L(10,4) | codigo |
| Turma | numero i; cod_disciplina i; semestre i; ano i; horario v(20); sala v(10); professor v(40) | numero |
| Aluno | CPF c(11); DRE i; nome v(60); data_nasc d; sexo c(1); endereco v(100); emails L(40,3); cod_curso i; CR f; prof_orientador v(40)? | DRE |
| Detalhes_do_Aluno | CPF c(11); nome_mae v(60); nome_pai v(60)?; telefone v(15); naturalidade v(40); renda_familiar f; observacoes v(200)? | CPF |
| Inscricao_Aluno_Turma | DRE i; numero_turma i; frequencia f; media_final f? | (DRE, numero_turma) |

As restrições referenciais são Aluno.cod_curso → Curso.codigo, Disciplina.cod_curso → Curso.codigo, Turma.cod_disciplina → Disciplina.codigo, Inscricao.DRE → Aluno.DRE, Inscricao.numero_turma → Turma.numero e Detalhes_do_Aluno.CPF → Aluno.CPF. O CPF de Aluno é uma chave candidata UNIQUE no gerador e na referência SQLite. Os códigos são inteiros para favorecer comparação e codificação compacta; CPF é texto de comprimento fixo para preservar zeros iniciais. Listas permanecem no registro em vez de relações auxiliares, de modo a avaliar o formato multivalorado previsto no enunciado.

**Fonte:** [esquemas.py](../src/access/esquemas.py), [M0, D26](../docs/decisoes/M0.md), [M7, D-M7-4 e 7](../docs/decisoes/M7.md).

### 3.2. Geração e volumes

A geração é determinística por semente e por relação. Permutações afins produzem as ordens de emissão e as chaves sem exigir a materialização da população inteira. As chaves estrangeiras são construídas dentro de domínios conhecidos; os pares de inscrição são gerados sem repetição, respeitando a capacidade combinatória aluno–turma. A escolha é preferível à geração por rejeição com grandes conjuntos auxiliares.

Para CR, o gerador utiliza postos de uma normal truncada, com precisão adaptada ao volume. Os limiares x1 e x50 são definidos para que os predicados CR > x1 e CR < x50 selecionem, respectivamente, cerca de 1% e 50% da relação (arredondamento à cardinalidade inteira). A distribuição de professores controla a multiplicidade do equijoin não único; orientadores nulos não participam da igualdade SQL. A campanha registra seletividades de 1% e 50% para CR e DRE (200 e 10.000 registros de Aluno).

| Relação | Perfil teste | Perfil medio | Perfil completo |
|---|---:|---:|---:|
| Curso | 10 | 30 | 50 |
| Disciplina | 100 | 500 | 2.000 |
| Turma | 300 | 2.000 | 8.000 |
| Aluno | 1.000 | 5.000 | 20.000 |
| Detalhes_do_Aluno | 1.000 | 5.000 | 20.000 |
| Inscricao_Aluno_Turma | 5.000 | 25.000 | 100.000 |

*Tabela de cardinalidades configuradas, não de resultados medidos.* Fonte: [config/base.yaml](../config/base.yaml); parâmetros do gerador: [M7.yaml](../config/modulos/M7.yaml), [decisões M7](../docs/decisoes/M7.md).

### 3.3. Dimensão dos registros e blocagem

Sejam B o tamanho do bloco, H os bytes de cabeçalho, R os bytes reservados, S os bytes por slot e l o tamanho de um registro codificado. Para uma página não estendida com registros de tamanho uniforme, o limite de blocagem é

$$
fr_l=\left\lfloor\frac{B-H-R}{l+S}\right\rfloor.
$$

Em registros variáveis, essa expressão serve como referência de capacidade; a ocupação real depende dos comprimentos, dos slots reutilizados, dos espaços livres e da organização física. Para Heap, a reserva R é nula; para Hash, inclui o ponteiro de overflow. A B+ possui cabeçalhos e diretório próprios, de forma que a fórmula da SlottedPage não deve ser aplicada indiscriminadamente a seus nós.

| Relação | Parte fixa do codec (B) | Tamanho máximo codificado (B) |
|---|---:|---:|
| Curso | 57 | 398 |
| Disciplina | 37 | 357 |
| Turma | 41 | 111 |
| Aluno | 66 | 402 |
| Detalhes_do_Aluno | 60 | 435 |
| Inscricao_Aluno_Turma | 25 | 25 |

*Limites analíticos obtidos do RecordCodec sobre os esquemas declarados; não são médias experimentais. A parte fixa inclui bitmap e descritores. O máximo exclui o slot e o cabeçalho da página.*

A SlottedPage tem cabeçalho de 8 bytes e slot de 4 bytes ([page.py](../src/access/page.py)). Para Heap com B=4096, os limites conservadores de blocagem com registros de tamanho máximo, na ordem da tabela anterior, são 10, 11, 35, 10, 9 e 140 registros por página (valores analíticos, não medidos).

A tabela apresenta o perfil completo, B=4096, após a carga. Definimos br ativo como o total de blocos da organização, inclusive nós internos, e fr dados como nr/(dados+overflow). Índices secundários são contabilizados separadamente.

| Relação / organização | nr | Dados | Overflow | Índice interno | br ativo | fr dados | Fonte¹ |
|---|---:|---:|---:|---:|---:|---:|---|
| Curso / Heap | 50 | 3 | 0 | 0 | 3 | 16,67 | join_natural |
| Disciplina / Heap | 2.000 | 79 | 0 | 0 | 79 | 25,32 | join_natural |
| Turma / B+ número | 8.000 | 221 | 0 | 1 | 222 | 36,2 | join_nonunique |
| Aluno / Heap | 20.000 | 1.022 | 0 | 0 | 1.022 | 19,57 | sel_igualdade |
| Aluno / B+ DRE | 20.000 | 1.302 | 0 | 6 | 1.308 | 15,36 | sel_igualdade |
| Aluno / B+ CR | 20.000 | 1.354 | 0 | 10 | 1.364 | 14,77 | sel_faixa |
| Aluno / Hash DRE | 20.000 | 2.500 | 0 | 0 | 2.500 | 8 | sel_igualdade |
| Detalhes / Heap | 20.000 | 702 | 0 | 0 | 702 | 28,49 | join_unique |
| Inscrição / Heap | 100.000 | 715 | 0 | 0 | 715 | 139,86 | join_natural |
| Inscrição / B+ DRE | 100.000 | 1.137 | 0 | 8 | 1.145 | 87,95 | manutencao |
| Inscrição / Hash DRE | 100.000 | 767 | 258 | 0 | 1.025 | 97,56 | manutencao |

¹ Arquivo `results/completo/<fonte>_ocupacao.csv`. Em B+ excluímos nós internos do denominador de fr dados; em Hash incluímos overflow. Essa média global não é a capacidade máxima da página. Inscrição tem tamanho codificado fixo de 25 bytes, mesmo quando media_final é nula.

Ocupação auxiliar de Aluno: Heap + Hash(DRE) = 1.022 + 142 = 1.164 blocos ativos; Heap + B+(DRE) = 1.022 + 96 = 1.118; Heap + B+(CR) = 1.022 + 129 = 1.151. Inscrição Heap + B+(DRE,NU) = 715 + 20.080 = 20.795 blocos ativos, evidenciando o custo de listas de referências para chaves repetidas. Fontes: `sel_igualdade_ocupacao.csv`, `sel_faixa_ocupacao.csv`, `join_natural_ocupacao.csv`.

### 3.4. Reprodução dos tamanhos efetivos dos registros

Medição complementar realizada em 01/12/2026, fora das operações medidas da bancada: percorremos o gerador determinístico do perfil completo (semente 42) e codificamos cada registro com `RecordCodec.encode`. Os arquivos `datagen.py`, `record.py`, `esquemas.py`, `contracts.py`, `config.py`, `config/base.yaml` e `config/modulos/M7.yaml` foram verificados por SHA de blob Git e são idênticos na cópia local utilizada e na main 1a91287b. Esta é uma reprodução do conteúdo lógico, não uma nova campanha de I/O.

| Relação | Registros | Soma de bytes codificados | Mín. (B) | Máx. observado (B) | Média (B) |
|---|---:|---:|---:|---:|---:|
| Curso | 50 | 10.451 | 187 | 234 | 209,0200 |
| Disciplina | 2.000 | 309.070 | 130 | 180 | 154,5350 |
| Turma | 8.000 | 680.128 | 80 | 89 | 85,0160 |
| Aluno | 20.000 | 4.042.088 | 135 | 263 | 202,1044 |
| Detalhes_do_Aluno | 20.000 | 2.762.316 | 94 | 177 | 138,1158 |
| Inscricao_Aluno_Turma | 100.000 | 2.500.000 | 25 | 25 | 25,0000 |

Fonte: [medição complementar dos registros](../results/estatisticas_registros.csv). O roteiro reproduzível usa a mesma função de geração e o mesmo codec do projeto; as médias excluem cabeçalhos, slots, índices, reserva e fragmentação. Não devem ser multiplicadas por br para inferir ocupação física.

A mesma reprodução recuperou V(R,A), seguindo a implementação de `atualizar_catalogo`: exclui `None` e representa listas como tuplas. O arquivo [cardinalidades dos atributos](../results/cardinalidades_atributos.csv) contém todos os campos, com valores distintos não nulos e contagem de nulos. Exemplos relevantes aos experimentos: V(Aluno,DRE)=20.000, V(Aluno,CR)=20.000, V(Aluno,cod_curso)=50, V(Aluno,prof_orientador)=2.000 (2.043 nulos); V(Turma,professor)=2.000; V(Inscrição,DRE)=20.000. A unicidade por CPF também foi reproduzida (20.000 valores distintos em Aluno e em Detalhes).

### 3.5. Parâmetros físicos e espaço reservado

O diagnóstico complementar foi executado com sucesso em 01/12/2026 ([GitHub Actions, execução 46707095783](https://github.com/Kauagpaiva/banco-de-dados/actions/runs/46707095783), commit 1b1d2a8). O código de armazenamento é o mesmo da main identificada no início do relatório. Foram reproduzidas 51 cargas isoladas: 41 associadas aos oito experimentos do perfil completo e 10 cargas suplementares vinculadas ao YAML smoke, também executadas no perfil completo. As seis configurações de manutenção da matriz principal foram medidas antes e depois. Não houve repetição das consultas da campanha de 30/11. Os resultados complementares são identificados separadamente para não confundir as duas execuções.

Os dados brutos por configuração, incluindo valores distintos, estatísticas de índice, cabeçalho, tamanho de arquivo e fase, estão em [fisico_m13.jsonl](../results/diagnostico_m13/fisico_m13.jsonl); os extratos tabulares estão em [arquivos.csv](../results/diagnostico_m13/arquivos.csv) e [indices.csv](../results/diagnostico_m13/indices.csv). A rotina verifica o tamanho lógico do arquivo no SO contra o número de blocos alocados do cabeçalho. As médias codificadas e V(R,A) coincidem com a reprodução da seção 3.4 em todas as 51 cargas.

**Ocupação por configuração de carga.** Valores em blocos da coluna B. Ativos e reserva permanente incluem a organização primária, índices auxiliares e páginas de referências. A reserva inclui os cabeçalhos, páginas livres e extents ainda não utilizados. Catálogo e temporários são separados, mas incluídos no total. Cada carga usa diretório isolado; não somar as linhas como se fossem uma única base. Em um ponto de junção o catálogo é compartilhado; o diagnóstico não pretende reproduzir o pico simultâneo de temporários durante as consultas.

| Relação / método | B (bytes) | Ativos | Reservados permanentes | Catálogo | Temporário | Total reservado |
|---|---:|---:|---:|---:|---:|---:|
| Aluno / heap | 2.048 | 2.075 | 2.081 | 9 | 0 | 2.090 |
| Aluno / heap | 4.096 | 1.022 | 1.025 | 9 | 0 | 1.034 |
| Aluno / heap | 8.192 | 507 | 513 | 9 | 0 | 522 |
| Inscricao_Aluno_Turma / heap | 2.048 | 1.429 | 1.433 | 9 | 0 | 1.442 |
| Inscricao_Aluno_Turma / heap | 4.096 | 715 | 721 | 9 | 0 | 730 |
| Inscricao_Aluno_Turma / heap | 8.192 | 355 | 361 | 9 | 0 | 370 |
| Curso / heap | 4.096 | 3 | 9 | 9 | 0 | 18 |
| Disciplina / heap | 4.096 | 79 | 81 | 9 | 0 | 90 |
| Curso / Curso_bplus | 4.096 | 5 | 9 | 9 | 129 | 147 |
| Disciplina / Disc_bplus_fk | 4.096 | 106 | 113 | 9 | 129 | 251 |
| Disciplina / Disc_idx_fk | 4.096 | 130 | 147 | 9 | 0 | 156 |
| Curso / Curso_hashidx | 4.096 | 4 | 18 | 9 | 0 | 27 |
| Aluno / heap | 4.096 | 1.022 | 1.025 | 9 | 0 | 1.034 |
| Aluno / AlunoC_bplus_fk | 4.096 | 1.365 | 1.369 | 9 | 129 | 1.507 |
| Aluno / AlunoC_idx_fk | 4.096 | 1.087 | 1.099 | 9 | 0 | 1.108 |
| Inscricao_Aluno_Turma / heap | 4.096 | 715 | 721 | 9 | 0 | 730 |
| Aluno / Aluno_bplus | 4.096 | 1.308 | 1.313 | 9 | 129 | 1.451 |
| Inscricao_Aluno_Turma / Insc_bplus_fk | 4.096 | 1.145 | 1.153 | 9 | 129 | 1.291 |
| Inscricao_Aluno_Turma / Insc_idx_fk | 4.096 | 20.795 | 20.803 | 9 | 0 | 20.812 |
| Aluno / Aluno_hashidx | 4.096 | 1.164 | 1.170 | 9 | 0 | 1.179 |
| Turma / Turma_bplus | 4.096 | 222 | 225 | 9 | 129 | 363 |
| Aluno / Aluno_bplus_prof | 4.096 | 3.340 | 3.347 | 9 | 129 | 3.485 |
| Turma / Turma_bplus_prof | 4.096 | 2.255 | 2.267 | 9 | 129 | 2.405 |
| Detalhes_do_Aluno / Det_heap | 4.096 | 702 | 705 | 9 | 0 | 714 |
| Aluno / Aluno_bplus_hashCPF | 4.096 | 1.450 | 1.458 | 9 | 129 | 1.596 |
| Detalhes_do_Aluno / Det_hashCPF | 4.096 | 852 | 858 | 9 | 0 | 867 |
| Aluno / heap | 4.096 | 1.022 | 1.025 | 9 | 0 | 1.034 |
| Aluno / bplus_DRE | 4.096 | 1.308 | 1.313 | 9 | 65 | 1.387 |
| Aluno / hash_DRE | 4.096 | 2.500 | 2.505 | 9 | 0 | 2.514 |
| Aluno / heap_hashCPF_bplusCR | 4.096 | 1.301 | 1.316 | 9 | 0 | 1.325 |
| Inscricao_Aluno_Turma / Insc_bplus_DRE | 4.096 | 1.145 | 1.153 | 9 | 65 | 1.227 |
| Inscricao_Aluno_Turma / Insc_hash_DRE | 4.096 | 1.025 | 1.033 | 9 | 0 | 1.042 |
| Aluno / heap_bplusidx_CR | 4.096 | 1.151 | 1.163 | 9 | 0 | 1.172 |
| Aluno / heap | 4.096 | 1.022 | 1.025 | 9 | 0 | 1.034 |
| Aluno / bplus_CR | 4.096 | 1.364 | 1.369 | 9 | 65 | 1.443 |
| Aluno / heap_bplusidx_CR | 4.096 | 1.151 | 1.163 | 9 | 0 | 1.172 |
| Aluno / bplus_DRE | 4.096 | 1.308 | 1.313 | 9 | 65 | 1.387 |
| Aluno / heap_bplusidx_DRE | 4.096 | 1.118 | 1.123 | 9 | 0 | 1.132 |
| Aluno / hash_DRE | 4.096 | 2.500 | 2.505 | 9 | 0 | 2.514 |
| Aluno / heap_hashidx | 4.096 | 1.164 | 1.170 | 9 | 0 | 1.179 |
| Aluno / heap_bplusidx | 4.096 | 1.118 | 1.123 | 9 | 0 | 1.132 |

**Parâmetros observados dos índices.** P = organização primária; S = índice secundário. Para Hash a altura 1 é uma convenção de interface; a média e o máximo representam blocos de overflow por bucket (não incluem o bucket primário). A B+ secundária inclui as páginas de referências na contagem de blocos ativos. Configurações idênticas quanto às métricas da tabela são apresentadas uma só vez; a tabela completa permanece no CSV.

| Relação / campo | Tipo | P/S | Altura | Fan-out | Blocos ativos | Buckets | Overflow médio / máx. |
|---|---|---|---:|---:|---:|---:|---:|
| Curso / codigo | bplus | P | 2 | 341 | 5 | — | — |
| Disciplina / cod_curso | bplus | P | 2 | 205 | 106 | — | — |
| Disciplina / cod_curso | bplus | S | 1 | 341 | 51 | — | — |
| Curso / codigo | hash | S | 1 | — | 1 | 1 | 0,000 / 0 |
| Aluno / cod_curso | bplus | P | 3 | 205 | 1.365 | — | — |
| Aluno / cod_curso | bplus | S | 1 | 341 | 65 | — | — |
| Aluno / DRE | bplus | P | 3 | 341 | 1.308 | — | — |
| Inscricao_Aluno_Turma / DRE | bplus | P | 3 | 205 | 1.145 | — | — |
| Inscricao_Aluno_Turma / DRE | bplus | S | 2 | 341 | 20.080 | — | — |
| Aluno / DRE | hash | S | 1 | — | 142 | 93 | 0,527 / 1 |
| Turma / numero | bplus | P | 2 | 341 | 222 | — | — |
| Aluno / prof_orientador | bplus | S | 2 | 89 | 2.032 | — | — |
| Turma / professor | bplus | S | 2 | 89 | 2.033 | — | — |
| Aluno / CPF | hash | S | 1 | — | 142 | 99 | 0,434 / 1 |
| Detalhes_do_Aluno / CPF | hash | S | 1 | — | 150 | 111 | 0,351 / 1 |
| Aluno / DRE | hash | P | 1 | — | 2.500 | 2500 | 0,000 / 0 |
| Aluno / CPF | hash | S | 1 | — | 150 | 111 | 0,351 / 1 |
| Aluno / CR | bplus | S | 2 | 341 | 129 | — | — |
| Inscricao_Aluno_Turma / DRE | hash | P | 1 | — | 1.025 | 767 | 0,336 / 1 |
| Aluno / CR | bplus | P | 3 | 205 | 1.364 | — | — |
| Aluno / DRE | bplus | S | 2 | 341 | 96 | — | — |

**Ocupação antes e depois da manutenção (B = 4096).**

| Relação / método | Ativos antes / depois | Reserva permanente antes / depois | Reserva total antes / depois |
|---|---:|---:|---:|
| Aluno / heap | 1.022 / 1.022 | 1.025 / 1.025 | 1.034 / 1.034 |
| Aluno / bplus_DRE | 1.308 / 1.308 | 1.313 / 1.313 | 1.387 / 1.387 |
| Aluno / hash_DRE | 2.500 / 2.500 | 2.505 / 2.505 | 2.514 / 2.514 |
| Aluno / heap_hashCPF_bplusCR | 1.301 / 1.322 | 1.316 / 1.340 | 1.325 / 1.349 |
| Inscricao_Aluno_Turma / Insc_bplus_DRE | 1.145 / 1.145 | 1.153 / 1.153 | 1.227 / 1.227 |
| Inscricao_Aluno_Turma / Insc_hash_DRE | 1.025 / 1.109 | 1.033 / 1.113 | 1.042 / 1.122 |

O Heap de Aluno mantém 1.025 blocos reservados em seu arquivo permanente. Com dois índices secundários, a reserva permanente cresce de 1.316 para 1.340 blocos (24 blocos, 98.304 bytes), enquanto a contagem ativa cresce em 21 blocos. No Hash de Inscrição, a reserva aumenta de 1.033 para 1.113 blocos (80 blocos, 327.680 bytes), embora a ocupação ativa cresça em 84: parte da capacidade já estava disponível no extent anterior. A B+ primária de Inscrição permanece em 1.153 blocos reservados permanentes. Esses resultados mostram por que ocupação ativa e capacidade reservada não são intercambiáveis.

A existência de um arquivo de referências vazio nos índices B+ de DRE e CR ainda implica um bloco de cabeçalho; em Inscrição, o arquivo de referências contém 20.000 blocos ativos (atributo não único). A organização Heap mais esse índice reserva 20.803 blocos permanentes (85.209.088 bytes), contra 1.153 blocos da B+ primária por DRE; o custo de espaço é relevante para a escolha física.

## 4. Metodologia experimental

### 4.1. Matriz de operações e fatores

A unidade experimental é uma combinação de relação, organização, índice, caminho de acesso, algoritmo, memória disponível e política do buffer. O runner expande as combinações definidas em YAML, reutilizando uma base quando a configuração de carga é a mesma e isolando os ensaios de manutenção.

| Experimento | Questão investigada | Arquivo de configuração |
|---|---|---|
| Seleção pontual em DRE | Comparar busca linear, B+ primária, Hash primário, Hash secundário e B+ secundária. | sel_igualdade.yaml |
| Seleção por faixa | Comparar Heap, B+ primária e B+ secundária sob baixa e alta seletividade em CR; faixa em DRE é opcional. | sel_faixa.yaml |
| Junção mestre-detalhe | Comparar algoritmos e configurações a–e para menor×menor, menor×maior e maior×maior. | join_natural.yaml |
| Equijoin UNIQUE | Aluno × Detalhes_do_Aluno pelo CPF, sem alterar o campo da organização primária. | join_unique.yaml |
| Equijoin NOT UNIQUE | Turma × Aluno por professor e prof_orientador. | join_nonunique.yaml |
| Políticas de buffer | Comparar LRU, MRU, FIFO e Clock em BNL, INL e faixa A6. | politicas_buffer.yaml |
| Manutenção | Medir alterações de ocupação e I/O após remoção e reinserção dos mesmos registros. | manutencao.yaml |
| Tamanho do bloco | Variar B com M fixo em páginas (ensaio opcional). | block_size.yaml |

Fonte: [config/experimentos](../config/experimentos/). A junção mestre-detalhe é implementada por igualdade PK–FK explícita, preservando o significado do NATURAL JOIN requerido no enunciado, sem interpretar SQL automaticamente.

Os casos da junção mestre-detalhe são:

| Caso | Mestre | Detalhe |
|---|---|---|
| a | Heap, sem índice no campo | Heap, sem índice no campo |
| b | B+ primária sobre PK | Heap |
| c | B+ primária sobre PK | B+ primária NOT UNIQUE sobre FK |
| d | B+ primária sobre PK | Heap + B+ secundária sobre FK |
| e | Heap + Hash secundário sobre PK | Heap + B+ secundária sobre FK |

As relações Curso–Disciplina, Curso–Aluno e Aluno–Inscricao representam os três regimes de tamanho previstos. Com M=128 (126 páginas para lotes), os pares Heap–Heap têm respectivamente (3,79), (3,1.022) e (1.022,715) blocos; ambas, uma ou nenhuma relação cabem no lote. Fonte: join_natural_ocupacao.csv. O plano de referência usa BNL, SMJ e partition-hash join em todos os casos configurados, além de INL quando existe acesso no campo da interna. A escolha automática da externa do BNL usa o número de blocos; no INL, a interna é escolhida pela disponibilidade do método de acesso.

### 4.2. Protocolo de medição

O runner seleciona os parâmetros de cada ponto, constrói ou recupera a base correspondente ao cache da execução, configura a política e realiza uma execução não registrada para estabilizar o estado e validar a saída. Em cada repetição de consulta, executa `drop_all()` e `reset_stats()`, mede a primitiva até consumir o iterador e coleta a contagem física. Essa preparação esvazia o buffer, mas não reinicializa a posição do braço simulado; por isso o aquecimento também é relevante para a reprodutibilidade dos seeks.

A política-base é LRU, com MRU nos ensaios BNL indicados nos YAMLs. Os perfis de junção usam valores configurados de M de 10, 32 e 128 páginas, respectivamente. Quando necessário, a repartição do buffer é ajustada por override; o ensaio de políticas reduz a área de dados no perfil de teste para tornar a substituição observável.

As consultas são repetidas pelo menos três vezes, com limite padrão de sete, e o critério de parada é CV de tempo e de transferências inferior a 5%. Para observações x1,…,xk, o runner usa o coeficiente de variação populacional:

$$
CV(x)=\frac{\sqrt{k^{-1}\sum_{i=1}^k(x_i-\bar x)^2}}{\bar x}.
$$

Recalculando o CV populacional dos CSVs, 56 das 115 configurações de consulta chegaram a sete repetições sem CV temporal inferior a 5%. Leituras, gravações, seeks e hit rate foram invariantes entre repetições de cada configuração. O tempo de parede é, portanto, apenas indicativo. Manutenção é uma exceção no runner atual: há uma medição por ponto, com remoção aproximada de 5% e reinserção das mesmas tuplas; o conteúdo final é preservado. A seleção das vítimas não entra na medição, mas o flush das páginas alteradas é contabilizado.

A referência SQLite contém os mesmos registros, restrições de chave e FKs. Para as consultas, a verificação compara cardinalidade e checksum comutativo das chaves primárias da saída; no caso de junções, considera as chaves das duas relações. A verificação ocorre no aquecimento e o resultado é associado às repetições. O checksum é uma verificação eficiente, não uma prova de igualdade completa de todos os atributos; os testes de integração complementam essa checagem.

### 4.3. Indicadores e comparação analítica

| Indicador | Definição/registro |
|---|---|
| Transferências T | leituras + gravacoes (blocos físicos). |
| Seeks S | leituras e gravações classificadas como aleatórias no modelo de braço global. |
| Requisições, hits e misses | Contadores do buffer; taxa de acerto = hits / requests para requests > 0. |
| Escritas dirty e forçadas | dirty_evictions e forced_writes. |
| Saída | tuplas_saida; seletividade = tuplas_saida / nr para seleção. |
| Tempo | tempo_s; indicador complementar, não substituto da contagem de blocos. |
| Estimativa | est_transf e est_seeks, calculadas pelo M6 com os parâmetros da base. |
| Diferença relativa | dif_rel; para T estimado não nulo, interpretar como (T medido − T estimado) / T estimado. |
| Ocupação | arquivo separado *_ocupacao.csv com dados, overflow, indice, total e registros por estrutura e momento. |

A ocupação dos CSVs é **ativa**, não a extensão integral dos arquivos. O método `FileManager.header(fid)` fornece `num_alocados`, `num_livres`, `proximo` e `extents`. A reserva física em bytes é B(1 + num_alocados), incluindo cabeçalho; os blocos ativos são proximo − 1 − num_livres. Para um único arquivo com a blocos ativos e extents de 8 blocos, 1 + 8⌈a/8⌉ é somente um limite inferior, não uma medida, pois a reserva pode conter blocos livres. Devem ser somados os arquivos de dados, índices e referências relevantes, sem confundir contagem ativa com espaço reservado. Os CSVs de E17 não preservam cabeçalhos por arquivo; a seção 3.5 e os arquivos de diagnóstico E18 apresentam a reserva observada em cargas complementares, inclusive antes/depois da manutenção. Fonte: [file_manager.py](../src/storage/file_manager.py), [config/base.yaml](../config/base.yaml).

Como referência para comparação, para relações r e s, br e bs blocos, nr tuplas da externa, M páginas de trabalho e h altura do índice:

| Operação | Referência de transferências (caso descrito) |
|---|---|
| A1 linear | br |
| A1 por chave (média) | br/2 |
| A2 B+ primária UNIQUE | h |
| A5 faixa em B+ primária | h + b, com b blocos de resposta estimados |
| BNL | br + ceil(br/(M−2))·bs; br+bs se a interna cabe em M−2 |
| INL | br + nr·c, com c custo de sondagem da interna |
| SMJ com entradas ordenadas | br + bs no modelo de intercalação; acrescentar custo de ordenação/materialização quando necessário |
| Partition-hash join sem recursão | 3(br+bs)+4nh, com nh partições; caso em memória e recursivo têm fórmulas próprias |

Essas expressões são referências do modelo, não previsões medidas. Os seeks são calculados separadamente pelo M6. O modelo simplifica custos de cadeias secundárias, efeitos da cache e resolução de referências lógicas. A implementação atual do runner usa a cardinalidade de saída observada no cálculo de seletividade, para reduzir a influência de erros de estimação de cardinalidade sobre a comparação do algoritmo. A escolha de nh no modelo nem sempre corresponde ao número efetivo de partições do executor, o que deve ser anotado.

**Fontes:** [cost_model.py](../src/bench/cost_model.py), [M6](../docs/decisoes/M6.md), [runner.py](../src/bench/runner.py), [M9](../docs/decisoes/M9.md), [configuração experimental](../config/experimentos/_base.yaml), SKS §§15.3–15.5.

### 4.4. Reprodutibilidade e critérios de aceitação

A campanha E17 foi refeita após E15 em 30/11/2026, no perfil completo, com oito YAMLs em paralelo e pastas de dados isoladas (ver [M12](../progress/M12.md)). Para reproduzir sequencialmente em uma cópia de trabalho:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m src.bench.runner --perfil completo --exp todos
mkdir -p results/completo
mv results/*.csv results/completo/
.venv/bin/python -m src.bench.plots results/completo --resumo results/RESUMO.md
```

A CI da versão integrada registrou 927 testes aprovados e seis testes de estresse excluídos da execução padrão ([log](https://github.com/Kauagpaiva/banco-de-dados/actions/runs/46561343885)). As tabelas e figuras usam transferências médias das repetições. A validação SQLite das consultas é realizada no aquecimento e propagada às repetições; na manutenção ocorre após as alterações. Não são 580 verificações independentes.

## 5. Resultados

Perfil completo, campanha 30/11 após E15. Fonte: [CSVs](../results/completo/) e [síntese](../results/RESUMO.md). Todas as 580 observações têm `ok_sqlite=True`, distribuídas por 121 configurações. T = leituras + gravações; est. = custo M6 com parâmetros do catálogo. I/O estável em cada configuração.

| Experimento | Configurações | Observações | Sete repetições sem CV temporal < 5% |
|---|---:|---:|---:|
| block_size | 6 | 30 | 3 |
| join_natural | 57 | 278 | 26 |
| join_nonunique | 11 | 53 | 5 |
| join_unique | 11 | 54 | 5 |
| manutencao | 6 | 6 | — |
| politicas_buffer | 12 | 57 | 5 |
| sel_faixa | 12 | 60 | 6 |
| sel_igualdade | 6 | 42 | 6 |
| Total | 121 | 580 | 56 |

O tempo não fundamenta a comparação de algoritmos devido à execução paralela e à não convergência temporal.

### 5.1. Seleção por igualdade (`sel_igualdade.csv`, figura `sel_igualdade_medido_estimado.png`)

| Caminho (Aluno, 20 000 registros, 1 022 blocos) | T medido | T estimado |
|---|---:|---:|
| A1 — varredura linear (Heap) | 1 022 | 1 022 |
| A1 — linear parando na chave (Heap) | 163 | 511 (média br/2) |
| A2 — B+ primária UNIQUE sobre DRE | 3 | 3 |
| Hash primário sobre DRE | 1 | 1 |
| Hash secundário (Heap + hash(DRE)) | 2 | 2,5 |
| A4 — Heap + B+ secundária sobre DRE | 3 | 3 |

O hash primário é o melhor caminho para igualdade (1 bloco), seguido do hash secundário e da B+. O "A1 parando na chave"
mede 163, não br/2 = 511: o aluno buscado (o do meio da faixa de DRE) está na posição física 3.183 de 20.000, no bloco ≈163,
porque o gerador emite os alunos em ordem permutada; o modelo usa o caso médio.

![Figura 2 — Seleção pontual: medido × estimado](../results/completo/plots/sel_igualdade_medido_estimado.png)

*Figura 2 — Seleção pontual: medido × estimado. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

### 5.2. Seleção por faixa — 1% e 50% (`sel_faixa.csv`, figura `sel_faixa_medido_estimado.png`)

| Caminho | CR, 1% | est. | CR, 50% | est. |
|---|---:|---:|---:|---:|
| A1 — linear (Heap) | 1 022 | 1 022 | 1 022 | 1 022 |
| A5 — B+ primária sobre CR | 16 | 17 | 678 | 685 |
| A6 — Heap + B+ secundária sobre CR | 202 | 202 | 10 047 | 10 002 |

- Com B+ **primária** no campo da faixa (A5), o custo é o caminho até a folha mais as folhas da faixa: 16 blocos a 1% e 678 a 50%.
- O índice **secundário** (A6) custa 1 bloco por registro selecionado (livro: hi + n). Bom a 1% (202 contra 1 022 da varredura),
  **péssimo a 50%** (10 047, ~10× a varredura linear). O cruzamento teórico aproximado, ignorando descida e cache, é 1.022/20.000 ≈ 5,1%. A campanha só testou 1% e 50%, não o cruzamento.
- Antes da E15 o A6 sobre CR media o **dobro** (cerca de 402 e 20 mil): o índice gastava uma página de referências por chave. Com a referência
  única embutida na folha, o medido passou a coincidir com o estimado (seção 2.5).
- Sobre DRE o A6 mede **menos** que o estimado (92 a 1% e 4 150 a 50%). O Heap **não** está em ordem de DRE, mas a permutação
  afim do gerador põe DREs consecutivos com passo fixo (2.501 posições), e os 200 maiores DREs caem em apenas ≈90 blocos
  distintos (hit rate 0,55); a 50% o buffer reaproveita blocos revisitados (hit rate 0,59). O modelo supõe um bloco por registro.

![Figura 3 — Seleção por faixa: medido × estimado](../results/completo/plots/sel_faixa_medido_estimado.png)

*Figura 3 — Seleção por faixa: medido × estimado. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

![Figura 4 — Ocupação ativa por organização e índice](../results/completo/plots/sel_faixa_ocupacao.png)

*Figura 4 — Ocupação ativa por organização e índice. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

### 5.3. Junções

M=128. As tabelas abrangem todos os 57 cenários mestre-detalhe de `join_natural.csv`, medido / estimado em blocos. — significa não aplicável.

**Menor × menor — Curso × Disciplina**

| Caso | BNL | SMJ | Hash | INL | Menor T |
|---|---:|---:|---:|---:|---|
| a | 82 / 82 | 249 / 246 | 374 / 82 | — | BNL |
| b | 83 / 84 | 244 / 242 | 375 / 84 | 84 / 4.079 | BNL |
| c | 109 / 111 | 109 / 111 | 403 / 111 | 110 / 4.106 | BNL / SMJ |
| d | 83 / 84 | 244 / 242 | 375 / 84 | 84 / 4.079 | BNL |
| e | 82 / 82 | 249 / 246 | 374 / 82 | 83 / 4.079 | BNL |

**Menor × maior — Curso × Aluno**

| Caso | BNL | SMJ | Hash | INL | Menor T |
|---|---:|---:|---:|---:|---|
| a | 1.025 / 1.025 | 5.306 / 5.119 | 3.869 / 3.107 | — | BNL |
| b | 1.026 / 1.027 | 5.301 / 5.115 | 3.870 / 3.113 | 1.027 / 41.022 | BNL |
| c | 1.359 / 1.370 | 1.359 / 1.370 | 4.653 / 4.154 | 1.360 / 41.365 | BNL / SMJ |
| d | 1.026 / 1.027 | 5.301 / 5.115 | 3.870 / 3.113 | 1.027 / 41.022 | BNL |
| e | 1.025 / 1.025 | 5.306 / 5.119 | 3.869 / 3.107 | 1.026 / 41.022 | BNL |

**Maior × maior — Aluno × Inscrição**

| Caso | BNL | SMJ | Hash | INL | Menor T |
|---|---:|---:|---:|---:|---|
| a | 6.847 / 6.847 | 8.995 / 8.685 | 14.717 / 5.235 | — | BNL |
| b | 8.527 / 8.563 | 5.004 / 4.883 | 13.172 / 6.093 | 100.721 / 300.715 | SMJ |
| c | 14.157 / 14.225 | 2.439 / 2.453 | 13.594 / 7.395 | 2.445 / 301.145 | SMJ |
| d | 8.527 / 8.563 | 5.004 / 4.883 | 13.172 / 6.093 | 100.721 / 300.715 | SMJ |
| e | 6.847 / 6.847 | 8.995 / 8.685 | 14.717 / 5.235 | 137.446 / 200.715 | BNL |

No caso a maior × maior, Inscrição tem 715 blocos e Aluno, 1.022; nenhuma cabe em M−2=126. BNL usa Inscrição como externa: 715 + ceil(715/126) × 1.022 = 6.847. Nos pares com Curso, a menor cabe no lote e o custo no caso a é a soma dos blocos (82 e 1.025). BNL diverge até cerca de 1,8% do estimado nas junções naturais; a diferença decorre dos nós internos da B+.

SMJ fica dentro de 4% da estimativa nas junções naturais; no caso c maior × maior, as entradas ordenadas permitem 2.439 transferências. A generalização não vale para as equijunções: diferenças de −8,1% (CPF) e −18,2% (professor) no caso a.

Hash Join não tem sobrecusto uniforme: Curso × Disciplina caso a mede 374/82 = 4,56 vezes a estimativa; Curso × Aluno caso c mede 4.653/4.154 = 1,12; maior × maior caso a mede 14.717/5.235 = 2,81. Particionamento mesmo quando uma relação cabe em memória e o teste conservador de capacidade contribuem para o custo. O resultado lógico permanece válido.

INL depende da ordem da externa e da cache: no caso c maior × maior, 2.445 transferências contra 100.721 no caso b; hit rate de 0,994 contra 0,749. Não existe INL no caso a; o custo 1.026 em Curso × Aluno é do caso e (Hash secundário).

![Figura 5 — Junções naturais por caso, algoritmo e porte](../results/completo/plots/join_natural_juncao.png)

*Figura 5 — Junções naturais por caso, algoritmo e porte. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

**Equijunções — 22 configurações de join_unique.csv e join_nonunique.csv**

Os casos a, d e e preservam as organizações primárias, variando os índices secundários conforme os YAMLs. T medido / estimado.

**Aluno × Detalhes por CPF (UNIQUE)**

| Caso | BNL | SMJ | Hash | INL | Menor T |
|---|---:|---:|---:|---:|---|
| a | 8.514 / 8.550 | 9.240 / 10.050 | 7.740 / 6.074 | — | HASH |
| d | 8.514 / 8.550 | 9.240 / 10.050 | 7.740 / 6.074 | 29.776 / 40.702 | HASH |
| e | 8.514 / 8.550 | 9.240 / 10.050 | 7.740 / 6.074 | 29.776 / 40.702 | HASH |

**Turma × Aluno por professor (NOT UNIQUE)**

| Caso | BNL | SMJ | Hash | INL | Menor T |
|---|---:|---:|---:|---:|---|
| a | 2.825 / 2.838 | 6.257 / 7.650 | 5.481 / 4.634 | — | BNL |
| d | 2.825 / 2.838 | 6.257 / 7.650 | 5.481 / 4.634 | 82.987 / 88.050 | BNL |
| e | 2.825 / 2.838 | 6.257 / 7.650 | 5.481 / 4.634 | 82.987 / 88.050 | BNL |

No equijoin UNIQUE, Hash Join minimiza transferências (7.740); no NOT UNIQUE, BNL (2.825). INL é significativamente mais caro nestes cenários. Os índices secundários não reduzem os custos de BNL, SMJ e Hash nessas configurações porque não são usados como caminho de entrada nesses algoritmos.

![Figura 7 — Equijunção UNIQUE](../results/completo/plots/join_unique_juncao.png)

*Figura 7 — Equijunção UNIQUE. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

![Figura 8 — Equijunção NOT UNIQUE](../results/completo/plots/join_nonunique_juncao.png)

*Figura 8 — Equijunção NOT UNIQUE. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

### 5.4. Políticas de buffer (`politicas_buffer.csv`, figuras `politicas_buffer_hit_rate.png` e `politicas_buffer_juncao.png`)

| Operação | LRU | MRU | FIFO | CLOCK |
|---|---:|---:|---:|---:|
| BNL Aluno ⋈ Inscrição (Heap) | 6 847 | 6 847 | 6 847 | 6 847 |
| INL Inscrição ⋈ B+(DRE) | 100 721 | **97 464** | 100 721 | 100 721 |
| A6 sobre CR, 50% | 10 048 | **9 545** | 10 048 | 10 048 |

Nesse BNL, nenhuma relação cabe em M−2 e a interna é relida seis vezes; as quatro políticas têm o mesmo custo de 6.847. MRU reduz o custo do INL em 3,2% e do A6 em 5,0% frente a LRU nos padrões ensaiados. Não se trata de regra universal.

![Figura 9 — Hit rate por política](../results/completo/plots/politicas_buffer_hit_rate.png)

*Figura 9 — Hit rate por política. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

![Figura 10 — Custo por política](../results/completo/plots/politicas_buffer_juncao.png)

*Figura 10 — Custo por política. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

### 5.5. Tamanho de bloco e manutenção (`block_size.csv`, `manutencao.csv`)

| Bloco | A1 linear (Aluno) | BNL Aluno ⋈ Inscrição, M = 10 |
|---|---:|---:|
| 2 KB | 2 075 | 366 638 / est. 372 854 |
| 4 KB | 1 022 | 86 732 / est. 92 695 |
| 8 KB | 507 | 19 232 / est. 23 170 |

Dobrar B reduz a varredura aproximadamente à metade; BNL cai por fatores de 4,23 e 4,51. M=10 páginas permanece fixo, mas a memória em bytes cresce com B: não é uma comparação com memória em bytes constante.

Manutenção (remove 5% e reinsere os mesmos registros de Aluno): Heap 3 980, B+ 4 007 e Hash 4 000 transferências; Heap com dois
índices secundários (hash(CPF) + B+(CR)) 9 428 — **os dois índices mais que dobram as transferências totais**. As gravações passam de 1.990 para 4.545 (2,28 vezes). O índice Hash(CPF) cresce de 150 para 171 blocos; o Hash primário de Inscrição passa de 258 para 342 blocos de overflow. Os demais totais ativos permanecem estáveis. Fonte: manutencao.csv e manutencao_ocupacao.csv. A seção 3.5 complementa esses resultados com os extents efetivamente reservados por arquivo antes/depois.

![Figura 11 — Efeito do tamanho do bloco](../results/completo/plots/block_size_medido_estimado.png)

*Figura 11 — Efeito do tamanho do bloco. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

![Figura 12 — Ocupação antes e depois da manutenção](../results/completo/plots/manutencao_ocupacao.png)

*Figura 12 — Ocupação antes e depois da manutenção. Fonte: CSV correspondente da campanha completa de 30/11/2026; gráfico M12.*

### 5.6. Diferenças medido × estimado que permanecem

| Divergência | Causa | Onde |
|---|---|---|
| Hash join: exemplos de 1,12× a 4,56× o modelo nas junções naturais | particiona mesmo quando cabe em memória; teste "cabe?" conservador (maior registro) | `join_hash.py`; `docs/decisoes/M10.md` |
| INL bem abaixo do modelo | o livro usa pior caso com buffer frio por sonda; o buffer mantém a raiz e os níveis superiores | 5.3 |
| A6 sobre DRE abaixo do modelo | a permutação do gerador concentra os registros selecionados em poucos blocos | 5.2 |
| A1 "parando na chave" abaixo de br/2 | o registro buscado está no bloco ≈163 (ordem de geração permutada) | 5.1 |

## 6. Conclusão e recomendações

As 121 configurações e 580 observações registradas apresentam validação positiva por contagem e checksum contra SQLite. A revisão cruzada melhorou a concordância com o modelo, mas os custos de Hash Join, INL e alguns equijoins ainda se afastam das estimativas. A validação lógica não garante eficiência.

| Carga | Recomendação restrita às configurações ensaiadas |
|---|---|
| Igualdade | Hash primário (1 bloco); Hash secundário sobre Heap (2) ou B+ (3) |
| Faixa 1% | B+ primária (16); secundária se não for possível reorganizar (202 em CR; 92 em DRE) |
| Faixa 50% | B+ primária (678 em CR; 654 em DRE); na sua ausência, Heap scan (1.022) |
| Menor × menor e menor × maior, casos a–e | BNL; SMJ empata em c |
| Maior × maior, a/e | BNL (6.847) |
| Maior × maior, b/d | SMJ (5.004) |
| Maior × maior, c | SMJ (2.439); INL com externa ordenada é competitivo (2.445) |
| Equijoin UNIQUE | Hash Join (7.740) |
| Equijoin NOT UNIQUE | BNL (2.825) |
| Buffer | MRU para INL e A6 medidos; as políticas empataram para BNL |
| Manutenção | Criar índices somente quando o ganho de consulta compensa ocupação e manutenção |
| Bloco | 8 KB minimiza transferências no ensaio com M fixo em páginas; não implica resultado igual para memória fixa em bytes |

Para cargas mistas, B+ primária no atributo mais consultado é um compromisso entre igualdade, faixas e junção ordenada. Hash primário favorece igualdade; Heap favorece varredura e manutenção. A escolha de índices auxiliares depende da seletividade, multiplicidade, custo de manutenção e espaço.

**Limitações:** os tamanhos dos registros, estatísticas de catálogo e reserva física foram reproduzidos em cargas diagnósticas complementares (seções 3.4–3.5), não extraídos retroativamente dos arquivos originais da campanha. Não se mediu o pico simultâneo de espaço temporário durante a execução das consultas. A validação por checksum não é igualdade atributo a atributo; o tempo de parede é variável. As recomendações aplicam-se às configurações e à distribuição de dados medidas.

## Referências

1. RAMIREZ, Milton R. *Avaliação 2 — Indexação e Processamento de Consultas*. Construção de Banco de Dados, UFRJ, 2026.2. [Enunciado](../material/Avaliacao_2_v2_Indexacao_e_Processamento_de_Consultas.pdf).
2. SILBERSCHATZ, Abraham; KORTH, Henry F.; SUDARSHAN, S. *Database System Concepts*. 7. ed. McGraw-Hill Education, 2019. Capítulos 12 (armazenamento físico), 13 (estruturas de armazenamento), 14 (indexação) e 15 (processamento de consultas). [Mapa de referências utilizado pelo projeto](../docs/REFERENCIA_LIVRO.md).
3. Repositório do projeto: [documentação de decisões](../docs/decisoes/), [contratos](../docs/INTERFACES.md), [plano de execução](../docs/PLANO_EXECUCAO.md), [configurações](../config/) e [resultados](../results/). Versões identificadas no início deste relatório.
