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

> **Versão final — 30/11/2026.** Resultados da campanha completa (580 pontos, todos validados contra o SQLite) após as correções da revisão cruzada (E15). Integrantes conforme [PROGRESS.md](../PROGRESS.md).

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

O clustering adotado é uma aproximação operacional: listas de RIDs são ordenadas por bloco e slot; sobre B+ primária, as referências são ordenadas logicamente, sem garantia de ordem física dos endereços. Isso não equivale a reorganizar a tabela pelo campo secundário. A comparação deverá medir se a localidade efetivamente melhora o acesso. As alternativas de duplicar chaves nas folhas ou armazenar toda a lista em RAM foram rejeitadas por incompatibilidade com a representação exigida e com a contabilidade de blocos.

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

Para CR, o gerador utiliza postos de uma normal truncada, com precisão adaptada ao volume. Os limiares x1 e x50 são definidos para que os predicados CR > x1 e CR < x50 selecionem, respectivamente, cerca de 1% e 50% da relação (arredondamento à cardinalidade inteira). A distribuição de professores controla a multiplicidade do equijoin não único; orientadores nulos não participam da igualdade SQL. Essas propriedades são metas e características do gerador; as seletividades efetivas da campanha serão reportadas dos CSVs.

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

Para o relatório final, a média de tamanho codificado deve ser obtida por organização e perfil com o catálogo pós-carga ou exportação de estatísticas. Definem-se nr como cardinalidade, br como número de blocos relevantes da relação, V(R,A) como cardinalidade de valores distintos e fr observado como nr/br, indicando explicitamente qual definição de br foi utilizada. O runner atual usa `num_blocks()` no modelo; para B+ esse valor pode incluir nós internos, embora o scan percorra folhas. A comparação deve distinguir esse parâmetro analítico da capacidade física efetiva de dados.

**Pendente de M12:** tabela de tamanho médio medido, fr, br, altura e fan-out por método, número de buckets e cadeia de overflow quando aplicáveis. O formato atual dos CSVs não exporta todos esses valores do catálogo; se necessário, gerar uma tabela complementar a partir da carga, com perfil, configuração e commit identificados. Não preencher esses campos por estimativa não rotulada.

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

As relações Curso–Disciplina, Curso–Aluno e Aluno–Inscricao representam os três regimes de tamanho previstos. A classificação de uma relação como menor deve ser verificada em blocos, em relação à memória de trabalho efetiva, e não apenas pela cardinalidade. O plano de referência usa BNL, SMJ e partition-hash join em todos os casos configurados, além de INL quando existe acesso no campo da interna. A escolha automática da externa do BNL usa o número de blocos; no INL, a interna é escolhida pela disponibilidade do método de acesso.

### 4.2. Protocolo de medição

O runner seleciona os parâmetros de cada ponto, constrói ou recupera a base correspondente ao cache da execução, configura a política e realiza uma execução não registrada para estabilizar o estado e validar a saída. Em cada repetição de consulta, executa `drop_all()` e `reset_stats()`, mede a primitiva até consumir o iterador e coleta a contagem física. Essa preparação esvazia o buffer, mas não reinicializa a posição do braço simulado; por isso o aquecimento também é relevante para a reprodutibilidade dos seeks.

A política-base é LRU, com MRU nos ensaios BNL indicados nos YAMLs. Os perfis de junção usam valores configurados de M de 10, 32 e 128 páginas, respectivamente. Quando necessário, a repartição do buffer é ajustada por override; o ensaio de políticas reduz a área de dados no perfil de teste para tornar a substituição observável.

As consultas são repetidas pelo menos três vezes, com limite padrão de sete, e o critério de parada é CV de tempo e de transferências inferior a 5%. Para observações x1,…,xk, o runner usa o coeficiente de variação populacional:

$$
CV(x)=\frac{\sqrt{k^{-1}\sum_{i=1}^k(x_i-\bar x)^2}}{\bar x}.
$$

Se o limite de repetições for atingido sem convergência, o resultado deve ser sinalizado, e não apresentado como se tivesse satisfeito o critério. Manutenção é uma exceção no runner atual: há uma medição por ponto, com remoção aproximada de 5% e reinserção das mesmas tuplas; o conteúdo final é preservado. A entrega deve explicitar essa diferença frente ao protocolo sugerido de repetição.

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

A ocupação exige uma ressalva de escopo: a versão atual das interfaces usa contagem de blocos ativos (excluindo livres e cabeçalho), e o runner registra a ocupação fornecida pelas organizações. A exigência do enunciado abrange também extents reservados e toda estrutura auxiliar. A entrega final deverá incluir a ocupação física reservada por arquivo (incluindo cabeçalho, blocos livres e reserva de extents), separadamente da ocupação ativa, usando os metadados do FileManager/BufferManager sem leitura física direta pelas camadas superiores. Não é correto chamar o total atual do CSV de espaço integral reservado sem essa conferência.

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

A execução final deverá partir de uma versão identificável da branch integrada. A sequência prevista, na raiz do repositório, é:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m src.bench.runner --perfil completo --exp todos
```

A campanha completa depende do merge do M8 e da validação de integração. Caso o perfil completo seja impraticável, o plano E17 admite o perfil medio com justificativa registrada. A geração dos gráficos e da síntese em `results/RESUMO.md` cabe ao M12; a forma final de invocação deve ser documentada após a implementação de plots.py.

Para cada figura e tabela do relatório final, registrar arquivo CSV, recorte por perfil/algoritmo/configuração, unidade, agregação das repetições e versão do código. Confirmar `ok_sqlite` verdadeiro para os pontos comparados e examinar divergências antes de emitir recomendações. A validação do código no CI é necessária, mas não substitui a campanha experimental.

## 5. Resultados

Perfil **completo** (Aluno = Detalhes = 20 000, Inscrição = 100 000, Turma = 8 000, Disciplina = 2 000, Curso = 50),
regenerado em 30/11/2026 depois das correções da revisão cruzada (E15). Fonte de todos os números: `results/completo/*.csv`
(um CSV por experimento + `*_ocupacao.csv`); síntese em [`results/RESUMO.md`](../results/RESUMO.md); figuras em
[`results/completo/plots/`](../results/completo/plots/). **Os 580 pontos medidos foram validados contra o SQLite** (contagem +
checksum, coluna `ok_sqlite`). "T" = transferências de bloco (leituras + gravações); "est." = `cost_model.py` (M6) com os
parâmetros reais do catálogo. Buffer frio no início de cada medida (cold start); transferências, seeks e hit rate são
determinísticos entre repetições.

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
mede menos que br/2 só porque o DRE buscado está no começo do arquivo (o modelo usa o caso médio).

### 5.2. Seleção por faixa — 1% e 50% (`sel_faixa.csv`, figura `sel_faixa_medido_estimado.png`)

| Caminho | CR, 1% | est. | CR, 50% | est. |
|---|---:|---:|---:|---:|
| A1 — linear (Heap) | 1 022 | 1 022 | 1 022 | 1 022 |
| A5 — B+ primária sobre CR | 16 | 17 | 678 | 685 |
| A6 — Heap + B+ secundária sobre CR | 202 | 202 | 10 047 | 10 002 |

- Com B+ **primária** no campo da faixa (A5), o custo é o caminho até a folha mais as folhas da faixa: 16 blocos a 1% e 678 a 50%.
- O índice **secundário** (A6) custa 1 bloco por registro selecionado (livro: hi + n). Bom a 1% (202 contra 1 022 da varredura),
  **péssimo a 50%** (10 047, ~10× a varredura linear). Acima de ~10% de seletividade a varredura linear vence o secundário.
- Antes da E15 o A6 sobre CR media o **dobro** (402 e 20 047): o índice gastava uma página de referências por chave. Com a referência
  única embutida na folha, o medido passou a coincidir com o estimado (seção 2.5).
- Sobre DRE (a ordem física do Heap coincide com a do campo) o A6 mede **menos** que o estimado (92 a 1% e 4 150 a 50%): registros
  vizinhos caem no mesmo bloco e o buffer acerta; o modelo do livro supõe o pior caso (um bloco por registro).

### 5.3. Junções (`join_natural.csv`, `join_unique.csv`, `join_nonunique.csv`; figuras `*_juncao.png` e `*_medido_estimado.png`)

M = 128 páginas de trabalho. Casos do enunciado: (a) sem índice; (b) índice/organização ordenada em uma das relações;
(c) as duas ordenadas pela chave; (d)/(e) com índices secundários.

**Grande ⋈ grande — Aluno (20 000) ⋈ Inscrição (100 000) por DRE**

| Caso | BNL (T / est.) | SMJ (T / est.) | Hash join (T / est.) |
|---|---:|---:|---:|
| a — Heap ⋈ Heap | **6 847** / 6 847 | 8 995 / 8 685 | 14 717 / 5 235 |
| b — B+(DRE) ⋈ Heap | 8 527 / 8 563 | **5 004** / 4 883 | 13 172 / 6 093 |
| c — B+(DRE) ⋈ B+(DRE, NU) | 14 157 / 14 225 | **2 439** / 2 453 | 13 594 / 7 395 |

**INL (Inscrição externa, sonda em Aluno por DRE)**

| Caso | T medido | est. (pior caso nr·(hi+1)) |
|---|---:|---:|
| b — sonda em B+ primária (DRE) | 100 721 | 300 715 |
| c — Inscrição em B+(DRE) + sonda em B+(DRE) | **2 445** | 301 145 |
| e — sonda em hash secundário (DRE) | 137 446 | 200 715 |

**Pequena ⋈ grande — Curso (50) ⋈ Aluno (20 000) por código do curso**

| Caso | BNL | SMJ | Hash join | INL (Aluno externa) |
|---|---:|---:|---:|---:|
| a — Heap ⋈ Heap | **1 025** / 1 025 | 5 306 / 5 119 | 3 869 / 3 107 | 1 026 / 41 022 (hash) |
| c — B+ ⋈ B+ | 1 359 / 1 370 | 1 359 / 1 370 | 4 653 / 4 154 | 1 360 / 41 365 |

Leitura dos resultados:
- **BNL** bate com o livro em todos os casos (diferença < 1%): com M = 128 a menor relação cabe em M − 2 páginas e cada relação é lida
  uma vez. É o melhor algoritmo quando a menor relação cabe na memória (Curso ⋈ Aluno: 1 025 ≈ br + bs) e no caso a grande ⋈ grande.
- **SMJ**, depois da correção da E15, fica a ≤ 4% do estimado em todos os casos (antes: até 36×). Quando as duas entradas já estão
  ordenadas (caso c) não ordena nada e custa br + bs: **2 439**, o menor custo de todos para grande ⋈ grande.
- **Hash join** mede de 1,2× a 2,8× o modelo. Duas causas, documentadas pelo M10: (i) o executor sempre particiona, mesmo quando a
  relação de construção caberia inteira em memória (o modelo usa br + bs nesse caso); (ii) o teste "a partição cabe?" usa o **maior**
  registro do bloco × nº de registros, o que provoca reparticionamento desnecessário. A correção dos resultados não é afetada; o custo
  é uma limitação conhecida do executor (seção 5.6).
- **INL** mede muito menos que a fórmula de pior caso do livro, porque os níveis superiores do índice ficam no buffer (hit rate
  0,71–0,76). Com a externa ordenada pela mesma chave (caso c), sondas consecutivas caem na mesma folha: 2 445 transferências contra
  100 721 do caso b.

Junções NOT UNIQUE (Turma ⋈ Aluno por professor, `join_nonunique.csv`): BNL 2 825 / 2 838, SMJ 6 257 / 7 650,
hash 5 481 / 4 634, INL 82 987 / 88 050. Junção por chave candidata (Aluno ⋈ Detalhes por CPF, `join_unique.csv`):
BNL 8 514 / 8 550, SMJ 9 240 / 10 050, hash 7 740 / 6 074, INL 29 776 / 40 702.

### 5.4. Políticas de buffer (`politicas_buffer.csv`, figuras `politicas_buffer_hit_rate.png` e `politicas_buffer_juncao.png`)

| Operação | LRU | MRU | FIFO | CLOCK |
|---|---:|---:|---:|---:|
| BNL Aluno ⋈ Inscrição (Heap) | 6 847 | 6 847 | 6 847 | 6 847 |
| INL Inscrição ⋈ B+(DRE) | 100 721 | **97 464** | 100 721 | 100 721 |
| A6 sobre CR, 50% | 10 048 | **9 545** | 10 048 | 10 048 |

O BNL não depende da política: com a menor relação nas M − 2 páginas de trabalho, a interna é lida uma única vez, em sequência.
Nos acessos repetidos (sondas do INL; o A6, que revisita blocos do Heap fora de ordem) o **MRU** é o melhor (−3% e −5%), como prevê o
livro (13.5.2) para varreduras maiores que o buffer; LRU, FIFO e CLOCK se comportam igual nesses padrões.

### 5.5. Tamanho de bloco e manutenção (`block_size.csv`, `manutencao.csv`)

| Bloco | A1 linear (Aluno) | BNL Aluno ⋈ Inscrição, M = 10 |
|---|---:|---:|
| 2 KB | 2 075 | 366 638 / est. 372 854 |
| 4 KB | 1 022 | 86 732 / est. 92 695 |
| 8 KB | 507 | 19 232 / est. 23 170 |

Dobrar o bloco divide a varredura por ~2 e o BNL com pouca memória por ~4 (br·bs/(M−2) cai com o quadrado do nº de blocos).

Manutenção (remove 5% e reinsere os mesmos registros de Aluno): Heap 3 980, B+ 4 007 e Hash 4 000 transferências; Heap com dois
índices secundários (hash(CPF) + B+(CR)) 9 428 — **os dois índices mais que dobram o custo de escrita**. Ocupação de cada estrutura
em `*_ocupacao.csv` e `manutencao_ocupacao.png`.

### 5.6. Diferenças medido × estimado que permanecem

| Divergência | Causa | Onde |
|---|---|---|
| Hash join 1,2–2,8× o modelo | particiona mesmo quando cabe em memória; teste "cabe?" conservador (maior registro) | `join_hash.py`; `docs/decisoes/M10.md` |
| INL bem abaixo do modelo | o livro usa pior caso com buffer frio por sonda; o buffer mantém a raiz e os níveis superiores | 5.3 |
| A6 sobre DRE abaixo do modelo | ordem física do Heap coincide com o campo (acertos no buffer) | 5.2 |
| A1 "parando na chave" abaixo de br/2 | o valor buscado está no início do arquivo | 5.1 |

## 6. Conclusão e recomendações

A bancada mede blocos transferidos de forma determinística e reproduz o modelo de custo do livro dentro de poucos por cento para
varredura, A2/A5/A6, BNL e SMJ; as diferenças restantes (hash join, INL) estão explicadas. A revisão cruzada (E15) mostrou que validar
resultados contra o SQLite não basta: os piores desvios de custo (Heap quadrático, rascunho com I/O, SMJ com temporários por grupo,
índice com uma página por chave) davam **resultados corretos** e só apareceram ao comparar medido × estimado.

**Recomendações (com base nos números da seção 5):**

| Carga | Recomendação | Evidência |
|---|---|---|
| Seleção pontual por chave | **Hash primário** no campo (1 bloco); se a organização tiver de ser outra, hash secundário (2) ou B+ (3) | 5.1 |
| Faixa, 1% | **B+ primária** no campo da faixa (16); B+ secundária aceitável (202 × 1 022 da varredura) | 5.2 |
| Faixa, 50% | **B+ primária** (678); **não** usar índice secundário — a varredura linear (1 022) é ~10× melhor que o A6 (10 047) | 5.2 |
| Organização primária em geral | B+ sobre o campo mais usado em faixas e junções (atende igualdade, faixa e SMJ sem ordenar); Hash só se a carga for só de igualdade | 5.1–5.3 |
| Índices secundários | só para consultas muito seletivas; dois índices mais que dobram o custo de inserção/remoção | 5.2, 5.5 |
| Junção em que a menor relação cabe em M − 2 | **BNL** (lê cada relação uma vez) | 5.3 |
| Junção grande ⋈ grande com as entradas já ordenadas (caso c) | **SMJ** (br + bs, sem ordenar) | 5.3 |
| Junção com índice na interna e externa ordenada pela chave | **INL** (2 445 no caso c) | 5.3 |
| Junção grande ⋈ grande sem ordem (caso a) | BNL se a menor couber; senão SMJ (o hash join desta bancada paga o particionamento conservador) | 5.3, 5.6 |
| Política de buffer | **MRU** para sondas repetidas e varreduras maiores que o buffer; nas demais cargas a política é indiferente | 5.4 |
| Tamanho de bloco | 8 KB para varreduras e junções com pouca memória (BNL 4,5× menor que com 4 KB) | 5.5 |

## Referências

1. RAMIREZ, Milton R. *Avaliação 2 — Indexação e Processamento de Consultas*. Construção de Banco de Dados, UFRJ, 2026.2. [Enunciado](../material/Avaliacao_2_v2_Indexacao_e_Processamento_de_Consultas.pdf).
2. SILBERSCHATZ, Abraham; KORTH, Henry F.; SUDARSHAN, S. *Database System Concepts*. 7. ed. McGraw-Hill Education, 2019. Capítulos 12 (armazenamento físico), 13 (estruturas de armazenamento), 14 (indexação) e 15 (processamento de consultas). [Mapa de referências utilizado pelo projeto](../docs/REFERENCIA_LIVRO.md).
3. Repositório do projeto: [documentação de decisões](../docs/decisoes/), [contratos](../docs/INTERFACES.md), [plano de execução](../docs/PLANO_EXECUCAO.md), [configurações](../config/) e [resultados](../results/). Versões identificadas no início deste relatório.
