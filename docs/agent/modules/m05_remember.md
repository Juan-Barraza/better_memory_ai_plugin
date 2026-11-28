# m05 — Escritura (memory/service.py)

Depende de: shared.md, m01, m02, m04, m10 (FakeExtractor para las pruebas)
Archivos: `memory/service.py` (completa `__init__`, `remember`, `remember_facts`, `forget` y `reset`), `tests/test_write.py`

## `__init__(db_path=':memory:', llm=None, extractor=None)`
- Crea `Store(db_path)`.
- NO crea `LLM` ni `Extractor` al construir. La propiedad `self.extractor` los crea la primera vez que se usa (`Extractor(llm or LLM())`). Así el modo host funciona sin `ANTHROPIC_API_KEY` y sin importar `anthropic`.

## Ruta común de escritura
```python
# is_retraction vive en memory/config.py (ver m01)

def _apply(self, facts: list[Fact], t, source: str) -> list[WriteEvent]:
    events = []
    for f in facts:
        slot = self.store.active_in_slot(f.subject, f.attribute)
        real = [m for m in slot if not is_retraction(m.value)]
        same = [m for m in real if norm(m.value) == norm(f.value)]
        if f.action == 'retract':
            single = bool(real) and real[0].cardinality == 'single'   # manda lo guardado
            targets = real if single else self._match_multi(real, f.value)
            if not targets:
                events.append(WriteEvent('DROPPED', None, 'retract_sin_registro'))
                continue
            for m in targets:
                self.store.close(m.id, t)
            if f.subject == THREAD_SUBJECT:            # en el hilo solo se cierra: sin marca
                events += [WriteEvent('RETRACT', m.id, f.evidence) for m in targets]
                continue
            marker = dataclasses.replace(
                f, action='set', cardinality=targets[0].cardinality,
                value=f'{RETRACTED_PREFIX} {targets[0].value}',
                importance=max([f.importance] + [m.importance for m in targets]))
            marker_id = self.store.add(marker, t, source)
            events += [WriteEvent('RETRACT', m.id, f'{f.evidence} | marca={marker_id}') for m in targets]
        elif same:
            self.store.touch(same[0].id, t)
            events.append(WriteEvent('REINFORCE', same[0].id, f.evidence))
        elif f.cardinality == 'single':
            for m in slot:                              # incluye marcas: «volví a fumar» las cierra
                self.store.close(m.id, t)
            new_id = self.store.add(f, t, source)
            events.append(WriteEvent('REPLACE' if slot else 'ADD', new_id, f.evidence))
        else:  # multi
            for m in slot:                              # cierra la marca «ya no X» si X vuelve
                if is_retraction(m.value) and norm(m.value) == norm(f'{RETRACTED_PREFIX} {f.value}'):
                    self.store.close(m.id, t)
            new_id = self.store.add(f, t, source)
            events.append(WriteEvent('ADD', new_id, f.evidence))
    if any(f.subject == THREAD_SUBJECT for f in facts):
        self.store.meta_set('turns_since_checkpoint', '0')
    return events

def _match_multi(self, real, value) -> list[MemoryRecord]:
    # igualdad normalizada; si no hay, un único registro que CONTENGA el valor
    # (o al revés). Si la contención es ambigua (2 o más), no se cierra nada.
    exact = [m for m in real if norm(m.value) == norm(value)]
    if exact:
        return exact
    contains = [m for m in real if norm(value) in norm(m.value) or norm(m.value) in norm(value)]
    return contains if len(contains) == 1 else []
```
`source` se guarda en `source_ref`: `'api:<evidencia>'`, `'host:<evidencia>'` o `'host:sin_verificar'`.

## Modo api: `remember(messages, session_time) -> list[WriteEvent]`
```python
if not messages:
    return []
try:
    facts, dropped = self.extractor.extract(messages, self.store.active_slots(), session_time)
except LLMError as e:
    return [WriteEvent('DROPPED', None, 'fallo_llm: ' + str(e))]   # nunca se cae
return [WriteEvent('DROPPED', None, m) for m in dropped] + self._apply(facts, session_time, 'api')
```

## Modo host: `remember_facts(raw_facts, session_time, session_id='') -> list[WriteEvent]`
1. `user_texts`: los episodios `role='user'` de esa sesión (los últimos 20). Si no hay ninguno (agente sin hooks), `None`.
2. `facts, dropped = validate_facts(raw_facts, user_texts)`.
3. Devolver los DROPPED más `self._apply(facts, session_time, 'host' o 'host:sin_verificar')`.

## `forget(memory_id, at_time) -> WriteEvent`
Cierra el registro (no lo borra) y devuelve `RETRACT`. Si no existe o ya está cerrado: `DROPPED` con motivo `no_existe` o `ya_cerrado`.

## `reset()`
Vacía todas las tablas (`store.reset()`).

## Casos límite
- `retract` sin registro vigente (o solo con una marca previa): no hace nada y deja un evento de descarte.
- `retract` en ranura `multi`: cierra SOLO el valor indicado; los demás siguen vigentes.
- `retract` en el hilo (pendiente resuelto): cierra sin marca; acepta coincidencia por contención si es única.
- `set` después de una retractación: la marca se cierra y queda como `antes:`.
- Sesión con fecha anterior a la última guardada: se acepta y se deja una advertencia en el log.

## Pruebas (con `FakeExtractor`, sin API)
- T2: 10-ene «Bogotá» y 20-feb «Cartagena» (ranura `single`). `valid_at(1-feb)` devuelve solo Bogotá; `valid_at(1-mar)` solo Cartagena; Bogotá con `valid_until = 20-feb`; eventos ADD y REPLACE.
- T3: el mismo valor dos veces: un solo registro, `access_count` +1, evento REINFORCE.
- T4: ranura `multi` con «perro» y «gato»: ambos vigentes.
- T5: retractación de «fuma» cierra el registro e inserta la marca `ya no fuma`. Sin registro: DROPPED.
- T5b: `multi` perro y gato; retractar perro deja gato y la marca `ya no perro`.
- T5c: tras T5, `set` de «fuma» cierra la marca (REPLACE).
- T5d (hilo): pendientes «actualizar docs» y «probar reembolsos»; retractar «docs» cierra solo el primero y NO crea marca. Retractar «a» (ambiguo con contención doble) no cierra nada.
- Modo host: `remember_facts` sin episodios de la sesión acepta con `source_ref='host:sin_verificar'`; con episodios, descarta una evidencia que no está en ellos.
- `MemoryService()` se construye y usa `remember_facts` sin `ANTHROPIC_API_KEY` y sin crear `LLM` (verificar que `self._extractor` sigue en None).
- `remember([])` devuelve `[]`; `LLMError` del extractor da un DROPPED sin excepción.
- `forget` de un id inexistente: DROPPED `no_existe`.

## Aceptación
`pytest -q tests/test_write.py` en verde.
