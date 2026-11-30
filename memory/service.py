"""Fachada MemoryService: escritura, lectura por capas, inyección incremental (m05, m09, m15, m16)."""
from __future__ import annotations

import dataclasses
import logging
import re
import time
from datetime import datetime

from .config import (MAX_CANDIDATES, MAX_EPISODES, MIN_REL, MIN_REL_EPISODE, RETRACTED_PREFIX,
                     THREAD_BUDGET, THREAD_SUBJECT, est_tokens, is_retraction, norm)
from .episodes import clean_episode
from .extractor import validate_facts
from .models import Checkpoint, Fact, MemoryRecord, RecallResult, WriteEvent
from .packer import PackItem, episode_line, fact_line, pack, thread_line
from .relevance import coverage_scores, tokens
from .scoring import is_archived, recency, score, strength
from .store import Store
from .thread import RECIPE_PREFIX, checkpoint_to_facts

log = logging.getLogger('agent_memory')
_EPOCH = datetime(1970, 1, 1)
TOPIC_MATCH = 0.5      # cobertura mínima para atar una decisión sin tema a un tema existente
THREAD_REL_BOOST = 100.0   # una decisión del hilo relevante a la consulta sube por encima de los pendientes (m21)
ANTES_RE = re.compile(r'\bantes:?\s+([^)\];,]+)', re.IGNORECASE)   # «90% (antes 80%)» -> «80%»
MAX_ANTES_WORDS = 6
MIN_PENDING_CHARS = 12     # un pendiente más corto no se absorbe en otro («tests», «commit»)


def parse_key(key) -> int | None:
    """'m12', 'M12' o '12' -> 12. Los episodios ('e3') no se pueden olvidar por clave."""
    k = str(key).strip().lower()
    if k.startswith('m'):
        k = k[1:]
    return int(k) if k.isdigit() else None


def _index_text(rec: MemoryRecord) -> str:
    return f'{rec.content} {rec.attribute.replace("_", " ")} {rec.keywords}'


class MemoryService:
    def __init__(self, db_path=':memory:', llm=None, extractor=None):
        self.store = Store(db_path)
        self._llm = llm
        self._extractor = extractor
        self._migrate()

    # --- migraciones de datos guardados por versiones anteriores ------------------------
    def _migrate(self) -> None:
        """v2.1: decisiones del hilo con tema «regla…» pasan a reglas ancladas (subject 'proyecto')."""
        if self.store.meta_get('migration_rules_v1'):
            return
        from .thread import rule_fact
        for rec in self.store.all():
            if (rec.subject == THREAD_SUBJECT and rec.valid_until is None
                    and rec.attribute.startswith('decision_regla')):
                # la regla ocupa toda la historia de la decisión: el registro viejo queda cerrado desde su inicio
                self.store.close(rec.id, rec.valid_from)
                self.store.add(rule_fact(rec.value), rec.valid_from, f'migracion:{rec.id}')
        self.store.meta_set('migration_rules_v1', '1')

    # --- extractor perezoso (el modo host no necesita API) ---------------------------
    @property
    def extractor(self):
        if self._extractor is None:
            from .extractor import Extractor
            if self._llm is None:
                from .llm import LLM
                self._llm = LLM()
            self._extractor = Extractor(self._llm)
        return self._extractor

    # ======================= ESCRITURA ==========================================
    def _match_multi(self, real: list[MemoryRecord], value: str) -> list[MemoryRecord]:
        exact = [m for m in real if norm(m.value) == norm(value)]
        if exact:
            return exact
        v = norm(value)
        if not v:
            return []
        contains = [m for m in real if v in norm(m.value) or norm(m.value) in v]
        return contains if len(contains) == 1 else []

    def _apply(self, facts: list[Fact], t: datetime, source: str) -> list[WriteEvent]:
        events: list[WriteEvent] = []
        for f in facts:
            slot = self.store.active_in_slot(f.subject, f.attribute)
            real = [m for m in slot if not is_retraction(m.value)]
            same = [m for m in real if norm(m.value) == norm(f.value)]
            src = f'{source}:{f.evidence}'[:300] if f.evidence else source
            if f.action == 'retract':
                single = bool(real) and real[0].cardinality == 'single'
                targets = real if single else self._match_multi(real, f.value)
                if not targets:
                    events.append(WriteEvent('DROPPED', None, 'retract_sin_registro'))
                    continue
                for m in targets:
                    self.store.close(m.id, t)
                if f.subject == THREAD_SUBJECT:
                    events += [WriteEvent('RETRACT', m.id, f.evidence) for m in targets]
                    continue
                marker = dataclasses.replace(
                    f, action='set', cardinality=targets[0].cardinality,
                    value=f'{RETRACTED_PREFIX} {targets[0].value}',
                    importance=max([f.importance] + [m.importance for m in targets]))
                marker_id = self.store.add(marker, t, src)
                events += [WriteEvent('RETRACT', m.id, f'{f.evidence} | marca={marker_id}') for m in targets]
            elif same:
                self.store.touch(same[0].id, t)
                events.append(WriteEvent('REINFORCE', same[0].id, f.evidence))
            elif f.cardinality == 'single':
                for m in slot:
                    self.store.close(m.id, t)
                new_id = self.store.add(f, t, src)
                events.append(WriteEvent('REPLACE' if slot else 'ADD', new_id, f.evidence))
            elif f.subject == THREAD_SUBJECT and f.attribute == 'pendiente':
                # un pendiente más completo reemplaza al que contiene; uno ya incluido refuerza al existente (m21)
                v = norm(f.value)
                wider = [m for m in real if v in norm(m.value)]
                if wider:
                    self.store.touch(wider[0].id, t)
                    events.append(WriteEvent('REINFORCE', wider[0].id, f.evidence))
                    continue
                narrower = [m for m in real if len(norm(m.value)) >= MIN_PENDING_CHARS and norm(m.value) in v]
                for m in narrower:
                    self.store.close(m.id, t)
                new_id = self.store.add(f, t, src)
                events.append(WriteEvent('REPLACE' if narrower else 'ADD', new_id, f.evidence))
            else:
                for m in slot:
                    if is_retraction(m.value) and norm(m.value) == norm(f'{RETRACTED_PREFIX} {f.value}'):
                        self.store.close(m.id, t)
                new_id = self.store.add(f, t, src)
                events.append(WriteEvent('ADD', new_id, f.evidence))
        if any(f.subject == THREAD_SUBJECT for f in facts):
            self.store.meta_set('turns_since_checkpoint', '0')
        self._warn_out_of_order(t)
        return events

    def _warn_out_of_order(self, t: datetime) -> None:
        last = self.store.meta_get('last_write')
        if last and datetime.fromisoformat(last) > t:
            log.warning('sesión con fecha %s anterior a la última escritura %s', t, last)
        else:
            self.store.meta_set('last_write', t.replace(microsecond=0).isoformat())

    def remember(self, messages, session_time) -> list[WriteEvent]:
        """Modo api: el extractor LLM convierte mensajes en hechos e hilo."""
        if not messages:
            return []
        from .llm import LLMError
        try:
            facts, dropped = self.extractor.extract(messages, self.store.active_slots(), session_time)
        except LLMError as e:
            return [WriteEvent('DROPPED', None, 'fallo_llm: ' + str(e))]
        return [WriteEvent('DROPPED', None, m) for m in dropped] + self._apply(facts, session_time, 'api')

    def remember_facts(self, raw_facts: list[dict], session_time, session_id: str = '') -> list[WriteEvent]:
        """Modo host: el agente anfitrión envía hechos; se validan igual."""
        eps = self.store.session_episodes(session_id, 20, role='user') if session_id else []
        user_texts = [e.content for e in eps] or None
        facts, dropped = validate_facts(raw_facts, user_texts)
        source = 'host' if user_texts is not None else 'host:sin_verificar'
        return [WriteEvent('DROPPED', None, m) for m in dropped] + self._apply(facts, session_time, source)

    def checkpoint(self, cp: Checkpoint, session_time, session_id: str = '') -> list[WriteEvent]:
        facts = checkpoint_to_facts(cp)
        if not facts:
            return []
        facts = [self._attach_topic(f, session_time) for f in facts]
        return self._apply(facts, session_time, f'host:checkpoint:{session_id}')

    def _attach_topic(self, f: Fact, t: datetime) -> Fact:
        """Una decisión sin tema que se parece a una decisión con tema vigente la reemplaza.
        Una decisión de tema nuevo que dice «antes X» reemplaza a la única decisión vigente que contiene X."""
        if f.subject != THREAD_SUBJECT or not f.attribute.startswith('decision'):
            return f
        topics = [r for r in self.store.valid_at(t)
                  if r.subject == THREAD_SUBJECT and r.attribute.startswith('decision_')]
        if not topics:
            return f
        if f.attribute != 'decision':
            return self._attach_by_antes(f, topics)
        words = set(tokens(f.value))
        # 1) la decisión nombra el tema («cambiar el almacenamiento a SQLite»): el tema más específico gana
        named = [(len(tt), r.id, r) for r in topics
                 if (tt := set(tokens(r.attribute[len('decision_'):].replace('_', ' ')))) and tt <= words]
        if named:
            best = max(named)[2]
        else:
            # 2) si no, parecido de texto con «tema + valor» de las decisiones vigentes
            docs = {r.id: f'{r.attribute[len("decision_"):].replace("_", " ")} {r.value}' for r in topics}
            rel = coverage_scores(f.value, docs)
            best = max(topics, key=lambda r: (rel.get(r.id, 0.0), r.id))
            if rel.get(best.id, 0.0) < TOPIC_MATCH:
                return f
        tema = best.attribute[len('decision_'):].replace('_', ' ')
        return dataclasses.replace(f, attribute=best.attribute, cardinality='single',
                                   content=f'Decisión sobre {tema}: {f.value}')

    @staticmethod
    def _attach_by_antes(f: Fact, topics: list[MemoryRecord]) -> Fact:
        """El agente cambió una decisión pero la guardó con otro tema («umbral alerta: 90% (antes 80%)»)."""
        if any(r.attribute == f.attribute for r in topics):      # su tema ya existe: REPLACE normal
            return f
        m = ANTES_RE.search(f.value)
        old = norm(m.group(1)) if m else ''
        if not old or len(old.split()) > MAX_ANTES_WORDS:
            return f
        hits = [r for r in topics if f' {old} ' in f' {norm(r.value)} ']
        if len(hits) != 1:                                       # ante la duda, mejor un duplicado
            return f
        best = hits[0]
        tema = best.attribute[len('decision_'):].replace('_', ' ')
        return dataclasses.replace(f, attribute=best.attribute, content=f'Decisión sobre {tema}: {f.value}')

    def ingest(self, role, content, at_time, session_id='', agent='') -> int | None:
        if role not in ('user', 'assistant'):
            return None
        text = clean_episode(content)
        if text is None:
            return None
        last = self.store.last_episode(session_id)
        if last is not None and last.role == role and norm(last.content) == norm(text):
            return last.id
        ep_id = self.store.add_episode(session_id, agent, role, text, at_time)
        if role == 'user':
            n = int(self.store.meta_get('turns_since_checkpoint', '0') or 0)
            self.store.meta_set('turns_since_checkpoint', str(n + 1))
        return ep_id

    def forget(self, memory_id: int, at_time) -> WriteEvent:
        rec = self.store.get(memory_id)
        if rec is None:
            return WriteEvent('DROPPED', memory_id, 'no_existe')
        if rec.valid_until is not None:
            return WriteEvent('DROPPED', memory_id, 'ya_cerrado')
        self.store.close(memory_id, at_time)
        return WriteEvent('RETRACT', memory_id, 'olvidado')

    def reset(self) -> None:
        self.store.reset()

    def reset_session(self, session_id: str) -> None:
        self.store.clear_injections(session_id)

    # ======================= LECTURA ============================================
    def _last_replaced(self, subject, attribute):
        rows = self.store.replaced_in_slot(subject, attribute)
        return rows[0] if rows else None

    def _superseded_values(self, at_time: datetime, valid: list[MemoryRecord]) -> set[str]:
        """Valores normalizados que ya se cerraron antes de `at_time` y no siguen vigentes en otro registro."""
        current = {norm(r.value) for r in valid}
        out = set()
        for r in self.store.all():
            v = norm(r.value)
            if (r.valid_until is not None and r.valid_until <= at_time and len(v) >= 3
                    and v not in current and not is_retraction(r.value)):
                out.add(v)
        return out

    def _build(self, query: str, at_time: datetime, show_history: bool, episodes: bool):
        """Arma los PackItem de las tres capas y la información para explain."""
        info: dict[str, dict] = {}
        items: list[PackItem] = []
        valid = self.store.valid_at(at_time)
        valid_ids = {r.id for r in valid}
        live = []
        for rec in valid:
            if is_archived(rec, at_time):
                info[f'm{rec.id}'] = {'decision': 'archived'}
            else:
                live.append(rec)
        thread = [r for r in live if r.subject == THREAD_SUBJECT]
        facts = [r for r in live if r.subject != THREAD_SUBJECT]
        lr = self._last_replaced

        # relevancia del hilo frente a la consulta (m21); sin consulta el orden es el de siempre
        trel = (coverage_scores(query, {r.id: f'{r.attribute.replace("_", " ")} {r.value}' for r in thread})
                if norm(query) else {})
        for rec in thread:
            a = rec.attribute
            rc = recency(rec, at_time)
            r = trel.get(rec.id, 0.0)
            if a == 'objetivo':
                prio = 400.0
            elif a == 'paso_actual':
                prio = 300.0
            elif a.startswith('decision') and r >= MIN_REL:
                prio = 250.0 + THREAD_REL_BOOST * r      # la pregunta es sobre esta decisión
            elif a == 'pendiente':
                prio = 200.0 + rc
            else:
                prio = 100.0 + rc
            key = f'm{rec.id}'
            items.append(PackItem(key, 'HILO', thread_line(rec, at_time, lr, show_history), prio,
                                  memory_id=rec.id))
            info[key] = {'r': r if trel else None, 'score': prio}

        rel = coverage_scores(query, {r.id: _index_text(r) for r in facts})
        starting = not norm(query)        # inicio de sesión: además del hilo y las anclas, las recetas
        cands = [r for r in facts if r.pinned or rel.get(r.id, 0.0) >= MIN_REL
                 or (starting and r.attribute.startswith(RECIPE_PREFIX))]
        cand_ids = {r.id for r in cands}
        for r in facts:
            if r.id not in cand_ids:
                info[f'm{r.id}'] = {'decision': 'filtered_relevance', 'r': rel.get(r.id, 0.0)}
        scored = sorted(((score(rel.get(r.id, 0.0), r, at_time), r) for r in cands), key=lambda x: (-x[0], x[1].id))
        for n, (s, rec) in enumerate(scored):
            key = f'm{rec.id}'
            if n >= MAX_CANDIDATES and not rec.pinned:
                info[key] = {'decision': 'not_in_top', 'r': rel.get(rec.id, 0.0), 'score': s}
                continue
            items.append(PackItem(key, 'HECHOS', fact_line(rec, at_time, lr, show_history), s,
                                  pinned=rec.pinned, memory_id=rec.id))
            info[key] = {'r': rel.get(rec.id, 0.0), 'score': s}

        if episodes and norm(query):
            q = norm(query)
            eps = [e for e in self.store.episodes_until(at_time) if norm(e.content) != q]
            erel = coverage_scores(query, {e.id: e.content for e in eps})
            stale = self._superseded_values(at_time, valid)
            good = []
            for e in eps:
                if erel.get(e.id, 0.0) < MIN_REL_EPISODE:
                    continue
                if stale and any(f' {v} ' in f' {norm(e.content)} ' for v in stale):
                    # el episodio repite un valor ya reemplazado: la historia ya va como «antes:» en HECHOS/HILO
                    info[f'e{e.id}'] = {'decision': 'superseded', 'r': erel[e.id]}
                    continue
                good.append(e)
            good.sort(key=lambda e: (-erel[e.id], -e.created_at.timestamp(), -e.id))
            for n, e in enumerate(good):
                key = f'e{e.id}'
                if n >= MAX_EPISODES:
                    info[key] = {'decision': 'not_in_top', 'r': erel[e.id]}
                    continue
                items.append(PackItem(key, 'EPISODIOS', episode_line(e, at_time), erel[e.id],
                                      sort_time=e.created_at))
                info[key] = {'r': erel[e.id], 'score': erel[e.id]}
        return items, info, valid_ids

    def recall(self, query, token_budget, at_time, reinforce=False, show_history=True,
               session_id: str | None = None, episodes: bool = True, thread: bool = True) -> RecallResult:
        t0 = time.perf_counter()
        items, _, _ = self._build(query or '', at_time, show_history, episodes)
        if not thread:                                   # ablación c3nohilo del benchmark
            items = [i for i in items if i.section != 'HILO']
        skipped = 0
        if session_id is not None:
            known = self.store.injected_keys(session_id)
            fresh = [i for i in items if i.key not in known]
            skipped = len(items) - len(fresh)
            items = fresh
        res = pack(items, token_budget, at_time, section_caps={'HILO': min(THREAD_BUDGET, token_budget)},
                   empty_text=None if session_id is not None else '(sin recuerdos relevantes)')
        if session_id is not None and res.used_keys:
            self.store.mark_injected(session_id, res.used_keys, at_time)
        if reinforce:
            for mid in res.used_ids:
                self.store.touch(mid, at_time)
        res.skipped_known = skipped
        res.latency_ms = (time.perf_counter() - t0) * 1000
        return res

    def explain(self, query, token_budget, at_time) -> list[dict]:
        items, info, valid_ids = self._build(query or '', at_time, True, True)
        res = pack(items, token_budget, at_time, section_caps={'HILO': min(THREAD_BUDGET, token_budget)})
        chosen = set(res.used_keys)
        by_key = {i.key: i for i in items}
        rows = []
        for rec in self.store.all():
            key = f'm{rec.id}'
            meta = info.get(key, {})
            if rec.id not in valid_ids:
                decision = 'not_valid_at_time'
            elif 'decision' in meta:
                decision = meta['decision']
            else:
                decision = 'selected' if key in chosen else 'dropped_budget'
            line = by_key[key].line if key in by_key else rec.content
            rows.append({
                'key': key, 'id': rec.id, 'capa': 'hilo' if rec.subject == THREAD_SUBJECT else 'hechos',
                'content': rec.content, 'status': rec.status, 'valid_from': rec.valid_from,
                'valid_until': rec.valid_until, 'pinned': rec.pinned, 'importance': rec.importance,
                'r': meta.get('r'), 'recency': recency(rec, at_time), 'strength': strength(rec, at_time),
                'score': meta.get('score'), 'tokens': est_tokens(line) + 1, 'decision': decision})
        for ep in self.store.episodes_until(at_time):
            key = f'e{ep.id}'
            meta = info.get(key, {})
            decision = meta.get('decision') or ('selected' if key in chosen else
                                                'dropped_budget' if key in by_key else 'filtered_relevance')
            rows.append({
                'key': key, 'id': ep.id, 'capa': 'episodios', 'content': ep.content, 'status': ep.role,
                'valid_from': ep.created_at, 'valid_until': None, 'pinned': False, 'importance': None,
                'r': meta.get('r'), 'recency': None, 'strength': None, 'score': meta.get('score'),
                'tokens': est_tokens(ep.content) + 1, 'decision': decision})
        return rows

    def latest_time(self) -> datetime:
        times = [r.valid_from for r in self.store.all()] + [r.valid_until for r in self.store.all() if r.valid_until]
        eps = self.store.episodes_until(datetime(9999, 1, 1), limit=1)
        times += [e.created_at for e in eps]
        return max(times) if times else _EPOCH

    def inspect(self, at_time=None) -> list[dict]:
        t = at_time or self.latest_time()
        rows = []
        for rec in self.store.all():
            if rec.valid_from > t:
                estado = 'aun_no_vigente'
            elif rec.valid_until is not None and rec.valid_until <= t:
                estado = 'reemplazada'
            elif is_archived(rec, t):
                estado = 'archivada'
            else:
                estado = 'vigente'
            rows.append({
                'id': rec.id, 'key': f'm{rec.id}', 'capa': 'hilo' if rec.subject == THREAD_SUBJECT else 'hechos',
                'subject': rec.subject, 'attribute': rec.attribute, 'value': rec.value, 'content': rec.content,
                'estado': estado, 'pinned': rec.pinned, 'retraccion': is_retraction(rec.value),
                'importance': rec.importance, 'valid_from': rec.valid_from, 'valid_until': rec.valid_until})
        return rows

    def summary(self) -> dict:
        return {'memories': len(self.store.all()), 'episodes': self.store.count_episodes(),
                'turns_since_checkpoint': int(self.store.meta_get('turns_since_checkpoint', '0') or 0)}
