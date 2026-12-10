import { atom, read, update } from 'claude-code'
import type { AgentSpawnInput, EngineInterface, Register } from 'claude-code'

import type { Veredicto } from '../types'
import { alArrancar, comandoConsola, HERRAMIENTA_MCP, leerResultado, lineaPestana, nuevoCtx, PANE_ID, permitido, pintarPestana, seccionPrompt, sinPrefijo } from './consola'
import type { Respuesta } from './consola'

// la lista blanca vive en consola.tsx (la consola también decide con ella si «on <x>» es una orden o un mensaje)
export { permitido } from './consola'

/**
 * La opción opencode (el usuario, 25-10): con /opencode on, los agentes de código los hace el agente `opencode` (definido en
 * ~/.claude/agents/opencode.md), que maneja opencode con modelos de 0 $ por el router gratis en libre/rapido. Sin router,
 * el agente sale como venía y se avisa una vez. Por defecto apagado (sin ~/.opencode-mod/modo.json = off).
 */
export const URL_ROUTER = 'http://127.0.0.1:8795'
const RAIZ = '__MOTOR__'
export const OC_PY = `${RAIZ}/opencode/oc.py`
export const LINEA_ON = 'opencode on'
export const AVISO_SIN_ROUTER = 'opencode apagado para este agente: sin router'
export const POTENCIA_JSON = `${RAIZ}/listas/potencia.json`
/** El modo y el modelo fijado de opencode, compartidos con el panel de /modelos y con el mod freebuff. */
export const AJUSTES_JSON = '__HOME__/.opencode-mod/modo.json'
export const DISPONIBLES_JSON = '__HOME__/.opencode-mod/disponibles.json'
/** El modo de freebuff: si está en on y opencode no, opencode cede. */
export const FREEBUFF_JSON = '__HOME__/.freebuff/modo.json'
const TIPO_OPENCODE = 'opencode'
export const SIN_ROUTER_LECTOR = 'opencode necesita el router de modelos gratis para su lector (va por libre/rapido); /modelos arrancar y vuelve a lanzarlo. No sale por tu cuenta de Claude.'
const NIVEL_OPENCODE = 'libre/rapido'
const USO = 'Uso: /opencode on [modelo]|off|auto|estado|probar'
/** La nota de código con la que se compara: la de Terminal-Bench en listas/potencia.json. */
const CATEGORIA_CODIGO = 'codigo-agentes'
/** Un modelo que falló hace menos de esto se salta en auto (igual que OC_ENFRIAR_H por defecto en oc.py). */
export const ENFRIAR_MS = 3 * 3_600_000

type Modo = 'on' | 'off' | 'auto'

// cuántos agentes mandó este mod a opencode en esta sesión, y si ya avisó de que falta el router
const mandados = atom({ plugin: 'opencode', key: 'mandados' } as const, 0)
const avisado = atom({ plugin: 'opencode', key: 'avisado' } as const, false)
const ultimo = atom({ plugin: 'opencode', key: 'veredicto' } as const, null as Veredicto | null)
const CEREBRO_HISTORIAL = { plugin: 'cerebro', key: 'historial' } as const

/** Las categorías de cerebro que son código: un general-purpose con una de estas va a opencode. */
const CATEGORIAS_CODIGO = ['codigo', 'codigo_largo']

// ---------------------------------------------------------------------------- piezas

type Ajustes = { modo: Modo; modelo: string | null }

const esModo = (m: unknown): m is Modo => m === 'on' || m === 'off' || m === 'auto'

/** El archivo compartido, o null si no está o no se entiende. */
const leerAjustes = async ($: EngineInterface): Promise<Ajustes | null> => {
  try {
    const j = JSON.parse(String(await $.fs.read(AJUSTES_JSON))) as { modo?: unknown; modelo?: unknown }
    if (!esModo(j.modo)) return null

    return { modo: j.modo, modelo: typeof j.modelo === 'string' && j.modelo !== '' ? j.modelo : null }
  } catch {
    return null
  }
}

/** Lo que el usuario eligió con /opencode o en el panel de /modelos. Sin archivo, apagado. */
const ajustesActuales = async ($: EngineInterface): Promise<Ajustes> => (await leerAjustes($)) ?? { modo: 'off', modelo: null }

/** freebuff está en on (archivo de su mod). Cualquier fallo cuenta como no. */
const freebuffEncendido = async ($: EngineInterface): Promise<boolean> => {
  try {
    return (JSON.parse(String(await $.fs.read(FREEBUFF_JSON))) as { modo?: unknown }).modo === 'on'
  } catch {
    return false
  }
}

const mismaUrl = (a: string, b: string): boolean => {
  const limpia = (u: string): string => u.trim().replace(/\/+$/, '').replace('localhost', '127.0.0.1').toLowerCase()

  return limpia(a) === limpia(b)
}

/** El router contesta de verdad y es el nuestro (app «modelos-libres»); espera ~1 s. */
const routerVivo = async ($: EngineInterface): Promise<boolean> => {
  const pedir = $.http.fetch(`${URL_ROUTER}/_libre/salud`).catch(() => null)
  const r = await Promise.race([pedir, $.clock.sleep(1000).then(() => null)])
  if (r === null || !r.ok) return false
  try {
    return (JSON.parse(r.text) as { app?: string }).app === 'modelos-libres'
  } catch {
    return false
  }
}

/** La sesión pasa por el router local y el router responde: solo así un agente puede salir por libre/rapido. */
const hayRouter = async ($: EngineInterface): Promise<boolean> => {
  const base = await $.env.get('ANTHROPIC_BASE_URL')
  if (base === undefined || !mismaUrl(base, URL_ROUTER)) return false

  return routerVivo($)
}

/** Igual que cerebro guarda el texto de una asignación (corto de 40), para emparejar la descripción con su fila. */
const claveCerebro = (descripcion: string): string => {
  const una = descripcion.replace(/\s+/g, ' ').trim()

  return una.length > 40 ? `${una.slice(0, 39)}…` : una
}

/** Categoría que cerebro anotó para este agente (la última fila con el mismo texto); null si no hay. */
const categoriaDeCerebro = async ($: EngineInterface, descripcion: string): Promise<string | null> => {
  try {
    const lista = (await $.state.get(CEREBRO_HISTORIAL)).value
    if (!Array.isArray(lista)) return null
    const clave = claveCerebro(descripcion)
    for (let i = lista.length - 1; i >= 0; i--) {
      const fila = lista[i] as { quien?: unknown; texto?: unknown; categoria?: unknown }
      if (fila.quien === 'agente' && fila.texto === clave && typeof fila.categoria === 'string') return fila.categoria
    }
  } catch {
    // sin cerebro: no se sabe si es de código
  }

  return null
}

/** Si este agente es de los que hace opencode: constructor siempre; general-purpose solo si cerebro lo anotó como código. */
const esDeCodigo = async ($: EngineInterface, e: AgentSpawnInput): Promise<boolean> => {
  if (e.fork || e.subagentType === 'fork' || e.subagentType === 'Plan' || e.subagentType === TIPO_OPENCODE || e.subagentType === 'freebuff') return false
  if (e.model !== undefined && e.model.toLowerCase().includes('fable')) return false
  if (e.subagentType === 'constructor') return true
  if (e.subagentType !== 'general-purpose') return false

  return CATEGORIAS_CODIGO.includes((await categoriaDeCerebro($, e.description)) ?? '')
}

// Solo «on» deja línea (lo enciende el usuario a mano); el modo auto no pinta nada.
const lineaEstado = ($: EngineInterface, modo: Modo): void =>
  $.ui.status(modo === 'on' ? LINEA_ON : undefined)

// ---------------------------------------------------------------------------- modo auto: el más potente gana

type Candidato = { id: string | null; nota: number | null }
type FilaPotencia = { notas?: Record<string, number | null>; nombre_opencode?: string }
type Disponible = { ok?: unknown; ts?: unknown; motivo?: unknown }

/** Para comparar, sin nota publicada cuenta como -1 (pierde contra cualquier nota). */
const peso = (nota: number | null): number => (nota === null ? -1 : nota)

/** El primer modelo LISTO de la cadena de código del router (ya ordenada por el router), con su nota. */
export const mejorDelRouter = async ($: EngineInterface): Promise<Candidato> => {
  try {
    const r = await $.http.fetch(`${URL_ROUTER}/_libre/estado`)
    if (!r.ok) return { id: null, nota: null }
    const est = JSON.parse(r.text) as { cadena?: Record<string, { id?: string; nota?: number | null; estado?: string }[]> }
    const fila = (est.cadena?.codigo ?? []).find(f => f.estado === 'listo')
    if (fila === undefined) return { id: null, nota: null }

    return { id: fila.id ?? null, nota: typeof fila.nota === 'number' ? fila.nota : null }
  } catch {
    return { id: null, nota: null }
  }
}

/** Lo que oc.py apuntó de cada modelo; vacío si no hay archivo (nada probado = nada enfriado). */
const leerDisponibles = async ($: EngineInterface): Promise<Record<string, Disponible>> => {
  try {
    const d = JSON.parse(String(await $.fs.read(DISPONIBLES_JSON))) as unknown

    return d !== null && typeof d === 'object' ? (d as Record<string, Disponible>) : {}
  } catch {
    return {}
  }
}

/** El modelo de opencode con más nota de código que no esté enfriado (falló hace menos de 3 h). */
export const mejorDeOpencode = async ($: EngineInterface): Promise<Candidato & { nombre: string | null }> => {
  try {
    const p = JSON.parse(String(await $.fs.read(POTENCIA_JSON))) as { modelos?: Record<string, FilaPotencia> }
    const disp = await leerDisponibles($)
    const ahora = await $.clock.now()
    let mejor: Candidato & { nombre: string | null } = { id: null, nota: null, nombre: null }
    for (const [id, m] of Object.entries(p.modelos ?? {})) {
      if (!id.startsWith('oc:') || typeof m.nombre_opencode !== 'string') continue
      const d = disp[m.nombre_opencode]
      if (d !== undefined && d.ok === false && d.motivo === 'cobra') continue // cobró: fuera para siempre (hasta un `probar` o borrarlo a mano)
      if (d !== undefined && d.ok === false && typeof d.ts === 'number' && ahora - d.ts < ENFRIAR_MS) continue
      const nota = m.notas?.[CATEGORIA_CODIGO] ?? null
      if (mejor.id === null || peso(nota) > peso(mejor.nota)) mejor = { id, nota, nombre: m.nombre_opencode }
    }

    return mejor
  } catch {
    return { id: null, nota: null, nombre: null }
  }
}

/** Decide quién hace este agente de código: opencode solo si su mejor modelo tiene MÁS nota que el mejor libre del router. */
const decidir = async ($: EngineInterface): Promise<Veredicto> => {
  const router = await mejorDelRouter($)
  const oc = await mejorDeOpencode($)
  const gana = oc.nombre !== null && peso(oc.nota) > peso(router.nota)
  const v: Veredicto = {
    quien: gana ? 'opencode' : 'router',
    nota_router: router.nota,
    modelo_router: router.id,
    nota_opencode: oc.nota,
    modelo_opencode: oc.nombre,
  }
  await update($, ultimo, () => v)

  return v
}

const textoVeredicto = (v: Veredicto | null): string => {
  if (v === null) return 'Modo auto: aún no ha decidido ningún agente.'
  const nota = (n: number | null): string => (n === null ? 'sin nota' : String(n))

  return `Último en auto: ${v.quien} (router ${v.modelo_router ?? 'ninguno libre'} ${nota(v.nota_router)} · opencode ${v.modelo_opencode ?? 'ninguno'} ${nota(v.nota_opencode)}).`
}

const guardarAjustes = async ($: EngineInterface, a: Ajustes): Promise<void> => {
  try {
    await $.fs.write(AJUSTES_JSON, `${JSON.stringify(a)}\n`)
  } catch {
    // sin el archivo no hay modo: se dice en la respuesta del comando
    throw new Error('no se pudo escribir el modo')
  }
}

/** Lo que hace /opencode con un texto: el hook command.run y el campo de la pestaña llaman a esto (el campo no pasa por $.command.run). */
export async function atenderComando($: EngineInterface, ctx: ReturnType<typeof nuevoCtx>, e: { args: string; presentation?: { columns?: number } }): Promise<Respuesta> {
  const deConsola = await comandoConsola($, ctx, e.args, e.presentation?.columns)
  if (deConsola !== null) return deConsola
  const partes = e.args.trim().split(/\s+/).filter(p => p !== '')
  const orden = (partes[0] ?? '').toLowerCase()

  if (orden === 'on' || orden === 'off' || orden === 'auto') {
    // «on <modelo>» fija el modelo (el nombre tal cual, p. ej. opencode/glm-5.3-flash-free); el resto lo pone en auto dentro de oc.py
    const modelo = orden === 'on' && partes.length > 1 ? partes.slice(1).join(' ') : null
    if (modelo !== null && !permitido(modelo)) return { text: `«${modelo}» está fuera de la lista blanca (solo modelos de 0 $: -free, :free, big-pickle o ollama gratis). No cambié el modo.` }
    try {
      await guardarAjustes($, { modo: orden, modelo })
    } catch {
      return { text: 'No pude escribir ~/.opencode-mod/modo.json: el modo no cambió.' }
    }
    lineaEstado($, orden)
    const textos: Record<Modo, string> = {
      on: `opencode encendido: los agentes de código (constructor) los hará opencode en ${NIVEL_OPENCODE}${modelo === null ? ' (modelo: auto)' : ` con ${modelo}`}, solo si la sesión pasa por el router (${URL_ROUTER}). Apágalo con /opencode off.`,
      auto: 'opencode en automático: cada agente de código lo hace el más potente entre el mejor modelo libre del router y el mejor de opencode que no esté enfriado.',
      off: 'opencode apagado: los agentes salen como siempre.',
    }

    return { text: sinPrefijo(textos[orden]) }
  }
  if (orden === 'estado') {
    const n = await read($, mandados)
    const { modo, modelo } = await ajustesActuales($)
    const mejor = await mejorDeOpencode($)
    const lineas = [
      `opencode ${modo === 'on' ? 'encendido' : modo === 'auto' ? 'en automático' : 'apagado'}${modo === 'on' && modelo !== null ? ` (fijado: ${modelo})` : ''}.`,
      `Mejor modelo disponible: ${mejor.nombre === null ? 'ninguno' : `${mejor.nombre} (nota ${mejor.nota === null ? 'sin nota' : mejor.nota})`}.`,
      `Esta sesión mandó ${n} ${n === 1 ? 'agente' : 'agentes'} a opencode.`,
      ...(modo === 'auto' ? [textoVeredicto(await read($, ultimo))] : []),
      await lineaPestana($),
    ]

    return { text: sinPrefijo(lineas.join('\n')) }
  }
  if (orden === 'probar') {
    try {
      // oc.py probar --fondo se lanza aparte y vuelve al momento; los resultados quedan en disponibles.json
      const r = await $.process.run(['python', OC_PY, 'probar', '--fondo'], { timeoutMs: 30_000 })
      if (r.exitCode !== 0) return { text: 'oc.py probar no arrancó.' }

      return { text: 'Probando los modelos gratis de opencode en segundo plano; mira /opencode estado en unos minutos.' }
    } catch {
      return { text: 'oc.py probar no arrancó.' }
    }
  }

  return { text: USO }
}

// ---------------------------------------------------------------------------- el mod

export const register: Register = on => {
  // la consola lateral: el reloj de seguimiento es de este register (uno por sesión)
  const ctx = nuevoCtx()

  on('ui.render', { component: 'Pane', requestId: PANE_ID }, ($, e) => pintarPestana($, e, ctx))

  on('tool.call', { tool: HERRAMIENTA_MCP }, async ($, e) => leerResultado($, (e as unknown as { ultimos?: unknown }).ultimos))

  on('prompt.compose', async ($, e, next) => {
    const r = await next(e)

    return { sections: [...r.sections, seccionPrompt()] }
  })

  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'opencode',
      description: 'Manda un encargo a opencode (gratis, 0 $) en su pestaña; /opencode a secas la abre. También: on [modelo]|off|auto|estado|probar|nuevo|cerrar|cd <ruta>|modelo <nombre>',
      argumentHint: '[encargo] | on|off|auto|estado|probar|nuevo|cerrar|cd <ruta>|modelo <nombre>',
      immediate: true,
    })
    try {
      lineaEstado($, (await ajustesActuales($)).modo)
    } catch {
      // sin archivo: la línea se queda como estaba
    }
    await alArrancar($, ctx)

    return next(e)
  })

  on('command.run', { command: 'opencode' }, ($, e) => atenderComando($, ctx, e))

  // Encendido: un agente de código pasa al agente opencode en libre/rapido, con el prompt entero, si hay router.
  // Auto: igual, pero solo si el mejor modelo de opencode no enfriado tiene más nota que el mejor libre del router.
  on('agent.spawn', async ($, e, next) => {
    // el agente opencode lanzado directo (haiku nominal) nunca sale por Claude, con opencode encendido o no
    if (e.subagentType === TIPO_OPENCODE && !e.fork) {
      if (!(await hayRouter($))) return { deny: SIN_ROUTER_LECTOR }

      return next(e.model !== undefined && e.model.startsWith('libre/') ? e : { ...e, model: NIVEL_OPENCODE })
    }
    const { modo, modelo } = await ajustesActuales($)
    // el panel de /modelos pudo cambiar el modo: la línea se pone al día aquí
    lineaEstado($, modo)
    if (modo === 'off') return next(e)
    // freebuff en on y opencode no: cede
    if (modo !== 'on' && (await freebuffEncendido($))) return next(e)
    if (!(await esDeCodigo($, e))) return next(e)
    if (!(await hayRouter($))) {
      if (!(await read($, avisado))) {
        await update($, avisado, () => true)
        $.ui.notice(e.tool_use_id, AVISO_SIN_ROUTER)
      }

      return next(e)
    }
    let elegido = modelo ?? 'auto'
    if (modo === 'auto') {
      const v = await decidir($)
      if (v.quien === 'router' || v.modelo_opencode === null) return next(e)
      elegido = 'auto' // el veredicto solo decide quién; oc.py elige el mejor no enfriado y conserva el respaldo
    }
    await update($, mandados, n => n + 1)

    return next({ ...e, subagentType: TIPO_OPENCODE, model: NIVEL_OPENCODE, prompt: `Modelo: ${elegido}\n\n${e.prompt}` })
  }).catch(($, e, next) => (e.subagentType === TIPO_OPENCODE && !e.fork ? { deny: SIN_ROUTER_LECTOR } : next(e)))
}
