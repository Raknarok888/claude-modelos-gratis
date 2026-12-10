import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Categoria, EstadoRouter, Fila, FilaCadena, FilaCodigo, ModeloFreebuff, ModeloOpencode, ModoFreebuff, ModoOpencode, PanelFreebuff, PanelOpencode, Sesion } from '../types'

const PANEL = 'modelos'
const TITULO = 'Modelos'
export const URL_ROUTER = 'http://127.0.0.1:8795'
const RAIZ = '__MOTOR__'
const LANZADOR = `${RAIZ}/lanzador/claude_libre.py`
const RUTA_LISTAS = `${RAIZ}/listas/categorias.json`
const MAX_RESPUESTA = 12000
// Una tecla por categoría; l, a, p, v, r y w las usan los botones de abajo (y f, h, o, k los de la caja de código).
const TECLAS_LISTAS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'b', 'c', 'd', 'e', 'f', 'g']

const estado = atom({ plugin: 'modelos', key: 'estado' } as const, null)
const fallo = atom({ plugin: 'modelos', key: 'fallo' } as const, null)
const vista = atom({ plugin: 'modelos', key: 'vista' } as const, 'niveles')
const nivelSel = atom({ plugin: 'modelos', key: 'nivelSel' } as const, 'dificil')
const listas = atom({ plugin: 'modelos', key: 'listas' } as const, null)
const catSel = atom({ plugin: 'modelos', key: 'catSel' } as const, null)
const sesion = atom({ plugin: 'modelos', key: 'sesion' } as const, 'directa')
const reloj = atom({ plugin: 'modelos', key: 'reloj' } as const, 0)
// true cuando este mod llevó la sesión al router (y solo entonces la puede devolver directa)
const rutaMod = atom({ plugin: 'modelos', key: 'rutaMod' } as const, false)
// el «modo free» activo (reparte casi todos los subagentes a modelos gratis) y cuántos salieron por cada nivel
export const modoFree = atom({ plugin: 'modelos', key: 'modoFree' } as const, null)
const repartoFree = atom({ plugin: 'modelos', key: 'repartoFree' } as const, {})
const panelFb = atom({ plugin: 'modelos', key: 'freebuff' } as const, null)
const panelOc = atom({ plugin: 'modelos', key: 'opencode' } as const, null)

// El puerto del router sale del entorno de esta sesión (ANTHROPIC_BASE_URL) cuando se sabe; si no, el de siempre.
let urlActual = URL_ROUTER
// Los agentId de los agentes solo-gratis (freebuff, opencode) lanzados en esta sesión, con su tipo: sus pasos nunca caen a Claude.
const idsSoloGratis = new Map<string, string>()
// y los que el motor ya listó con otro tipo (para no preguntar en cada paso)
const idsNoSoloGratis = new Set<string>()

/** Los tres niveles de dificultad: lo que pide Claude Code (opus, sonnet, haiku) y cómo se llama en llano. */
export const NIVELES: readonly { id: string; nombre: string; pide: string }[] = [
  { id: 'dificil', nombre: 'Difícil', pide: 'opus' },
  { id: 'medio', nombre: 'Medio', pide: 'sonnet' },
  { id: 'rapido', nombre: 'Fácil', pide: 'haiku' },
]
const ALIAS_AGENTE: Record<string, string> = { dificil: 'opus', medio: 'sonnet', rapido: 'haiku' }
const HERRAMIENTAS_LECTURA = 'Read,Glob,Grep,WebFetch,WebSearch'
const HERRAMIENTAS_EDICION = `${HERRAMIENTAS_LECTURA},Edit,Write,Bash`
// Los niveles se escriben como se ven en el panel (Difícil, Medio, Fácil) o como los guarda el router (rapido...).
const NIVEL_DE: Record<string, string> = {
  dificil: 'dificil', 'difícil': 'dificil', medio: 'medio', rapido: 'rapido', 'rápido': 'rapido', facil: 'rapido', 'fácil': 'rapido',
}
export const nivelDe = (texto: string): string | undefined => NIVEL_DE[texto.toLowerCase()]
const nombreNivel = (id: string): string => NIVELES.find(n => n.id === id)?.nombre ?? id
const modelosDe = (e: EstadoRouter, nivel: string): string[] => (e.niveles[nivel] ?? []).map(f => f.alias)
export const usoFijar = (e: EstadoRouter): string =>
  [
    'Uso: /modelos fijar <difícil|medio|fácil> <modelo>. Modelos de cada nivel:',
    ...NIVELES.map(n => `${n.nombre}: ${modelosDe(e, n.id).join(', ') || 'ninguno'}`),
  ].join('\n')

// ---------------------------------------------------------------------------- reparto de agentes

/** Tipos que se quedan siempre con Claude: los de la casa, los que heredan el hilo y los que escriben o juzgan. */
const TIPOS_CON_CLAUDE = [
  'Plan',
  'fork',
  'claude-code-guide',
  'statusline-setup',
  'constructor',
  'fiscal',
  'revisor',
  'probador',
  'abogado',
  'interprete',
]
/** Categoría que cerebro anotó para el agente -> nivel libre. Cualquier otra (codigo, pensar, maxima...) se queda con Claude. */
const NIVEL_DE_CATEGORIA: Record<string, string> = { investigar: 'libre/medio', mecanico: 'libre/rapido' }
const CEREBRO_HISTORIAL = { plugin: 'cerebro', key: 'historial' } as const

const esClaude = (modelo: string): boolean => /(?:^|[^a-z])(haiku|sonnet|opus|fable)(?:[^a-z]|$)/.test(modelo.toLowerCase()) && !modelo.toLowerCase().startsWith('libre/')

/** En modo free, cada tipo de agente sale por su nivel libre. */
const TIPO_FREE: Record<string, string> = {
  constructor: 'libre/codigo',
  investigador: 'libre/investigar',
  abogado: 'libre/razonar',
  revisor: 'libre/razonar',
  probador: 'libre/razonar',
  fiscal: 'libre/razonar',
  interprete: 'libre/razonar',
  Explore: 'libre/medio',
}
/** En modo free, cada categoría de cerebro sale por su nivel libre. */
const CATEGORIA_FREE: Record<string, string> = {
  codigo: 'libre/codigo',
  codigo_largo: 'libre/codigo',
  investigar: 'libre/investigar',
  pensar: 'libre/razonar',
  planificar: 'libre/razonar',
  mecanico: 'libre/rapido',
}

/**
 * El agente que maneja freebuff va SIEMPRE por un modelo gratis rápido (regla del usuario, 22-10: «hazlo siempre así para no
 * usar la cuenta de antropik»): con free o sin él, pida el modelo que pida. Sin router no se lanza, ni cae a Sonnet.
 * Lo mismo el agente `opencode` (25-10, opencode/CONTRATO.md): su lector va por libre/rapido y necesita el router.
 */
const TIPO_FREEBUFF = 'freebuff'
const TIPO_OPENCODE = 'opencode'
const TIPOS_SOLO_GRATIS = [TIPO_FREEBUFF, TIPO_OPENCODE]
const NIVEL_FREEBUFF = 'libre/rapido'
export const SIN_MODELO_FREEBUFF = 'freebuff: el router no tiene modelo gratis rápido libre ahora; reintenta luego. No sale por tu cuenta de Claude.'
export const SIN_ROUTER_FREEBUFF = 'freebuff necesita el router de modelos gratis; /modelos aqui (o /modelos arrancar) y vuelve a lanzarlo. No sale por tu cuenta de Claude.'
export const SIN_MODELO_OPENCODE = 'opencode: el router no tiene modelo gratis rápido libre ahora para su lector; reintenta luego. No sale por tu cuenta de Claude.'
export const SIN_ROUTER_OPENCODE = 'opencode necesita el router de modelos gratis para su lector (el agente que maneja opencode va por libre/rapido); /modelos aqui (o /modelos arrancar) y vuelve a lanzarlo. No sale por tu cuenta de Claude.'
const sinRouterDe = (tipo: string): string => (tipo === TIPO_OPENCODE ? SIN_ROUTER_OPENCODE : SIN_ROUTER_FREEBUFF)
const sinModeloDe = (tipo: string): string => (tipo === TIPO_OPENCODE ? SIN_MODELO_OPENCODE : SIN_MODELO_FREEBUFF)

/**
 * El tipo solo-gratis (freebuff u opencode) del agente `agentId`, o null si no lo es. Lo apunta el spawn de este mod; si otro mod
 * (mod/freebuff, mod/opencode) lo reescribió a ese tipo después de este, lo dice el tipo con que el motor lo lanzó
 * ($.agent.list), sin depender del orden de los mods.
 */
const tipoSoloGratis = async ($: EngineInterface, agentId: string): Promise<string | null> => {
  const apuntado = idsSoloGratis.get(agentId)
  if (apuntado !== undefined) return apuntado
  if (idsNoSoloGratis.has(agentId)) return null
  try {
    const agente = (await $.agent.list()).find(a => a.id === agentId)
    if (agente === undefined) return null
    const tipo = TIPOS_SOLO_GRATIS.find(t => agente.type === t || agente.type.endsWith(`:${t}`))
    if (tipo !== undefined) {
      idsSoloGratis.set(agentId, tipo)

      return tipo
    }
    idsNoSoloGratis.add(agentId)
  } catch {
    // sin lista de agentes, solo vale lo apuntado
  }

  return null
}

/** Los tipos que ni en modo free salen de Claude: los de la casa y el plan grande. */
const TIPOS_SIEMPRE_CLAUDE = ['Plan', 'fork', 'claude-code-guide', 'statusline-setup']

/**
 * `libre/<nivel>` para un agente, o null si se queda con Claude. Explore (leer) e investigador (buscar) van a medio, tenga o no modelo fijado; el resto, según la
 * categoría que cerebro anotó (investigar a medio, mecanico a rapido). Un modelo pedido que no es de la familia Claude no se toca.
 *
 * Con `free` (el «modo free»), casi todos salen: cada tipo y cada categoría a su nivel libre, salvo los de la casa, el plan grande (fable) y los modelos que
 * ya no son de Claude.
 */
export const nivelLibreDe = (tipo: string, categoria: string | null | undefined, modelo?: string, free = false): string | null => {
  if (TIPOS_SIEMPRE_CLAUDE.includes(tipo)) return null
  if (modelo !== undefined && !esClaude(modelo)) return null
  if (!free) {
    if (TIPOS_CON_CLAUDE.includes(tipo)) return null
    if (tipo === 'Explore' || tipo === 'investigador') return 'libre/medio'

    return categoria === undefined || categoria === null ? null : (NIVEL_DE_CATEGORIA[categoria] ?? null)
  }
  // modo free: un fable pedido es el plan grande y se queda con Claude
  if (modelo !== undefined && modelo.toLowerCase().includes('fable')) return null
  if (tipo in TIPO_FREE) return TIPO_FREE[tipo]
  if (categoria === 'maxima') return null

  return CATEGORIA_FREE[categoria ?? ''] ?? 'libre/medio'
}

/** Igual que cerebro guarda el texto de una asignación (corto de 40), para emparejar la descripción con su fila del historial. */
const claveCerebro = (descripcion: string): string => {
  const una = descripcion.replace(/\s+/g, ' ').trim()

  return una.length > 40 ? `${una.slice(0, 39)}…` : una
}

/** Categoría que cerebro anotó para este agente (la última fila suya con el mismo texto); null si no hay o no se puede leer. */
const categoriaDeCerebro = async ($: EngineInterface, descripcion: string): Promise<string | null> => {
  try {
    const lista = (await $.state.get(CEREBRO_HISTORIAL)).value
    if (!Array.isArray(lista)) return null
    const clave = claveCerebro(descripcion)
    for (let k = lista.length - 1; k >= 0; k--) {
      const a = lista[k] as Record<string, unknown> | undefined
      if (a?.quien === 'agente' && a.texto === clave && typeof a.categoria === 'string') return a.categoria
    }
  } catch {
    // sin cerebro o sin su historial: el agente se queda con Claude
  }

  return null
}

const mismaUrl = (a: string, b: string): boolean => {
  const limpia = (u: string): string => u.trim().replace(/\/+$/, '').replace('localhost', '127.0.0.1').toLowerCase()

  return limpia(a) === limpia(b)
}

// ---------------------------------------------------------------------------- formatos

export const corto = (texto: string, largo: number): string => {
  const una = texto.replace(/\s+/g, ' ').trim()

  return una.length > largo ? `${una.slice(0, Math.max(1, largo - 1))}…` : una
}

/** Corta o rellena con espacios hasta `ancho` columnas (la terminal es monoespaciada). */
export const ajustar = (texto: string, ancho: number): string => corto(texto, ancho).padEnd(ancho)

/** Nombre corto de cada vía gratis, para que la fila de una lista quepa en 80 columnas. */
const NOMBRE_VIA: Record<string, string> = { openrouter: 'OpenRouter', 'ollama-cloud': 'Ollama', opencode: 'OpenCode' }

/**
 * Línea de la medida de una lista; la fecha no se repite si la medida ya la lleva. Con `ancho` sale compacta, sin el «Medida:»:
 * la prueba (recortada), si la fuente es independiente, de dónde sale (`fuente_url`) y la fecha, y si no caben se van primero la
 * fecha y luego la fuente.
 */
export const lineaMedida = (c: { metrica: string; fecha_dato: string; independiente: boolean; fuente_url?: string }, ancho?: number): string => {
  const fecha = c.metrica.includes(c.fecha_dato) ? '' : c.fecha_dato
  if (ancho === undefined) return `Medida: ${c.metrica}${fecha === '' ? '' : ` · ${fecha}`} · ${c.independiente ? 'fuente independiente' : 'cifras del fabricante'}`
  const quien = c.independiente ? 'independiente' : 'del fabricante'
  const host = (c.fuente_url ?? '').replace(/^https?:\/\//, '').split('/')[0] ?? ''
  const colas = [[quien, host, fecha], [quien, host], [quien]].map(piezas => piezas.filter(x => x !== '').map(x => ` · ${x}`).join(''))
  const cola = colas.find(t => ancho - t.length >= 24) ?? colas[colas.length - 1] ?? ''

  return `${corto(c.metrica, Math.max(8, ancho - cola.length))}${cola}`
}

/**
 * Cómo se reparte el ancho de una fila de la ficha de un nivel (5 de número y estrella, y un espacio entre columnas). Primero se
 * va lo que menos importa: el contexto, luego el proveedor se acorta y luego el bien/mal; lo que queda va para el alias y el estado.
 */
export const columnasFicha = (
  interior: number,
  d: { aliasMax: number; provW: number; ctxW: number; errW: number; estNecesita: number },
): { aliasW: number; provW: number; ctxW: number; errW: number; estW: number; conCtx: boolean; conErr: boolean } => {
  let provW = d.provW
  let conCtx = true
  let conErr = true
  const quedan = (): number => interior - (5 + 1 + provW + (conCtx ? 1 + d.ctxW : 0) + (conErr ? 1 + d.errW : 0) + 1)
  if (quedan() < Math.min(d.aliasMax, 20) + d.estNecesita) conCtx = false
  if (quedan() < Math.min(d.aliasMax, 16) + Math.min(d.estNecesita, 16)) provW = Math.min(provW, 6)
  if (quedan() < Math.min(d.aliasMax, 12) + Math.min(d.estNecesita, 12)) conErr = false
  const libre = quedan()
  let aliasW: number
  let estW: number
  if (libre >= Math.min(d.aliasMax, 20) + d.estNecesita) {
    aliasW = Math.min(d.aliasMax, libre - d.estNecesita)
    estW = libre - aliasW
  } else {
    estW = Math.max(6, Math.min(d.estNecesita, libre - Math.min(d.aliasMax, 12)))
    aliasW = Math.max(6, libre - estW)
  }

  return { aliasW, provW, ctxW: d.ctxW, errW: d.errW, estW, conCtx, conErr }
}

/** Vías gratis de una fila de lista, sin repetir y con nombre corto. */
export const textoGratis = (vias: readonly { via: string }[]): string =>
  `gratis: ${[...new Set(vias.map(g => NOMBRE_VIA[g.via] ?? g.via))].join(', ')}`

export const etiquetaCtx = (n: number | null | undefined): string => {
  if (n === null || n === undefined || n <= 0) return '?'
  if (n >= 1_000_000) return `${Math.round(n / 100_000) / 10}M`

  return `${Math.round(n / 1000)}k`
}

export const tiempo = (segundos: number): string => {
  if (segundos < 90) return `${Math.max(0, Math.round(segundos))} s`
  if (segundos < 5400) return `${Math.round(segundos / 60)} min`

  return `${Math.round(segundos / 3600)} h`
}

/** El motivo técnico de una pausa, dicho en llano. El router guarda «<código> <mensaje>». */
export const motivoLlano = (motivo: string | null): string => {
  const m = (motivo ?? '').toLowerCase()
  if (m === '') return 'sin motivo'
  if (/per-day|per day|daily|diario/.test(m)) return 'tope diario alcanzado'
  if (/^429|rate.?limit|límite/.test(m)) return 'límite de uso'
  if (/agentic harness|only available on/.test(m)) return 'solo desde apps de su lista'
  if (/^402/.test(m)) return 'no incluido en el plan gratis'
  if (/^40[13]/.test(m)) return 'sin acceso con esa clave'
  if (/^(404|410)/.test(m)) return 'modelo retirado'
  if (/^400/.test(m)) return 'rechazó la petición'
  if (/^5\d\d/.test(m)) return 'servidor caído'
  if (/stream.*cort/.test(m)) return 'cortó la respuesta a medias'
  if (/^0|red-|timeout|connection/.test(m)) return 'sin conexión'

  return corto(motivo ?? '', 30)
}

/** Estado de un modelo del router en corto: «listo», «sin clave» o «<tiempo> · <motivo>» si está en pausa (el glifo lo pone el dibujo). */
export const textoEstado = (f: Fila): string => {
  if (!f.clave) return 'sin clave'
  if (f.enfriado) return `${tiempo(f.reintento_en)} · ${motivoLlano(f.motivo)}`

  return 'listo'
}

/** El glifo y el color de un modelo del router: ● listo (success), ◌ en pausa (warning), ✗ sin clave (error). */
const estiloEstado = (f: Fila): { glifo: string; color: string } => {
  if (!f.clave) return { glifo: '✗', color: 'error' }

  return f.enfriado ? { glifo: '◌', color: 'warning' } : { glifo: '●', color: 'success' }
}

export const primeroListo = (filas: readonly Fila[]): Fila | undefined => filas.find(f => f.clave && !f.enfriado)

export const resumenLinea = (e: EstadoRouter): string => {
  if (e.modo === 'anthropic') return `Anthropic (tu cuenta)${e.auto_libre ? ' · pasa solo a libre si se acaban los créditos' : ''}`
  const partes = NIVELES.map(n => `${n.nombre.toLowerCase()} ${primeroListo(e.niveles[n.id] ?? [])?.alias ?? '—'}`)

  return `libre · ${partes.join(' · ')}`
}

export const textoDeMensaje = (cuerpo: string): string => {
  try {
    const j = JSON.parse(cuerpo) as { content?: { type: string; text?: string }[] }

    return (j.content ?? [])
      .filter(b => b.type === 'text' && typeof b.text === 'string')
      .map(b => b.text)
      .join('\n')
      .trim()
  } catch {
    return ''
  }
}

// ---------------------------------------------------------------------------- hablar con el router

type Respuesta = { ok: boolean; status: number; texto: string; cab: Record<string, string> }

const pedir = async ($: EngineInterface, ruta: string, cuerpo?: unknown): Promise<Respuesta> => {
  try {
    const r = await $.http.fetch(
      `${urlActual}${ruta}`,
      cuerpo === undefined
        ? undefined
        : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(cuerpo) },
    )

    return { ok: r.ok, status: r.status, texto: r.text, cab: r.headers }
  } catch (err) {
    return { ok: false, status: 0, texto: String(err), cab: {} }
  }
}

/** El router contesta de verdad y es el nuestro (app «modelos-libres»); espera ~1 s. Si no, el agente se queda con Claude. */
const routerVivo = async ($: EngineInterface): Promise<boolean> => {
  const r = await Promise.race([pedir($, '/_libre/salud'), $.clock.sleep(1000).then(() => null)])
  if (r === null || !r.ok) return false
  try {
    return (JSON.parse(r.texto) as { app?: string }).app === 'modelos-libres'
  } catch {
    return false
  }
}

/** El modelo con el que sigue un agente gratis si el router cae a mitad de su trabajo. */
const MODELO_RESPALDO = 'claude-sonnet-5-5'

/** Lo que el usuario eligió con /modelos aqui o /modelos directo (por defecto, aquí: por el router). */
const quiereAqui = async ($: EngineInterface): Promise<boolean> => (await $.store.get('aqui')) !== false

/**
 * Lleva esta sesión al router, o la devuelve directa a Anthropic, sin abrir otra terminal. El motor lee
 * ANTHROPIC_BASE_URL en cada petición: medido el 19-10, tras $.env.set la petición siguiente ya pasó por el router.
 * Solo toca la variable si la puso este mod. Una sesión que abrió claude-libre, o que va por otra pasarela, se deja como
 * está. Por el router, el hilo sigue en tu cuenta de Claude (el router lo reenvía con tu sesión) y los agentes que el
 * reparto manda a libre/<nivel> salen gratis.
 */
export const conciliarRuta = async ($: EngineInterface, quiere: boolean): Promise<'router' | 'directa' | 'ajena'> => {
  const base = await $.env.get('ANTHROPIC_BASE_URL')
  const puesta = base !== undefined && base !== ''
  if (puesta && !mismaUrl(base, urlActual)) return 'ajena'
  if (puesta && !(await read($, rutaMod))) return 'router'
  const vivo = quiere && (await routerVivo($))
  if (vivo && !puesta) {
    const r = await $.env.set('ANTHROPIC_BASE_URL', urlActual)
    if (r.deny !== undefined) return 'directa'
    // Con una ANTHROPIC_BASE_URL propia, Claude Code deja de diferir las herramientas MCP y las manda todas en cada
    // petición (docs de MCP, «Configure tool search»): medido el 19-10, unos 130k tokens por petición. El router
    // reenvía tal cual a Anthropic los bloques tool_reference, así que se vuelve a encender. Si el usuario lo fijó, se respeta.
    if ((await $.env.get('ENABLE_TOOL_SEARCH')) === undefined) await $.env.set('ENABLE_TOOL_SEARCH', 'true')
    await update($, rutaMod, () => true)
    await update($, sesion, () => 'router')

    return 'router'
  }
  if (!vivo && puesta) {
    await $.env.set('ANTHROPIC_BASE_URL', undefined)
    await update($, rutaMod, () => false)
    await update($, sesion, () => 'directa')

    return 'directa'
  }

  return puesta ? 'router' : 'directa'
}

const sinRouter = async ($: EngineInterface, motivo: string): Promise<null> => {
  await update($, estado, () => null)
  await update($, fallo, () => motivo)
  $.ui.status(undefined)

  return null
}

// Modelos gratis en uso, para la statusline (caveman-statusline.ps1 lo lee y los pinta en verde).
// «En uso» = su contador de respuestas buenas subió en los últimos 5 minutos. Se compara el contador entre
// vueltas y no la hora `ultimo_ok` del router: así no depende de la zona horaria del motor de mods.
const RUTA_FREE_EN_USO = '__HOME__/.claude/semaforo/free_en_uso.json'
export const VENTANA_EN_USO_MS = 5 * 60 * 1000
export type Visto = { ok: number; en: number }
let vistosFree: Record<string, Visto> = {}

/** Nombre corto de un alias del router: «qwen35-397b-ovh» → «qwen», «dots3-note» → «dots». */
export const nombreCorto = (alias: string): string => alias.split('-')[0].replace(/\d+[a-z]?$/, '') || alias

/** Cuenta las subidas de `ok` por alias y devuelve los nombres cortos en uso, del más reciente al más viejo, sin repetir. */
export const freeEnUso = (
  previos: Readonly<Record<string, Visto>>,
  e: EstadoRouter,
  ahora: number,
): { vistos: Record<string, Visto>; nombres: string[] } => {
  const vistos: Record<string, Visto> = {}
  for (const filas of Object.values(e.niveles)) {
    for (const f of filas) {
      if (f.alias in vistos) continue
      const antes = previos[f.alias]
      // Sin dato previo es la primera vuelta: se toma como base, no como uso.
      const en = antes === undefined ? 0 : f.ok > antes.ok ? ahora : antes.en
      vistos[f.alias] = { ok: f.ok, en }
    }
  }
  const nombres = Object.entries(vistos)
    .filter(([, v]) => v.en > 0 && ahora - v.en <= VENTANA_EN_USO_MS)
    .sort((a, b) => b[1].en - a[1].en)
    .map(([alias]) => nombreCorto(alias))

  return { vistos, nombres: [...new Set(nombres)] }
}

const publicarFree = async ($: EngineInterface, nombres: readonly string[]): Promise<void> => {
  try {
    await $.fs.write(RUTA_FREE_EN_USO, JSON.stringify({ modelos: nombres, escrito_en: Date.now() }))
  } catch {
    // sin carpeta o sin permiso: la statusline no pinta los free
  }
}

/** Lo que el mod pone en la línea de estado. En modo Anthropic nada: el usuario ya ve el modelo en la statusline. */
export const lineaEstado = (e: EstadoRouter, s: Sesion): string | undefined => {
  if (s === 'libre') return `libre · ${resumenLinea({ ...e, modo: 'libre' }).replace(/^libre · /, '')}`
  if (s === 'router' && e.modo !== 'anthropic') return resumenLinea(e)

  return undefined
}

const refrescar = async ($: EngineInterface): Promise<EstadoRouter | null> => {
  const r = await pedir($, '/_libre/estado')
  if (!r.ok) {
    vistosFree = {}
    void publicarFree($, []).catch(() => undefined)

    return sinRouter($, `El router no responde en ${urlActual}`)
  }
  try {
    const e = JSON.parse(r.texto) as EstadoRouter
    await update($, estado, () => e)
    await update($, fallo, () => null)
    await cargarFreebuff($)
    await cargarOpencode($)
    await update($, reloj, n => n + 1)
    const s = await read($, sesion)
    if (s !== 'directa') $.ui.status(lineaEstado(e, s))
    try {
      const uso = freeEnUso(vistosFree, e, await $.clock.now())
      vistosFree = uso.vistos
      await publicarFree($, uso.nombres)
    } catch {
      // sin reloj o sin disco: la statusline no pinta los free, el resto sigue igual
    }

    return e
  } catch {
    return sinRouter($, 'El router contestó algo que no entiendo')
  }
}

/** Manda una orden de administración al router y vuelve a mirar el estado. Devuelve el error en llano, o null si salió bien. */
const ordenar = async ($: EngineInterface, ruta: string, cuerpo: unknown): Promise<string | null> => {
  const r = await pedir($, ruta, cuerpo)
  await refrescar($)
  if (r.ok) return null
  if (r.status === 0) return `el router no responde (${corto(r.texto, 80)})`
  try {
    const j = JSON.parse(r.texto) as { error?: string | { message?: string } }
    const e = typeof j.error === 'string' ? j.error : j.error?.message

    return e ?? corto(r.texto, 100)
  } catch {
    return corto(r.texto, 100)
  }
}

const cargarListas = async ($: EngineInterface): Promise<void> => {
  try {
    const texto = await $.fs.read(RUTA_LISTAS)
    const j = JSON.parse(String(texto)) as { categorias?: Categoria[] }
    await update($, listas, () => j.categorias ?? null)
  } catch {
    await update($, listas, () => null)
  }
}

// ---------------------------------------------------------------------------- orden del catálogo

/** El catálogo del proyecto: su config.orden manda el orden de cada nivel, y el router lo relee en cada petición. */
const RUTA_CATALOGO = `${RAIZ}/catalogo.json`
/** MODELOS_CATALOGO apunta a otro catálogo (pruebas); por defecto, el del proyecto. */
const rutaCatalogo = async ($: EngineInterface): Promise<string> => {
  try {
    const otra = await $.env.get('MODELOS_CATALOGO')
    if (otra !== undefined && otra !== '') return otra
  } catch {
    // sin entorno, el del proyecto
  }

  return RUTA_CATALOGO
}

export const usoOrden = 'Uso: /modelos orden potencia|fiable|estado'

/** Cambia SOLO config.orden del catálogo y lo reescribe; el router lo relee solo, sin reiniciarlo. */
export const fijarOrden = async ($: EngineInterface, valor: 'potencia' | 'fiable'): Promise<string> => {
  const ruta = await rutaCatalogo($)
  let catalogo: Record<string, unknown>
  try {
    catalogo = JSON.parse(String(await $.fs.read(ruta))) as Record<string, unknown>
  } catch {
    return `No pude leer el catálogo en ${ruta}.`
  }
  const config = (typeof catalogo.config === 'object' && catalogo.config !== null ? catalogo.config : {}) as Record<string, unknown>
  config.orden = valor
  catalogo.config = config
  try {
    await $.fs.write(ruta, `${JSON.stringify(catalogo, null, 2)}\n`)
  } catch {
    return `No pude escribir el catálogo en ${ruta}.`
  }

  return `Orden de modelos: ${valor} (el router lo relee solo)`
}

/** Una fila de la cadena de un nivel tal como llega, sin fiarse de los tipos (routers viejos). */
type FilaCadenaCruda = { id: string; nota?: string | null; estado?: string }

/** Lo que el router dice del orden vigente y de la cadena del nivel código, una línea por modelo. */
export const textoOrden = async ($: EngineInterface): Promise<string> => {
  const r = await pedir($, '/_libre/estado')
  if (!r.ok) return `El router no responde en ${urlActual}: no sé qué orden usa.`
  let e: { orden?: string; cadena?: Record<string, FilaCadenaCruda[]> }
  try {
    e = JSON.parse(r.texto) as { orden?: string; cadena?: Record<string, FilaCadenaCruda[]> }
  } catch {
    return 'El router contestó algo que no entiendo: no sé qué orden usa.'
  }
  const lineas = [`orden: ${e.orden ?? 'fiable'}`]
  for (const c of e.cadena?.codigo ?? []) {
    const nota = c.nota === null || c.nota === undefined || c.nota === '' ? 'sin nota' : c.nota
    lineas.push(`${c.id} ${nota} ${c.estado ?? '?'}`)
  }

  return lineas.join('\n')
}

// ---------------------------------------------------------------------------- freebuff en la lista de código

/** El driver de freebuff y lo que comparte con el mod freebuff: el modo (modo.json) y las horas que leyó (horas.json). */
const FB_PY = `${RAIZ}/freebuff/fb.py`
const POTENCIA_JSON = `${RAIZ}/listas/potencia.json`
const AJUSTES_FREEBUFF = '__HOME__/.freebuff/modo.json'
const HORAS_FREEBUFF = '__HOME__/.freebuff/horas.json'
const NOMBRE_MODO: Record<ModoFreebuff, string> = { off: 'off', auto: 'auto', on: 'siempre' }
const SIGUIENTE_MODO: Record<ModoFreebuff, ModoFreebuff> = { off: 'auto', auto: 'on', on: 'off' }

/** Sin nota cuenta como la peor, igual que en el mod freebuff. */
const peso = (nota: number | null): number => (nota === null ? -1 : nota)

const leerJson = async ($: EngineInterface, ruta: string): Promise<Record<string, unknown> | null> => {
  try {
    const j = JSON.parse(String(await $.fs.read(ruta))) as unknown

    return typeof j === 'object' && j !== null ? (j as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/** Mete las filas `extra` (ya ordenadas por nota) delante de la primera de `base` con MENOS nota; con la misma, `base` va antes. */
const mezclar = (base: readonly FilaCodigo[], extra: readonly FilaCodigo[]): FilaCodigo[] => {
  const filas: FilaCodigo[] = []
  let i = 0
  for (const b of base) {
    for (let f = extra[i]; f !== undefined && peso(f.nota) > peso(b.nota); f = extra[++i]) filas.push(f)
    filas.push(b)
  }

  return [...filas, ...extra.slice(i)]
}

/**
 * La lista de código del panel: la cadena del router en su orden, cada modelo de freebuff delante del primero del
 * router con MENOS nota y después cada modelo de opencode igual sobre esa mezcla. Con la misma nota va antes el router,
 * luego freebuff y luego opencode: así decide el modo auto de los mods freebuff y opencode.
 */
export const filasCodigo = (
  cadena: readonly FilaCadena[],
  fb: PanelFreebuff | null,
  fijadoRouter: string | undefined,
  oc: PanelOpencode | null = null,
): FilaCodigo[] => {
  const horas = fb?.horas ?? null
  const deFb = [...(fb?.modelos ?? [])]
    .sort((a, b) => peso(b.nota) - peso(a.nota))
    .map((m): FilaCodigo => {
      const cabe = m.multiplicador === 0 || (horas !== null && m.multiplicador <= horas)
      const estado = m.multiplicador === 0 ? 'no gasta horas' : `pide ${m.multiplicador} h · ${horas === null ? 'horas sin leer' : cabe ? 'cabe' : 'no cabe'}`

      return { quien: 'freebuff', id: m.nombre, nota: m.nota, estado, libre: cabe, fijado: fb?.modo === 'on' && fb.modelo === m.nombre }
    })
  const deOc = [...(oc?.modelos ?? [])]
    .sort((a, b) => peso(b.nota) - peso(a.nota))
    .map((m): FilaCodigo => ({ quien: 'opencode', id: m.nombre, nota: m.nota, estado: m.estado, libre: m.libre, fijado: oc?.modo === 'on' && oc.modelo === m.nombre }))
  const deRouter = cadena.map((c): FilaCodigo => ({ quien: 'router', id: c.id, nota: c.nota, estado: c.estado, libre: c.estado === 'listo', fijado: c.id === fijadoRouter }))

  return mezclar(mezclar(deRouter, deFb), deOc)
}

/** A quién iría ahora un agente de código, con la misma regla que los mods freebuff y opencode (con los dos en «siempre», gana freebuff). */
export const quienVa = (cadena: readonly FilaCadena[], fb: PanelFreebuff | null, oc: PanelOpencode | null = null): string => {
  const router = cadena.find(c => c.estado === 'listo')
  const porRouter = router === undefined ? 'ninguno del router libre ahora' : `router con ${router.id}`
  if (fb?.modo === 'on') return `freebuff con ${fb.modelo ?? 'el mejor que quepa en sus horas'}`
  if (oc?.modo === 'on') return `opencode con ${oc.modelo ?? 'el mejor que esté disponible'}`
  const mejor = filasCodigo([], fb?.modo === 'auto' ? fb : null, undefined, oc?.modo === 'auto' ? oc : null).find(f => f.libre)

  return mejor !== undefined && peso(mejor.nota) > peso(router?.nota ?? null) ? `${mejor.quien} con ${mejor.id}` : porRouter
}

/** Las horas de freebuff que quedan hoy, en corto («3 h hoy») o «horas sin leer». Mirándolas, el dibujo pone un spinner en su lugar. */
const textoHorasFb = (fb: PanelFreebuff | null): string => (fb === null || fb.horas === null ? 'horas sin leer' : `${fb.horas} h hoy`)

/** Lee de disco lo que el panel enseña de freebuff. Las horas solo cambian si horas.json las trae. */
const cargarFreebuff = async ($: EngineInterface): Promise<void> => {
  const antes = await read($, panelFb)
  const p = await leerJson($, POTENCIA_JSON)
  const modelos: ModeloFreebuff[] = []
  type FilaP = { nombre_freebuff?: unknown; notas?: Record<string, unknown>; multiplicador?: unknown }
  for (const [id, m] of Object.entries((p?.modelos ?? {}) as Record<string, FilaP>)) {
    if (!id.startsWith('fb:') || typeof m.nombre_freebuff !== 'string') continue
    const nota = m.notas?.['codigo-agentes']
    modelos.push({ nombre: m.nombre_freebuff, nota: typeof nota === 'number' ? nota : null, multiplicador: typeof m.multiplicador === 'number' ? m.multiplicador : 0 })
  }
  const a = await leerJson($, AJUSTES_FREEBUFF)
  const m = a?.modo
  const modo: ModoFreebuff = m === 'on' || m === 'auto' ? m : 'off'
  const modelo = modo === 'on' && typeof a?.modelo === 'string' && a.modelo !== '' ? a.modelo : null
  const h = await leerJson($, HORAS_FREEBUFF)
  const conArchivo = typeof h?.horas === 'number'
  await update($, panelFb, () => ({
    modo,
    modelo,
    horas: conArchivo ? (h?.horas as number) : (antes?.horas ?? null),
    hora: conArchivo ? (typeof h?.hora === 'string' ? h.hora : null) : (antes?.hora ?? null),
    modelos,
    mirando: antes?.mirando ?? false,
  }))
}

/** Guarda el modo de freebuff donde lo lee el mod freebuff; null suelta el modelo fijado. */
const escribirModoFb = async ($: EngineInterface, modo: ModoFreebuff, modelo: string | null): Promise<void> => {
  try {
    await $.fs.write(AJUSTES_FREEBUFF, `${JSON.stringify({ modo, modelo })}\n`)
  } catch {
    $.ui.toast('No pude guardar el modo de freebuff')
  }
  await cargarFreebuff($)
}

// ---------------------------------------------------------------------------- opencode en la lista de código

/** Lo que comparte el mod opencode (opencode/CONTRATO.md): el modo (modo.json) y la disponibilidad que midió oc.py (disponibles.json). */
const OC_HOME = '__HOME__/.opencode-mod'
const AJUSTES_OPENCODE = `${OC_HOME}/modo.json`
const DISPONIBLES_OPENCODE = `${OC_HOME}/disponibles.json`
/** Un modelo que falló hace menos de esto se salta en modo auto (OC_ENFRIAR_H del contrato, 3 h por defecto). */
const ENFRIAR_OC_MS = 3 * 60 * 60 * 1000

/**
 * Cómo está un modelo de opencode según su entrada de disponibles.json: «listo · probado HH:MM» si respondió,
 * «<motivo> · HH:MM» si falló hace menos de 3 h (no está libre), «sin probar» si no hay dato o el fallo ya caducó.
 */
export const estadoOpencode = (dato: unknown, ahora: number): { estado: string; libre: boolean } => {
  if (typeof dato !== 'object' || dato === null) return { estado: 'sin probar', libre: true }
  const d = dato as { ok?: unknown; motivo?: unknown; hora?: unknown; ts?: unknown }
  const hhmm = typeof d.hora === 'string' && d.hora.length >= 16 ? d.hora.slice(11, 16) : '--:--'
  if (d.ok === true) return { estado: `listo · probado ${hhmm}`, libre: true }
  if (d.ok !== false) return { estado: 'sin probar', libre: true }
  // un modelo que cobró (coste > 0) queda fuera para siempre, como en mod/opencode: no caduca
  if (d.motivo !== 'cobra' && typeof d.ts === 'number' && ahora - d.ts >= ENFRIAR_OC_MS) return { estado: 'sin probar', libre: true }
  const motivo = typeof d.motivo === 'string' && d.motivo !== '' ? d.motivo : 'error'

  return { estado: `${motivo} · ${hhmm}`, libre: false }
}

/** Lee de disco lo que el panel enseña de opencode: sus modelos (oc:* de potencia.json), su disponibilidad y su modo. */
const cargarOpencode = async ($: EngineInterface): Promise<void> => {
  const p = await leerJson($, POTENCIA_JSON)
  const disponibles = await leerJson($, DISPONIBLES_OPENCODE)
  let ahora = Date.now()
  try {
    ahora = await $.clock.now()
  } catch {
    // sin reloj del motor vale el del sistema
  }
  const modelos: ModeloOpencode[] = []
  type FilaP = { nombre_opencode?: unknown; notas?: Record<string, unknown> }
  for (const [id, m] of Object.entries((p?.modelos ?? {}) as Record<string, FilaP>)) {
    if (!id.startsWith('oc:') || typeof m.nombre_opencode !== 'string') continue
    const nota = m.notas?.['codigo-agentes']
    modelos.push({ nombre: m.nombre_opencode, nota: typeof nota === 'number' ? nota : null, ...estadoOpencode(disponibles?.[m.nombre_opencode], ahora) })
  }
  const a = await leerJson($, AJUSTES_OPENCODE)
  const m = a?.modo
  const modo: ModoOpencode = m === 'on' || m === 'auto' ? m : 'off'
  const modelo = modo === 'on' && typeof a?.modelo === 'string' && a.modelo !== '' ? a.modelo : null
  await update($, panelOc, () => ({ modo, modelo, modelos }))
}

/** Guarda el modo de opencode donde lo lee el mod opencode; null suelta el modelo fijado. Si la carpeta aún no existe, la crea. */
const escribirModoOc = async ($: EngineInterface, modo: ModoOpencode, modelo: string | null): Promise<void> => {
  const texto = `${JSON.stringify({ modo, modelo })}\n`
  try {
    try {
      await $.fs.write(AJUSTES_OPENCODE, texto)
    } catch {
      await $.process.run(['python', '-c', 'import os,sys;os.makedirs(sys.argv[1],exist_ok=True)', OC_HOME], { timeoutMs: 8000 })
      await $.fs.write(AJUSTES_OPENCODE, texto)
    }
  } catch {
    $.ui.toast('No pude guardar el modo de opencode')
  }
  await cargarOpencode($)
}

/** Corre fb.py estado (abre freebuff oculto, lee las horas, lo cierra) y enseña lo que leyó. */
const mirarHorasFb = async ($: EngineInterface): Promise<void> => {
  await update($, panelFb, f => (f === null ? f : { ...f, mirando: true }))
  let horas: number | null = null
  try {
    const r = await $.process.run(['python', FB_PY, 'estado'], { timeoutMs: 120_000 })
    const h = (JSON.parse(r.stdout) as { horas_restantes?: unknown }).horas_restantes
    if (r.exitCode === 0 && typeof h === 'number') horas = h
  } catch {
    // fb.py no contestó: se queda lo que había
  }
  await cargarFreebuff($)
  await update($, panelFb, f => (f === null ? f : { ...f, mirando: false, ...(horas === null ? {} : { horas }) }))
}

const cambiarOrden = async ($: EngineInterface, valor: 'potencia' | 'fiable'): Promise<void> => {
  $.ui.toast(await fijarOrden($, valor))
  await refrescar($)
}

const arrancarRouter = async ($: EngineInterface): Promise<boolean> => {
  try {
    await $.process.run(['python', LANZADOR, '--router'], { timeoutMs: 25_000 })
  } catch {
    return false
  }

  return (await refrescar($)) !== null
}

/** Cómo sale esta sesión: directa a Anthropic, por el router en modo híbrido, o fijada en libre por claude-libre. */
export const detectarSesion = async ($: EngineInterface): Promise<{ sesion: Sesion; url: string | null }> => {
  try {
    const r = await $.process.run(
      ['python', '-c', 'import os;print(os.environ.get("ANTHROPIC_BASE_URL","")+"|"+os.environ.get("ANTHROPIC_CUSTOM_HEADERS",""))'],
      { timeoutMs: 8000 },
    )
    const [base = '', cab = ''] = r.stdout.trim().split('|')
    const m = /^http:\/\/(?:127\.0\.0\.1|localhost):(\d+)/.exec(base)
    if (m === null) return { sesion: 'directa', url: null }

    return { sesion: /x-libre-sesion:\s*libre/i.test(cab) ? 'libre' : 'router', url: `http://127.0.0.1:${m[1]}` }
  } catch {
    return { sesion: 'directa', url: null }
  }
}

const abrirWeb = async ($: EngineInterface): Promise<void> => {
  try {
    await $.process.run(['cmd', '/c', 'start', '', `${urlActual}/_libre/`], { timeoutMs: 8000 })
  } catch {
    // sin navegador no pasa nada
  }
}

const abrirPanel = async ($: EngineInterface, conFoco: boolean): Promise<boolean> => {
  const r = await $.ui.open(conFoco ? { id: PANEL, title: TITULO, focus: true, closeOnEscape: true } : { id: PANEL, title: TITULO })

  return r.isPlaced
}

// ---------------------------------------------------------------------------- animación del panel

// Un solo latido, y solo mientras hay algo que mover (un barrido de 1,2 s tras pulsar, o el spinner de «mirando horas»):
// en reposo no hay temporizador ni redibujos. El cuadro sale del reloj dentro del dibujo, así que no se escribe estado.
const CUADRO_MS = 90
const SPIN = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
const BARRIDO_MS = 1200
export const spinner = (ahora: number): string => SPIN[Math.floor(ahora / CUADRO_MS) % SPIN.length] ?? '⠋'

/** La hora del motor; sin reloj (pruebas sin mock.clock) vale la del sistema. */
const ahoraMs = async ($: EngineInterface): Promise<number> => {
  try {
    return await $.clock.now()
  } catch {
    return Date.now()
  }
}

/** El latido del panel: el temporizador (si hay) y hasta cuándo anima. Lo crea cada registro del mod, así que no se mezcla entre motores. */
type Animacion = { latido: { cancel: () => void } | null; hasta: number }

/**
 * Anima el panel hasta `hasta` (ms del reloj del motor) y deja de hacerlo solo, con un último dibujo en reposo. Si freebuff está
 * mirando las horas sigue, venga o no la fecha, hasta que acabe. Sin reloj de motor no anima y el panel se dibuja igual.
 */
const animar = ($: EngineInterface, anim: Animacion, hasta: number): void => {
  anim.hasta = hasta
  if (anim.latido !== null) return
  try {
    const timer = $.clock.every(CUADRO_MS, async () => {
      const mirando = (await read($, panelFb))?.mirando === true
      if (!mirando && (await ahoraMs($)) > anim.hasta) {
        timer.cancel()
        if (anim.latido === timer) anim.latido = null
      }
      $.ui.invalidate('ui.render')
    })
    anim.latido = timer
  } catch {
    // sin reloj de motor no hay animación
  }
}

/** Lo que hace cada botón del panel que cambia o refresca algo: arranca el barrido de la regla y hace lo suyo. */
function pulsar<T>($: EngineInterface, anim: Animacion, accion: () => T): T {
  void ahoraMs($).then(ahora => animar($, anim, ahora + BARRIDO_MS))

  return accion()
}

const SESION_LLANA: Record<Sesion, string> = {
  libre: 'usa modelos gratis (claude-libre)',
  router: 'pasa por el router (híbrida) y sigue el modo general',
  directa: 'va directa a tu cuenta de Claude (no pasa por el router)',
}

const descripcionEstado = (e: EstadoRouter, s: Sesion): string => {
  const lineas = [
    `Esta sesión ${SESION_LLANA[s]}.`,
    `Modo general del router: ${e.modo === 'libre' ? 'libre' : 'Anthropic'}${e.auto_libre ? ' (pasa solo a libre si se acaban los créditos)' : ''}`,
  ]
  for (const n of NIVELES) {
    const filas = e.niveles[n.id] ?? []
    const listos = filas.filter(f => f.clave && !f.enfriado).length
    lineas.push(`${n.nombre} (pide ${n.pide}): ${primeroListo(filas)?.alias ?? 'ninguno listo'} · ${listos}/${filas.length} listos`)
  }
  const cuota = e.cuotas?.openrouter?.gratis_dia
  if (cuota) lineas.push(`OpenRouter gratis hoy: quedan ${cuota.remaining} de ${cuota.limit}`)
  if (e.nota) lineas.push(e.nota)

  return lineas.join('\n')
}

// ---------------------------------------------------------------------------- el mod

/** Lo que se añade al encargo de un agente que sale por un modelo gratis: estos modelos se saltan más las reglas
 * de formato, y un informe sin enlaces no le sirve al hilo para verificar. */
export const RECORDATORIO_LIBRE =
  '\n\nRecordatorio: cada dato que leas en la web va con el enlace completo (https://…) de esa página, y cada dato '
  + 'de un archivo, con su ruta. No inventes enlaces: si no lo leíste en la web, no pongas enlace. '
  + 'Si usaste la web, termina con una lista «Fuentes» de enlaces.'

/** Un modo free «tarea» que el hilo no apagó caduca solo a las 4 h. */
const CADUCA_FREE_MS = 4 * 60 * 60 * 1000
/** Los niveles que usa el modo free, en el orden en que se enseñan. */
const NIVELES_FREE = ['codigo', 'razonar', 'investigar', 'medio', 'rapido']

/**
 * El semáforo de sesión lee este fichero para no frenar los agentes que salen gratis (el usuario, 30-10: «el semáforo no puede
 * desactivar los agentes que sean free»). Copia sus reglas del reparto de este mod: si cambian aquí, cambiarlas en semaforo.py.
 */
const MODO_FREE_SEMAFORO = '__HOME__/.claude/semaforo/modo_free.json'

const anotarModoFree = async ($: EngineInterface, valor: { activo: boolean; ambito?: string; desde?: number }): Promise<void> => {
  try {
    await $.fs.write(MODO_FREE_SEMAFORO, `${JSON.stringify(valor)}\n`)
  } catch {
    // sin el fichero el semáforo trata a los agentes como de Claude: frena de más, nunca de menos
  }
}

/** true si el modo free reparte ahora; si era de una tarea y pasaron más de 4 h, lo apaga y da false. */
export const modoFreeActivo = async ($: EngineInterface): Promise<boolean> => {
  const m = await read($, modoFree)
  if (m === null) return false
  if (m.ambito === 'tarea' && (await $.clock.now()) - m.desde > CADUCA_FREE_MS) {
    await update($, modoFree, () => null)
    await anotarModoFree($, { activo: false })

    return false
  }

  return true
}

const resumenReparto = (r: Record<string, number>): string => {
  const partes = Object.entries(r).map(([nivel, n]) => `${n} a ${nivel}`)

  return partes.length === 0 ? 'ninguno todavía' : partes.join(', ')
}

/** Los 3 primeros modelos listos de cada nivel del modo free, una línea por nivel. */
const ordenNiveles = async ($: EngineInterface): Promise<string> => {
  const est = await refrescar($)
  if (est === null) return 'El router no responde: no sé qué modelo va primero.'

  return NIVELES_FREE.map(n => {
    const listos = (est.niveles?.[n] ?? []).filter(f => f.clave && !f.enfriado).slice(0, 3).map(f => f.alias)

    return `${n}: ${listos.join(', ') || 'ninguno listo'}`
  }).join('\n')
}

/** on, off o estado del modo free; lo usan la herramienta modo_free y /modelos free. */
export const ordenFree = async ($: EngineInterface, accion: string, ambito?: string): Promise<string> => {
  if (accion === 'on') {
    const a = ambito === 'sesion' || ambito === 'sesión' ? 'sesion' : 'tarea'
    const ahora = await $.clock.now()
    await update($, modoFree, () => ({ ambito: a, desde: ahora }))
    await anotarModoFree($, { activo: true, ambito: a, desde: ahora })
    await update($, repartoFree, () => ({}))
    const base = await $.env.get('ANTHROPIC_BASE_URL')
    const porRouter = base !== undefined && mismaUrl(base, urlActual) && (await routerVivo($))
    const aviso = porRouter ? '' : ' Ojo: esta sesión no pasa por el router, así que los agentes seguirán en Claude hasta /modelos aqui.'

    return `Modo free encendido (${a === 'sesion' ? 'toda la sesión' : 'esta tarea'}).${aviso}\n${await ordenNiveles($)}`
  }
  if (accion === 'off') {
    const r = await read($, repartoFree)
    await update($, modoFree, () => null)
    await anotarModoFree($, { activo: false })

    return `Modo free apagado. Agentes que salieron gratis: ${resumenReparto(r)}.`
  }
  const m = (await modoFreeActivo($)) ? await read($, modoFree) : null
  const cabeza = m === null
    ? 'Modo free apagado.'
    : `Modo free encendido (${m.ambito === 'sesion' ? 'toda la sesión' : 'esta tarea'}) desde hace ${Math.round(((await $.clock.now()) - m.desde) / 60000)} min.`

  return `${cabeza} Agentes que salieron gratis: ${resumenReparto(await read($, repartoFree))}.\n${await ordenNiveles($)}`
}

export const register: Register = on => {
  let autoAbrir = true
  // /modelos lo pidió una persona: el motor le da el asiento en línea más alto, así que se dibuja entero aunque no haya dock.
  let pedidoAMano = false
  let temporizador = false
  // El latido de la animación del panel vive en este registro: cada motor tiene el suyo.
  const anim: Animacion = { latido: null, hasta: 0 }

  on('session.start', async ($, e, next) => {
    const guardado = await $.store.get('autoAbrir')
    autoAbrir = guardado !== false

    // El comando va primero y las herramientas después, cada una por su cuenta: una sesión sin herramientas
    // (--tools "") rechaza el registro y eso no debe llevarse por delante el comando ni el panel.
    await $.command.register({
      name: 'modelos',
      description:
        'Panel de modelos gratis. /modelos [libre|anthropic|auto on|auto off|fijar <nivel> <modelo>|soltar <nivel>|estado|arrancar|cerrar]',
    })
    try {
      await $.tool.register({
        name: 'consultar',
        description:
          'Hace una pregunta o una tarea de solo texto a un modelo GRATIS que no es de Anthropic (DeepSeek, GPT-OSS, Nemotron, etc.) a través del router local, sin gastar créditos de Claude. Sirve para segundas opiniones, resúmenes, borradores y revisiones. No usa herramientas ni ve archivos: pásale todo el texto que necesite en "tarea". El texto sale a un tercero y los planes gratis pueden registrarlo: no envíes claves ni secretos. Elige la dificultad con "nivel" (dificil, medio o rapido) o un modelo concreto con "modelo".',
        inputSchema: {
          type: 'object',
          properties: {
            tarea: { type: 'string', description: 'La pregunta o el texto a resolver, completo.' },
            nivel: { type: 'string', enum: ['dificil', 'medio', 'rapido'], description: 'Dificultad: dificil, medio (por defecto) o rapido.' },
            modelo: { type: 'string', description: 'Alias de un modelo concreto del catálogo; manda sobre nivel.' },
            sistema: { type: 'string', description: 'Instrucciones de sistema opcionales.' },
            max_tokens: { type: 'integer', description: 'Tope de la respuesta (por defecto 2000).' },
          },
          required: ['tarea'],
        },
      })
    } catch {
      // sin herramientas en esta sesión
    }
    try {
      await $.tool.register({
        name: 'agente_libre',
        description:
          'Lanza un agente completo de Claude Code sobre un modelo GRATIS no-Anthropic (sesión aparte con claude-libre) y devuelve su respuesta final. Elige "nivel" según la dificultad: dificil, medio o rapido. Tarda minutos y los modelos gratis tienen límites diarios. AVISOS: es un modelo de un tercero que puede registrar lo que lea. Con permisos "lectura" (por defecto) solo tiene Read, Glob, Grep, WebFetch y WebSearch, pero aun así puede leer cualquier archivo de la carpeta y, si una web le inyecta instrucciones, mandar su contenido fuera: no lo uses en carpetas con secretos. Con permisos "edicion" también puede escribir archivos y ejecutar comandos (Bash) SIN pedir confirmación: solo para tareas acotadas y en carpetas de prueba.',
        inputSchema: {
          type: 'object',
          properties: {
            tarea: { type: 'string', description: 'Lo que debe hacer el agente, con todo el contexto necesario.' },
            nivel: { type: 'string', enum: ['dificil', 'medio', 'rapido'], description: 'Dificultad de la tarea (por defecto medio).' },
            permisos: { type: 'string', enum: ['lectura', 'edicion'], description: 'lectura (por defecto) o edicion.' },
            carpeta: { type: 'string', description: 'Carpeta de trabajo del agente (por defecto la actual).' },
            max_turnos: { type: 'integer', description: 'Máximo de vueltas (por defecto 12, tope 40).' },
          },
          required: ['tarea'],
        },
      })
    } catch {
      // sin herramientas en esta sesión
    }
    try {
      await $.tool.register({
        name: 'modo_free',
        description:
          'Enciende, apaga o consulta el modo free del mod modelos. Con él encendido, casi todos los subagentes salen por modelos GRATIS no-Anthropic según su tarea: constructor y código al nivel codigo; investigador al nivel investigar; revisor, probador, fiscal, abogado e intérprete al nivel razonar; Explore y el resto a medio; lo mecánico a rapido. El hilo principal, los agentes Plan y fork, y cualquier agente con model fable siguen en Claude. Lo usa la skill free. ambito "tarea" dura hasta apagarlo (o 4 h); "sesion", hasta apagarlo. "estado" dice si está encendido, cuántos agentes salieron por cada nivel y qué modelos van primero en cada nivel.',
        inputSchema: {
          type: 'object',
          properties: {
            accion: { type: 'string', enum: ['on', 'off', 'estado'] },
            ambito: { type: 'string', enum: ['tarea', 'sesion'], description: 'Solo con on; por defecto tarea.' },
          },
          required: ['accion'],
        },
      })
    } catch {
      // sin herramientas en esta sesión
    }

    void (async () => {
      // Esta misma sesión pasa por el router (arrancándolo si hace falta), salvo que el usuario dijera /modelos directo.
      try {
        const quiere = await quiereAqui($)
        if ((await conciliarRuta($, quiere)) === 'directa' && quiere && (await $.env.get('ANTHROPIC_BASE_URL')) === undefined) {
          if (await arrancarRouter($)) await conciliarRuta($, quiere)
        }
      } catch {
        // sin router la sesión sigue directa, como siempre
      }
      const s = await detectarSesion($)
      if (s.url !== null) urlActual = s.url
      await update($, sesion, () => s.sesion)
      const e2 = await refrescar($)
      await cargarListas($)
      if (s.sesion !== 'directa' && e2 !== null && autoAbrir) {
        try {
          if (!(await $.ui.panes()).some(p => p.id === PANEL)) await abrirPanel($, false)
        } catch {
          // /modelos lo abre a mano
        }
      }
    })()
    if (!temporizador) {
      temporizador = true
      $.clock.every(15000, () => {
        void refrescar($)
        // si el router volvió (o cayó), la sesión lo sigue sin esperar al próximo paso
        void quiereAqui($).then(q => conciliarRuta($, q)).catch(() => undefined)
      })
    }

    return next(e)
  })

  // Cada petición de la sesión: si el mod la llevó al router y el router cayó, esta petición ya sale directa; y un agente
  // gratis que se quedó sin router sigue en Sonnet en vez de mandar «libre/medio» a Anthropic.
  // Un agente freebuff u opencode nunca hace una petición a Claude: ni por este respaldo ni por el del motor, que tras un 429 del
  // router repite el paso con claude-sonnet (medido el 22-10 en peticiones.jsonl). El paso contesta solo, con el error.
  on('turn.step', async function* ($, e, next) {
    let paso = e
    let corte: string | null = null
    try {
      if (await read($, rutaMod)) await conciliarRuta($, await quiereAqui($))
    } catch {
      // la ruta se concilia en el próximo paso
    }
    try {
      const base = await $.env.get('ANTHROPIC_BASE_URL')
      const libre = e.model.startsWith('libre/')
      const sinBase = base === undefined || base === ''
      const soloGratis = e.agentId !== undefined && (!libre || sinBase) ? await tipoSoloGratis($, e.agentId) : null
      if (soloGratis !== null) corte = libre ? sinRouterDe(soloGratis) : sinModeloDe(soloGratis)
      else if (libre && sinBase) paso = { ...e, model: MODELO_RESPALDO }
    } catch {
      // la petición sigue como venía
    }
    if (corte !== null) {
      yield { kind: 'text', index: 0, text: corte }

      return { turnId: e.turnId, index: e.index, answer: corte, toolUses: [], stopReason: 'end_turn', usage: null }
    }

    return yield* next(paso)
  })

  // Reparto de agentes (después de cerebro): si la sesión pasa por el router, el agente sale por el modelo libre de su nivel.
  // freebuff y opencode salen siempre por libre/rapido; sin router (o si algo falla) se rechazan, nunca salen por Claude.
  on('agent.spawn', async ($, e, next) => {
    if (TIPOS_SOLO_GRATIS.includes(e.subagentType) && !e.fork) {
      const base = await $.env.get('ANTHROPIC_BASE_URL')
      if (base === undefined || base === '' || !mismaUrl(base, urlActual) || !(await routerVivo($))) {
        $.ui.log(sinRouterDe(e.subagentType))

        return { deny: sinRouterDe(e.subagentType) }
      }
      const r = await next({ ...e, model: NIVEL_FREEBUFF, prompt: `${e.prompt}${RECORDATORIO_LIBRE}` })
      if (r.agentId !== undefined) idsSoloGratis.set(r.agentId, e.subagentType)

      return r
    }
    const free = await modoFreeActivo($)
    if (e.fork || (free ? TIPOS_SIEMPRE_CLAUDE : TIPOS_CON_CLAUDE).includes(e.subagentType)) return next(e)
    const categoria = e.subagentType === 'Explore' || e.subagentType === 'investigador' ? null : await categoriaDeCerebro($, e.description)
    const nivel = nivelLibreDe(e.subagentType, categoria, e.model, free)
    if (nivel === null) return next(e)
    const base = await $.env.get('ANTHROPIC_BASE_URL')
    if (base === undefined || !mismaUrl(base, urlActual)) return next(e)
    if (!(await routerVivo($))) return next(e)
    if (free) await update($, repartoFree, r => ({ ...r, [nivel]: (r[nivel] ?? 0) + 1 }))

    return next({ ...e, model: nivel, prompt: `${e.prompt}${RECORDATORIO_LIBRE}` })
  }).catch(($, e, next) => (TIPOS_SOLO_GRATIS.includes(e.subagentType) ? { deny: sinRouterDe(e.subagentType) } : next(e)))

  on('command.run', { command: 'modelos' }, async ($, e) => {
    const pedido = e.args.trim().toLowerCase()
    const [orden = '', ...resto] = pedido.split(/\s+/)

    if (pedido === '' || pedido === 'abrir') {
      await refrescar($)
      await cargarListas($)
      pedidoAMano = true
      const puesto = await abrirPanel($, true)

      return {
        text: puesto
          ? 'Panel de modelos abierto: l, a y p cambian el modo; los números eligen; v alterna listas y niveles; Esc vuelve al chat.'
          : 'Panel de modelos pedido: aparece al ensanchar la terminal.',
      }
    }
    if (orden === 'cerrar') {
      await $.ui.close({ id: PANEL })

      return { text: 'Panel de modelos cerrado.' }
    }
    if (orden === 'directo' || orden === 'aqui' || orden === 'aquí') {
      const quiere = orden !== 'directo'
      await $.store.set('aqui', quiere)
      const ruta = await conciliarRuta($, quiere)
      if (ruta === 'ajena') return { text: 'Esta sesión va por otra pasarela (ANTHROPIC_BASE_URL); no la toco.' }
      if (quiere) {
        return {
          text: ruta === 'router'
            ? 'Esta sesión pasa ahora por el router: los agentes de buscar y leer salen gratis; el hilo, el código y la verificación siguen en Claude.'
            : `El router no responde en ${urlActual}; esta sesión sigue directa. Arráncalo con /modelos arrancar.`,
        }
      }

      return {
        text: ruta === 'router'
          ? 'Esta sesión la abrió claude-libre y va por el router desde el principio; para ir directa, ábrela con claude.'
          : 'Esta sesión va directa a tu cuenta de Claude. Lo recuerdo para las siguientes; /modelos aqui lo deshace.',
      }
    }
    if (orden === 'arrancar') {
      return { text: (await arrancarRouter($)) ? `Router vivo en ${urlActual}.` : 'No pude arrancar el router; prueba claude-libre --router en una terminal.' }
    }

    // El orden vive en el catálogo, así que se cambia aunque el router esté parado.
    if (orden === 'orden') {
      const cual = resto[0] ?? ''
      if (cual === 'potencia' || cual === 'fiable') return { text: await fijarOrden($, cual) }
      if (cual === 'estado') return { text: await textoOrden($) }

      return { text: usoOrden }
    }

    const est = await refrescar($)
    if (est === null) {
      return { text: `El router no está en marcha (${urlActual}). Arráncalo con /modelos arrancar o claude-libre --router.` }
    }
    if (orden === 'free') {
      const accion = resto[0] ?? 'estado'
      if (!['on', 'off', 'estado'].includes(accion)) return { text: 'Uso: /modelos free <on|off|estado> [tarea|sesion]' }

      return { text: await ordenFree($, accion, resto[1]) }
    }
    if (orden === 'estado') return { text: descripcionEstado(est, await read($, sesion)) }
    if (orden === 'libre' || orden === 'anthropic') {
      const error = await ordenar($, '/_libre/modo', { modo: orden })
      if (error !== null) return { text: `No pude cambiar el modo: ${error}` }

      return { text: orden === 'libre' ? 'Modo general libre: las sesiones híbridas van a modelos gratis.' : 'Modo general Anthropic: las sesiones híbridas van a tu cuenta de Claude.' }
    }
    if (orden === 'auto') {
      if (resto[0] !== 'on' && resto[0] !== 'off') return { text: 'Uso: /modelos auto on|off' }
      const quiere = resto[0] === 'on'
      const error = await ordenar($, '/_libre/auto', { auto: quiere })
      if (error !== null) return { text: `No pude cambiar el paso automático: ${error}` }

      return { text: quiere ? 'Si Anthropic dice que no quedan créditos, paso solo a modo libre.' : 'Ya no paso solo a modo libre.' }
    }
    if (orden === 'fijar') {
      const nivel = nivelDe(resto[0] ?? '')
      const modelo = resto[1] ?? ''
      if (nivel === undefined || modelo === '') return { text: usoFijar(est) }
      const validos = modelosDe(est, nivel)
      if (!validos.includes(modelo)) {
        return { text: `No conozco «${modelo}» en el nivel ${nombreNivel(nivel)}. Puedes elegir: ${validos.join(', ') || 'ninguno'}.` }
      }
      const error = await ordenar($, '/_libre/fijar', { nivel, modelo })
      if (error !== null) return { text: `No pude fijar ${modelo}: ${error}` }

      return { text: `${modelo} pasa a ser el primero del nivel ${nombreNivel(nivel)}.` }
    }
    if (orden === 'soltar') {
      const nivel = nivelDe(resto[0] ?? '')
      if (nivel === undefined) return { text: 'Uso: /modelos soltar <difícil|medio|fácil>' }
      const error = await ordenar($, '/_libre/fijar', { nivel, modelo: null })
      if (error !== null) return { text: `No pude soltar el nivel ${nombreNivel(nivel)}: ${error}` }

      return { text: `El nivel ${nombreNivel(nivel)} vuelve a su orden normal.` }
    }

    return { text: 'Uso: /modelos [libre|anthropic|auto on|auto off|fijar <nivel> <modelo>|soltar <nivel>|estado|arrancar|cerrar]' }
  })

  // ------------------------------------------------------------------------ herramientas para el modelo

  on('tool.call', { tool: 'mcp__modelos__consultar' }, async ($, e) => {
    const a = e as unknown as { tarea?: string; nivel?: string; modelo?: string; sistema?: string; max_tokens?: number }
    if (typeof a.tarea !== 'string' || a.tarea.trim() === '') return { deny: 'Falta el campo tarea.' }
    if ((await refrescar($)) === null && !(await arrancarRouter($))) {
      return { deny: 'El router de modelos libres no está en marcha y no pude arrancarlo.' }
    }
    const destino = a.modelo ?? a.nivel ?? 'medio'
    const r = await pedir($, '/v1/messages', {
      model: `libre/${destino}`,
      max_tokens: a.max_tokens ?? 2000,
      ...(a.sistema ? { system: a.sistema } : {}),
      messages: [{ role: 'user', content: a.tarea }],
    })
    if (!r.ok) return { deny: `El modelo gratis no contestó (${r.status}): ${corto(r.texto, 200)}` }
    const texto = textoDeMensaje(r.texto)
    const quien = `${r.cab['x-libre-modelo'] ?? '?'} (${r.cab['x-libre-proveedor'] ?? '?'})`

    return { result: `${texto === '' ? '(respuesta vacía)' : texto}\n\n— contestó ${quien}, nivel ${r.cab['x-libre-nivel'] || 'a mano'}` } as never
  }).catch(() => ({ deny: 'El mod de modelos falló al consultar al modelo gratis; mira /modelos estado.' }))

  on('tool.call', { tool: 'mcp__modelos__modo_free' }, async ($, e) => {
    const a = e as unknown as { accion?: string; ambito?: string }
    if (a.accion !== 'on' && a.accion !== 'off' && a.accion !== 'estado') return { deny: 'accion debe ser on, off o estado.' }

    return { result: await ordenFree($, a.accion, a.ambito) } as never
  }).catch(() => ({ deny: 'El mod de modelos falló con el modo free; mira /modelos estado.' }))

  on('tool.call', { tool: 'mcp__modelos__agente_libre' }, async ($, e) => {
    const a = e as unknown as { tarea?: string; nivel?: string; permisos?: string; carpeta?: string; max_turnos?: number }
    if (typeof a.tarea !== 'string' || a.tarea.trim() === '') return { deny: 'Falta el campo tarea.' }
    const nivel = a.nivel !== undefined && a.nivel in ALIAS_AGENTE ? a.nivel : 'medio'
    // --tools quita de verdad las herramientas que no van; --allowedTools solo añadiría permisos a las que quedan.
    const herramientas = a.permisos === 'edicion' ? HERRAMIENTAS_EDICION : HERRAMIENTAS_LECTURA
    const turnos = Math.min(Math.max(a.max_turnos ?? 12, 1), 40)
    // El texto lo escribe un modelo: si empezara por guion, claude lo leería como una opción suya.
    const tarea = a.tarea.trimStart().startsWith('-') ? `Tarea: ${a.tarea}` : a.tarea
    const argv = [
      'python', LANZADOR, '-p', tarea, '--model', ALIAS_AGENTE[nivel] ?? 'sonnet',
      '--tools', herramientas, '--allowedTools', herramientas, '--no-session-persistence', '--max-turns', String(turnos),
    ]
    try {
      const r = await $.process.run(argv, { ...(a.carpeta ? { cwd: a.carpeta } : {}), timeoutMs: 600_000 })
      if (r.exitCode !== 0) {
        return { deny: `El agente libre terminó con error (${r.exitCode}): ${corto(r.stderr || r.stdout, 400)}` }
      }
      const salida = r.stdout.trim()
      const cortada = salida.length > MAX_RESPUESTA ? `${salida.slice(0, MAX_RESPUESTA)}\n[recortado]` : salida

      return { result: `${cortada === '' ? '(sin respuesta)' : cortada}\n\n— agente libre, nivel ${nivel}, permisos ${a.permisos === 'edicion' ? 'edición' : 'lectura'}` } as never
    } catch (err) {
      return { deny: `No pude lanzar el agente libre: ${corto(String(err), 200)}` }
    }
  }).catch(() => ({ deny: 'El mod de modelos falló al lanzar el agente libre; mira /modelos estado.' }))

  // ------------------------------------------------------------------------ el panel

  on('ui.render', { component: 'Pane', requestId: PANEL }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    // Fuera de pantalla completa el panel no puede ir a la derecha: se pondría en medio, sobre el prompt. Una sola fila.
    if (e.props.placement === 'inline' && !pedidoAMano) {
      return <Text dimColor>Modelos · /modelos abre el panel completo (pantalla completa, ≥110 columnas)</Text>
    }
    const est = await read($, estado)
    const motivo = await read($, fallo)
    const v = await read($, vista)
    const sel = await read($, nivelSel)
    const categorias = await read($, listas)
    const catElegida = await read($, catSel)
    const clase = await read($, sesion)
    const fb = await read($, panelFb)
    const oc = await read($, panelOc)
    await read($, reloj)
    const ahora = await ahoraMs($)

    // una columna libre: una fila que llena justo bodyColumns puede desplazar el borde izquierdo en algunos terminales
    const ancho = Math.max(40, Number(e.props.bodyColumns) || 80) - 1
    const barrido = ahora <= anim.hasta

    /** La regla de todo el ancho: tenue y quieta en reposo; durante el barrido, un cometa de 8 celdas la recorre. */
    const regla = (acento: string) => {
      const pos = (Math.floor(ahora / 45) % (ancho + 8)) - 8
      const ini = Math.max(0, pos)
      const fin = Math.min(ancho, pos + 8)
      if (!barrido || fin <= ini) return <Text dimColor>{'─'.repeat(ancho)}</Text>

      return (
        <Box>
          {ini > 0 && <Text dimColor>{'─'.repeat(ini)}</Text>}
          <Text color={acento}>{'━'.repeat(fin - ini)}</Text>
          {fin < ancho && <Text dimColor>{'─'.repeat(ancho - fin)}</Text>}
        </Box>
      )
    }

    if (est === null) {
      return (
        <Box flexDirection="column">
          <Text bold color="warning">Router parado</Text>
          {regla('warning')}
          <Text>{corto(motivo ?? 'Todavía no he mirado.', ancho)}</Text>
          <Text dimColor>Arráncalo una vez y reparte entre los modelos gratis.</Text>
          <Box marginTop={1} columnGap={3}>
            <Button key="arrancar" plain hotkey="a" label="arrancar" onPress={() => pulsar($, anim, () => arrancarRouter($))} />
            <Button key="actualizar" plain hotkey="r" label="reintentar" onPress={() => pulsar($, anim, () => refrescar($))} />
          </Box>
        </Box>
      )
    }

    const libre = est.modo === 'libre'
    const acento = clase === 'libre' || (clase === 'router' && libre) ? 'success' : 'suggestion'
    const cuota = est.cuotas?.openrouter?.gratis_dia
    const nivel = NIVELES.find(n => n.id === sel) ?? NIVELES[0]
    const filasNivel = (nivel === undefined ? [] : est.niveles[nivel.id]) ?? []
    const cat = categorias === null ? undefined : (categorias.find(c => c.id === catElegida) ?? categorias[0])
    const cadenaCodigo = est.cadena?.codigo ?? []
    const filasCod = filasCodigo(cadenaCodigo, fb, est.fijados.codigo, oc)
    const modoFb = fb?.modo ?? 'off'
    const modoOc = oc?.modo ?? 'off'
    const orden = est.orden === 'potencia' ? 'potencia' : 'fiable'
    const interior = ancho - 4
    const largoMax = (textos: readonly string[]): number => textos.reduce((m, t) => Math.max(m, [...t].length), 0)

    // Línea de arriba: qué sesión es (palabra en el color de acento) a la izquierda; modo del router y cuota de OpenRouter, tenues, a la derecha.
    const cabeza =
      clase === 'libre'
        ? { palabra: 'GRATIS', contexto: 'claude-libre' }
        : clase === 'directa'
          ? { palabra: 'CLAUDE', contexto: 'tu cuenta' }
          : { palabra: libre ? 'GRATIS' : 'ANTHROPIC', contexto: 'por el router' }
    const modoRouter = `router ${libre ? 'libre' : 'Anthropic'}`
    const cuotaTxt = cuota ? `OR ${cuota.remaining}/${cuota.limit}` : ''
    const cuotaBaja = cuota ? cuota.remaining < 10 : false
    let verModo = true
    let verContexto = true
    const largoCabeza = (): number =>
      2 + cabeza.palabra.length + (verContexto ? 2 + cabeza.contexto.length : 0) + (verModo ? modoRouter.length + (cuotaTxt === '' ? 0 : 3) : 0) + cuotaTxt.length + 1
    if (largoCabeza() > ancho) verModo = false
    if (largoCabeza() > ancho) verContexto = false

    return (
      <Box flexDirection="column">
        <Box justifyContent="space-between">
          <Box>
            <Text bold color={acento}>{`● ${cabeza.palabra}`}</Text>
            {verContexto && <Text dimColor>{`  ${cabeza.contexto}`}</Text>}
          </Box>
          <Box>
            {verModo && <Text dimColor>{cuotaTxt === '' ? modoRouter : `${modoRouter} · `}</Text>}
            {cuotaTxt !== '' && (
              <Text color={cuotaBaja ? 'error' : undefined} dimColor={!cuotaBaja}>
                {cuotaTxt}
              </Text>
            )}
          </Box>
        </Box>
        {regla(acento)}
        <Box columnGap={3}>
          <Button key="modo-libre" plain hotkey="l" onPress={() => pulsar($, anim, () => ordenar($, '/_libre/modo', { modo: 'libre' }))}>
            <Text bold={libre} color={libre ? 'success' : undefined}>{libre ? 'libre ✓' : 'libre'}</Text>
          </Button>
          <Button key="modo-anthropic" plain hotkey="a" onPress={() => pulsar($, anim, () => ordenar($, '/_libre/modo', { modo: 'anthropic' }))}>
            <Text bold={!libre} color={libre ? undefined : 'suggestion'}>{libre ? 'Anthropic' : 'Anthropic ✓'}</Text>
          </Button>
          <Button key="auto" plain hotkey="p" onPress={() => pulsar($, anim, () => ordenar($, '/_libre/auto', { auto: !est.auto_libre }))}>
            <Text color={est.auto_libre ? 'success' : undefined} dimColor={!est.auto_libre}>{est.auto_libre ? 'auto sí' : 'auto no'}</Text>
          </Button>
        </Box>
        {est.nota !== '' && <Text color="warning">{corto(`⚠ ${est.nota}`, ancho)}</Text>}

        {v === 'niveles' ? (
          <Box flexDirection="column" marginTop={1}>
            <Text bold dimColor>NIVELES</Text>
            {NIVELES.map((n, i) => {
              const primero = primeroListo(est.niveles[n.id] ?? [])
              const elegido = nivel?.id === n.id
              const anchoAlias = Math.max(8, Math.min(26, ancho - 3 - 2 - 10 - 11))

              return (
                <Button key={`nivel-${n.id}`} plain hotkey={String(i + 1)} onPress={() => pulsar($, anim, () => update($, nivelSel, () => n.id))}>
                  <Text bold color={acento}>{elegido ? '▸ ' : '  '}</Text>
                  <Text bold={elegido}>{ajustar(n.nombre, 10)}</Text>
                  <Text color={primero === undefined ? 'error' : 'success'}>{ajustar(primero?.alias ?? '✗ ninguno listo', anchoAlias)}</Text>
                  <Text dimColor>{primero?.proveedor ?? ''}</Text>
                </Button>
              )
            })}
            {nivel !== undefined && filasNivel.length > 0 && (() => {
              // Columnas a la medida de lo que hay: el alias cede sitio al estado, que es lo que más importa.
              const provW = Math.min(10, Math.max(4, largoMax(filasNivel.map(f => f.proveedor))))
              const ctxW = Math.max(2, largoMax(filasNivel.map(f => etiquetaCtx(f.ctx))))
              const errW = Math.max(5, largoMax(filasNivel.map(f => `${f.ok}✓ ${f.err}✗`)))
              const estNecesita = Math.min(26, Math.max(8, largoMax(filasNivel.map(f => `${estiloEstado(f).glifo} ${textoEstado(f)}`))))
              const c = columnasFicha(interior, { aliasMax: largoMax(filasNivel.map(f => f.alias)), provW, ctxW, errW, estNecesita })

              return (
                <Box flexDirection="column" borderStyle="round" borderDimColor paddingX={1} width={ancho}>
                  {filasNivel.map((f, i) => {
                    const estilo = estiloEstado(f)

                    return (
                      <Button key={`m-${f.alias}`} plain onPress={() => pulsar($, anim, () => ordenar($, '/_libre/fijar', { nivel: nivel.id, modelo: f.fijado ? null : f.alias }))}>
                        <Text dimColor>{`${String(i + 1).padStart(2)} `}</Text>
                        <Text bold color={acento}>{`${f.fijado ? '★' : ' '} `}</Text>
                        <Text bold>{ajustar(f.alias, c.aliasW)}</Text>
                        <Text dimColor>
                          {` ${[ajustar(f.proveedor, c.provW), ...(c.conCtx ? [ajustar(etiquetaCtx(f.ctx), c.ctxW)] : []), ...(c.conErr ? [ajustar(`${f.ok}✓ ${f.err}✗`, c.errW)] : [])].join(' ')} `}
                        </Text>
                        <Text color={estilo.color}>{corto(`${estilo.glifo} ${textoEstado(f)}`, c.estW)}</Text>
                      </Button>
                    )
                  })}
                </Box>
              )
            })()}

            <Box flexDirection="column" marginTop={1}>
              <Box columnGap={2}>
                <Text bold dimColor>CÓDIGO</Text>
                <Text color="success">{corto(`→ ${quienVa(cadenaCodigo, fb, oc)}`, ancho - 8)}</Text>
              </Box>
              {(() => {
                // Una línea tenue: modos, horas de freebuff (o el spinner si las está mirando) y el orden; si no cabe, se va el orden y «siempre» pasa a «on».
                const mirando = fb?.mirando === true
                const horas = mirando ? ' mirando horas…' : textoHorasFb(fb)
                const largoHoras = [...horas].length + (mirando ? 1 : 0)
                const modosCon = (apretado: boolean): string =>
                  `freebuff ${apretado && modoFb === 'on' ? 'on' : NOMBRE_MODO[modoFb]} · opencode ${apretado && modoOc === 'on' ? 'on' : NOMBRE_MODO[modoOc]}`
                const modos = modosCon([...modosCon(false)].length + 3 + largoHoras > ancho)
                const conOrden = [...modos].length + 3 + largoHoras + 3 + `orden ${orden}`.length <= ancho

                return (
                  <Box>
                    <Text dimColor>{`${modos} · `}</Text>
                    {mirando && <Text color={acento}>{spinner(ahora)}</Text>}
                    <Text dimColor>{horas}</Text>
                    {conOrden && <Text dimColor>{` · orden ${orden}`}</Text>}
                  </Box>
                )
              })()}
              {(() => {
                const notaTxt = (n: number | null): string => (n === null ? '—' : n.toFixed(1))
                const estiloCod = (f: FilaCodigo): { glifo: string; color: string } =>
                  f.libre ? { glifo: '●', color: 'success' } : /^cobra|^sin clave/.test(f.estado) ? { glifo: '✗', color: 'error' } : { glifo: '◌', color: 'warning' }
                const estNecesita = Math.min(26, Math.max(8, largoMax(filasCod.map(f => `${estiloCod(f).glifo} ${f.estado}`))))
                const aliasW = Math.max(10, Math.min(28, largoMax(filasCod.map(f => f.id)), ancho - 20 - estNecesita))
                const estW = Math.max(6, ancho - 20 - aliasW)

                return filasCod.map((f, i) => {
                  const estilo = estiloCod(f)

                  return (
                    <Button
                      key={`c-${f.quien}-${f.id}`}
                      plain
                      onPress={() =>
                        pulsar($, anim, () =>
                          f.quien === 'router'
                            ? ordenar($, '/_libre/fijar', { nivel: 'codigo', modelo: f.fijado ? null : f.id })
                            : f.quien === 'freebuff'
                              ? escribirModoFb($, f.fijado ? 'auto' : 'on', f.fijado ? null : f.id)
                              : f.estado.startsWith('cobra') && !f.fijado
                                ? $.ui.toast('Ese modelo de opencode cobró; no se fija')
                                : escribirModoOc($, f.fijado ? 'auto' : 'on', f.fijado ? null : f.id),
                        )
                      }
                    >
                      <Text dimColor>{`${String(i + 1).padStart(2)} `}</Text>
                      <Text bold color={acento}>{`${f.fijado ? '★' : ' '} `}</Text>
                      <Text bold>{ajustar(f.id, aliasW)}</Text>
                      <Text dimColor>{` ${ajustar(f.quien, 8)} ${notaTxt(f.nota).padStart(4)} `}</Text>
                      <Text color={estilo.color}>{corto(`${estilo.glifo} ${f.estado}`, estW)}</Text>
                    </Button>
                  )
                })
              })()}
              {(() => {
                // Con sitio, cada botón de modo dice a qué pasa («freebuff auto→siempre»); si no, solo su nombre.
                const otroOrden = orden === 'potencia' ? 'fiable' : 'potencia'
                const largaFb = `freebuff ${NOMBRE_MODO[modoFb]}→${NOMBRE_MODO[SIGUIENTE_MODO[modoFb]]}`
                const largaOc = `opencode ${NOMBRE_MODO[modoOc]}→${NOMBRE_MODO[SIGUIENTE_MODO[modoOc]]}`
                const cabeLargo = largaFb.length + largaOc.length + 'horas'.length + 'orden'.length + 4 * 3 + 3 * 3 <= ancho

                return (
                  <Box columnGap={3}>
                    <Button key="fb-modo" plain hotkey="f" label={cabeLargo ? largaFb : 'freebuff'} onPress={() => pulsar($, anim, () => escribirModoFb($, SIGUIENTE_MODO[modoFb], null))} />
                    <Button key="oc-modo" plain hotkey="k" label={cabeLargo ? largaOc : 'opencode'} onPress={() => pulsar($, anim, () => escribirModoOc($, SIGUIENTE_MODO[modoOc], null))} />
                    <Button key="fb-horas" plain hotkey="h" label="horas" onPress={() => pulsar($, anim, () => mirarHorasFb($))} />
                    <Button key="orden" plain hotkey="o" label="orden" onPress={() => pulsar($, anim, () => cambiarOrden($, otroOrden))} />
                  </Box>
                )
              })()}
            </Box>
          </Box>
        ) : (
          <Box flexDirection="column" marginTop={1}>
            <Text bold dimColor>LISTAS</Text>
            {categorias === null ? (
              <Text dimColor>Sin listas todavía.</Text>
            ) : (
              <Box flexDirection="column">
                {categorias.map((c, i) => (
                  <Button key={`cat-${c.id}`} plain hotkey={TECLAS_LISTAS[i] ?? '9'} onPress={() => pulsar($, anim, () => update($, catSel, () => c.id))}>
                    <Text bold color={acento}>{cat?.id === c.id ? '▸ ' : '  '}</Text>
                    <Text bold={cat?.id === c.id}>{corto(c.titulo, ancho - 8)}</Text>
                  </Button>
                ))}
                {cat !== undefined && (() => {
                  // modelo y puntuación toman lo que necesitan; lo que sobra es para «gratis: …»
                  const textosGratis = cat.filas.map(f => (f.gratis_ahora.length > 0 ? textoGratis(f.gratis_ahora) : 'de pago'))
                  const resto = interior - 4 - 2
                  const puntW = Math.min(17, largoMax(cat.filas.map(f => f.puntuacion)))
                  const gratisNec = Math.min(26, Math.max(7, largoMax(textosGratis)))
                  const modeloW = Math.max(16, Math.min(26, largoMax(cat.filas.map(f => f.modelo)), resto - puntW - gratisNec))
                  const gratisW = Math.max(7, resto - modeloW - puntW)

                  return (
                    <Box flexDirection="column" borderStyle="round" borderDimColor paddingX={1} width={ancho}>
                      <Text bold>{corto(cat.titulo, interior)}</Text>
                      <Text wrap="wrap">{corto(cat.para_que_sirve, interior * 2 - 2)}</Text>
                      {cat.filas.map((f, i) => (
                        <Box key={`fila-${cat.id}-${f.puesto}`}>
                          <Text dimColor>{`${String(f.puesto).padStart(2)}. `}</Text>
                          <Text bold>{ajustar(f.modelo, modeloW)}</Text>
                          <Text>{` ${ajustar(f.puntuacion, puntW)} `}</Text>
                          <Text color={f.gratis_ahora.length > 0 ? 'success' : undefined} dimColor={f.gratis_ahora.length === 0}>
                            {corto(textosGratis[i] ?? '', gratisW)}
                          </Text>
                        </Box>
                      ))}
                      <Text dimColor>{lineaMedida(cat, interior)}</Text>
                    </Box>
                  )
                })()}
              </Box>
            )}
          </Box>
        )}

        <Box marginTop={1} columnGap={3}>
          <Button
            key="vista"
            plain
            hotkey="v"
            label={v === 'niveles' ? 'listas' : 'quién hace qué'}
            onPress={() => pulsar($, anim, () => update($, vista, x => (x === 'niveles' ? 'listas' : 'niveles')))}
          />
          <Button key="actualizar" plain hotkey="r" label="actualizar" onPress={() => pulsar($, anim, () => refrescar($))} />
          <Button key="web" plain hotkey="w" label="web" onPress={() => abrirWeb($)} />
        </Box>
      </Box>
    )
  })
}
