"""Registry de métodos de acesso — M8/E08 (enunciado §4.2, SKS 14.2/14.4.2)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Mapping

from src.access.bplus import BPlusTree
from src.access.contracts import AccessMethod, Campo, Esquema, SecondaryIndex, StorageContext
from src.access.hash_index import HashIndex
from src.access.hashfile import HashFile
from src.access.heap import HeapFile
from src.access.secondary_bplus import BPlusIndex, RefPrimaria
from src.common.erros import ChaveDuplicadaError, OperacaoNaoSuportada
from src.common.tipos import RID


@dataclass(frozen=True)
class EspecIndice:
    """Índice secundário pedido: campo, tipo ('hash'|'bplus'), unique, clustering."""
    campo: str
    tipo: str
    unique: bool = False
    clustering: bool = False


@dataclass(frozen=True)
class EspecMetodo:
    """Especificação de método de acesso: organização + campo + índices."""
    org: str
    campo: str | None = None
    unique: bool = True
    indices: tuple[EspecIndice, ...] = field(default_factory=tuple)
    nome: str = ""


# Configurações concretas sobre Aluno. Para outra tabela, construir EspecMetodo
# com os campos adequados (p.ex. DRE/numero_turma em Inscricao_Aluno_Turma).
REGISTRY: dict[str, EspecMetodo] = {
    'heap': EspecMetodo('heap', nome='heap'),
    'heap+hash(CPF)': EspecMetodo('heap', indices=(EspecIndice('CPF', 'hash', True),), nome='heap+hash(CPF)'),
    'heap+bplus(cod_curso)': EspecMetodo('heap', indices=(EspecIndice('cod_curso', 'bplus'),), nome='heap+bplus(cod_curso)'),
    'bplus-unique': EspecMetodo('bplus', 'DRE', True, nome='bplus-unique'),
    'bplus-nonunique': EspecMetodo('bplus', 'cod_curso', False, nome='bplus-nonunique'),
    'bplus+clustering': EspecMetodo('bplus', 'DRE', True, (EspecIndice('cod_curso', 'bplus', clustering=True),), 'bplus+clustering'),
    'hash-unique': EspecMetodo('hash', 'DRE', True, nome='hash-unique'),
    'hash-nonunique': EspecMetodo('hash', 'cod_curso', False, nome='hash-nonunique'),
    'hash+clustering': EspecMetodo('hash', 'DRE', True, (EspecIndice('cod_curso', 'bplus', clustering=True),), 'hash+clustering'),
}


class _BPlusComRefs(BPlusTree):
    """Extensão local: permite resolver RefPrimaria sem editar selection.py/M3.

    A chamada ordinária find_ordered(campo, lo, hi, ...) mantém a semântica original.
    Para a referência marcada, examina somente o grupo da chave de organização e
    filtra pela PK lógica. A PK deve ser única na base, inclusive após reorganize.
    """
    def find_ordered(self, campo, lo=None, hi=None, incl_lo=True, incl_hi=True):
        if isinstance(lo, RefPrimaria) or isinstance(hi, RefPrimaria):
            if not isinstance(lo, RefPrimaria) or lo != hi or not incl_lo or not incl_hi or campo != self.campo:
                raise ValueError('referência lógica exige busca pontual no campo de organização')
            it = super().find_ordered(campo, lo.valor, lo.valor, True, True)
            return ((rid, rec) for rid, rec in it if tuple(rec[k] for k in self.esquema.chave) == lo.pk)
        return super().find_ordered(campo, lo, hi, incl_lo, incl_hi)


class _HashPorChave(SecondaryIndex):
    """Hash secundário UNIQUE opcional do M9 sobre B+ primária UNIQUE.

    Guarda a chave estável da organização, não o RID que pode mudar no split.
    Reutiliza HashFile, com todas as páginas na área indice.
    """
    unique = True
    clustering = False
    refs_por_chave = True

    def __init__(self, bm, nome, campo, campo_org, nr_estimado):
        self.nome, self.campo = nome, campo.nome
        esquema = Esquema('entrada_hash_logica', (Campo('chave', campo.tipo),
                                                Campo('ref', campo_org.tipo)), ('chave',))
        self._hf = HashFile(bm, nome, esquema, 'chave', unique=True,
                            nr_estimado=nr_estimado)
        self._hf.area = 'indice'

    def open(self):
        self._hf.open()

    def close(self):
        self._hf.close()

    def insert(self, chave, ref):
        self._hf.insert({'chave': chave, 'ref': ref})

    def delete(self, chave, ref):
        rid = self._hf.find('chave', chave)
        try:
            if rid is None or self._hf.read(rid)['ref'] != ref:
                raise KeyError((chave, ref))
            self._hf.delete(rid)
        finally:
            self._hf.reset()

    def search_eq(self, chave):
        for _, rec in self._hf.find_all('chave', '=', chave):
            yield rec['ref']

    def search_range(self, lo=None, hi=None, incl_lo=True, incl_hi=True):
        raise OperacaoNaoSuportada('índice hash não suporta faixa')

    def altura(self):
        return 1

    def num_blocks(self):
        return self._hf.num_blocks()

    def estatisticas(self):
        return self._hf.estatisticas()


class MetodoAcesso(AccessMethod):
    """Extensão local: ocupação agregada, sem contaminar br da relação."""
    def ocupacao(self):
        resultado = dict(self.tabela.ocupacao())
        extra = sum(idx.num_blocks() for idx in self.indices.values())
        resultado['indice'] += extra
        resultado['total'] += extra
        return resultado

    def indexar(self, rid, rec):
        indexar(self, rid, rec)

    def atualizar_catalogo(self, ctx):
        """Estatísticas exatas pós-carga; fora da medição de consultas."""
        tabela = self.tabela
        distintos = {c.nome: set() for c in tabela.esquema.campos}
        nr, bytes_total = 0, 0
        for _, rec in tabela.scan():
            nr += 1
            bytes_total += len(tabela.codec.encode(rec))
            for campo, valores in distintos.items():
                v = rec[campo]
                if v is not None:
                    valores.add(tuple(v) if isinstance(v, list) else v)
        info = ctx.catalog.tabela(tabela.esquema.nome)
        stats_hash = tabela.estatisticas() if tabela.tipo_org == 'hash' else {}
        if stats_hash:
            info.params.update(stats_hash)
        br = tabela.num_blocks()
        ctx.catalog.atualizar_estatisticas(tabela.esquema.nome, nr, br,
            {c: len(v) for c, v in distintos.items()}, nr / br if br else 0,
            bytes_total / nr if nr else 0)
        if tabela.tipo_org != 'heap':
            i = info.indice(tabela.campo)
            if tabela.tipo_org == 'hash':
                i.params.update(stats_hash)
            ctx.catalog.atualizar_indice(tabela.esquema.nome, tabela.campo,
                tabela.altura() if tabela.tipo_org == 'bplus' else 1,
                tabela.num_blocks(), tabela.fanout() if tabela.tipo_org == 'bplus' else 0)
        for campo, idx in self.indices.items():
            i = info.indice(campo)
            if isinstance(idx, (HashIndex, _HashPorChave)):
                i.params.update(idx.estatisticas())
            ctx.catalog.atualizar_indice(tabela.esquema.nome, campo, idx.altura(), idx.num_blocks(),
                idx.fanout() if isinstance(idx, BPlusIndex) else 0)

    def descartar(self, ctx):
        """Remove os arquivos desta configuração após falha de carga (não é recuperação ACID)."""
        nomes = [self.tabela.nome]
        for idx in self.indices.values():
            nomes.append(idx.nome)
            if isinstance(idx, BPlusIndex):
                nomes.append(idx.nome + '__refs')
        self.close()
        for nome in nomes:
            if ctx.bm.exists(nome):
                ctx.bm.delete(nome)
        try:
            info = ctx.catalog.tabela(self.esquema.nome)
        except KeyError:
            return
        if info.params.get('arquivo') == self.tabela.nome:
            ctx.catalog.remover_tabela(self.esquema.nome)

    def close(self):
        for idx in self.indices.values():
            idx.close()
        self.tabela.close()


def _validar(esquema, espec):
    if espec.org not in ('heap', 'bplus', 'hash'):
        raise ValueError(f'organização desconhecida: {espec.org}')
    if espec.org == 'heap':
        if espec.campo is not None:
            raise ValueError('Heap não tem campo de organização')
    else:
        if espec.campo is None:
            raise ValueError('campo de organização obrigatório')
        campo = esquema.campo(espec.campo)
        if campo.base == 'list' or (espec.org == 'bplus' and campo.nulo):
            raise ValueError('campo de organização inválido')
    vistos = set()
    for i in espec.indices:
        c = esquema.campo(i.campo)
        if c.base == 'list' or i.campo in vistos or i.campo == espec.campo:
            raise ValueError(f'campo secundário inválido/repetido: {i.campo}')
        vistos.add(i.campo)
        if espec.org == 'heap':
            valido = not i.clustering and (i.tipo == 'bplus' or (i.tipo == 'hash' and i.unique))
        else:
            # M9 opcional: B+ sem clustering e hash UNIQUE sobre B+ UNIQUE.
            valido = (i.tipo == 'bplus' and not i.unique) or (
                espec.org == 'bplus' and espec.unique and i.tipo == 'hash'
                and i.unique and not i.clustering)
        if not valido:
            raise ValueError('combinação de índices fora do enunciado §4.2')
    if espec.org == 'bplus' and not espec.unique and espec.indices and not esquema.chave:
        raise ValueError('B+ NOT UNIQUE com secundário exige PK lógica no esquema')


def montar(ctx: StorageContext, esquema: Esquema, espec: EspecMetodo, *,
           nr_estimado: int | None = None, nome_arquivo: str | None = None) -> AccessMethod:
    """Cria ou abre a organização e índices, com nomes distintos por configuração."""
    _validar(esquema, espec)
    bm = ctx.bm
    nr = ctx.cfg.volumes.get(esquema.nome, 0) if nr_estimado is None else nr_estimado
    if nr < 0:
        raise ValueError('nr_estimado negativo')
    ident = hashlib.sha256(repr((espec.org, espec.campo, espec.unique, espec.indices)).encode()).hexdigest()[:12]
    nome = nome_arquivo or f'{esquema.nome}__{ident}'
    if espec.org == 'heap':
        tabela = HeapFile(bm, nome, esquema)
    elif espec.org == 'bplus':
        cls = _BPlusComRefs if not espec.unique and espec.indices else BPlusTree
        tabela = cls(bm, nome, esquema, espec.campo, unique=espec.unique)
    else:
        tabela = HashFile(bm, nome, esquema, espec.campo, unique=espec.unique, nr_estimado=nr)
    novos = [nome] + [f'{nome}__idx_{i.campo}' for i in espec.indices]
    # Não abrir uma configuração incompleta nem criar um índice vazio sobre tabela preexistente.
    existentes = [bm.exists(n) for n in novos]
    if any(existentes) and not all(existentes):
        raise ValueError('configuração física incompleta')
    indices = {}
    try:
        tabela.open()
        for i, n in zip(espec.indices, novos[1:]):
            c = esquema.campo(i.campo)
            if i.tipo == 'hash':
                idx = (_HashPorChave(bm, n, c, esquema.campo(espec.campo), nr)
                       if espec.org == 'bplus' else HashIndex(bm, n, c, nr_estimado=nr))
            else:
                idx = BPlusIndex(bm, n, c, unique=i.unique, clustering=i.clustering,
                                 refs_por_chave=espec.org == 'bplus')
            idx.open()
            indices[i.campo] = idx
        am = MetodoAcesso(tabela, indices, espec.nome or f'{espec.org}({espec.campo})')
        # Catálogo é por tabela lógica: registra a configuração ativa.
        params = {'arquivo': nome, 'unique': espec.unique}
        try:
            anterior = ctx.catalog.tabela(esquema.nome)
        except KeyError:
            anterior = None
        if anterior is None or anterior.params.get('arquivo') != nome:
            ctx.catalog.registrar_tabela(esquema, espec.org, params, espec.campo)
            if espec.org != 'heap':
                ctx.catalog.registrar_indice(esquema.nome, nome, espec.campo, espec.org, espec.unique,
                                             clustering=espec.org == 'bplus', primario=True)
            for i in espec.indices:
                ctx.catalog.registrar_indice(esquema.nome, indices[i.campo].nome, i.campo, i.tipo,
                                             i.unique, i.clustering, params={'refs_por_chave': indices[i.campo].refs_por_chave})
            if all(existentes):
                am.atualizar_catalogo(ctx)
        return am
    except Exception:
        for idx in indices.values():
            idx.close()
        tabela.close()
        if not any(existentes):
            for n in novos + [n + '__refs' for n in novos[1:]]:
                if bm.exists(n):
                    bm.delete(n)
        raise


def _ref(tabela, idx, rid, rec):
    if not idx.refs_por_chave:
        return rid
    if tabela.unique:
        return rec[tabela.campo]
    return RefPrimaria(rec[tabela.campo], tuple(rec[k] for k in tabela.esquema.chave))


def indexar(am: AccessMethod, rid: RID, rec: Mapping[str, Any]) -> None:
    """Indexa registro já armazenado (também usado após bulk load)."""
    feitos = []
    try:
        for campo, idx in am.indices.items():
            chave = rec[campo]
            if chave is None:
                continue
            ref = _ref(am.tabela, idx, rid, rec)
            idx.insert(chave, ref)
            feitos.append((idx, chave, ref))
    except Exception:
        for idx, chave, ref in reversed(feitos):
            idx.delete(chave, ref)
        raise


def inserir(am: AccessMethod, rec: Mapping[str, Any]) -> RID:
    """Insere na organização e nos índices; desfaz falha lógica de indexação."""
    tabela = am.tabela
    # Preflight UNIQUE antes de mudar RIDs/estrutura; nulos não participam.
    for campo, idx in am.indices.items():
        if idx.unique and rec[campo] is not None:
            refs = idx.search_eq(rec[campo])
            try:
                if next(refs, None) is not None:
                    raise ChaveDuplicadaError(f'{campo}={rec[campo]!r}')
            finally:
                if hasattr(refs, 'close'):
                    refs.close()
    if isinstance(tabela, _BPlusComRefs):
        ref = RefPrimaria(rec[tabela.campo], tuple(rec[k] for k in tabela.esquema.chave))
        it = tabela.find_ordered(tabela.campo, ref, ref)
        try:
            if next(it, None) is not None:
                raise ChaveDuplicadaError(f'PK repetida no grupo {ref!r}')
        finally:
            it.close()
    rid = tabela.insert(rec)
    try:
        indexar(am, rid, tabela.read(rid))
    except Exception:
        tabela.delete(rid)
        raise
    return rid


def remover(am: AccessMethod, rid: RID) -> None:
    """Remove as referências antes de remover o registro; desfaz falha lógica."""
    rec = am.tabela.read(rid)
    feitos = []
    try:
        for campo, idx in am.indices.items():
            if rec[campo] is None:
                continue
            ref = _ref(am.tabela, idx, rid, rec)
            idx.delete(rec[campo], ref)
            feitos.append((idx, rec[campo], ref))
        am.tabela.delete(rid)
    except Exception:
        for idx, chave, ref in reversed(feitos):
            idx.insert(chave, ref)
        raise
