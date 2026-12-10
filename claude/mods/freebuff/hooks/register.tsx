import { atom, read, update } from 'claude-code'
import type { AgentSpawnInput, EngineInterface, Register } from 'claude-code'

import type { Horas, Veredicto } from '../types'
import { alArrancar, comandoConsola, HERRAMIENTA_MCP, leerResultado, lineaPestana, modeloConocido, nuevoCtx, PANE_ID, pintarPestana, seccionPrompt, sinPrefijo } from './consola'
import type { Respuesta } from './consola'

/**
 * La opción freebuff (el usuario, 22-10: «añadir otra opción que sería que usaras tú freebuff para tareas»): con /freebuff on,
 * los agentes de código los hace el agente `freebuff` (definido en ~/.claude/agents/freebuff.md), que maneja el freebuff
 * real por el router gratis en libre/rapido. Sin router, el agente sale como venía y se avisa una vez. Apagado no toca nada.
 */
export const URL_ROUTER = 'http://127.0.0.1:8795'
const RAIZ = '__MOTOR__'
export const FB_PY = `${RAIZ}/freebuff/fb.py`
export const LINEA_ON = 'freebuff on'
export const AVISO_SIN_ROUTER = 'freebuff apagado para este agente: sin router'
export const POTENCIA_JSON = `${RAIZ}/listas/potencia.json`
/** El modo y el modelo fijado de freebuff, compartidos con el panel de /modelos, que también los cambia. */
export const AJUSTES_JSON = '__HOME__/.freebuff/modo.json'
/** El modo de opencode, que freebuff solo lee para ceder. */
export const OPENCODE_JSON = '__HOME__/.opencode-mod/modo.json'
const TIPO_FREEBUFF = 'freebuff'
const NIVEL_FREEBUFF = 'libre/rapido'
const USO = 'Uso: /freebuff on [modelo]|off|auto|estado'
/** La nota de código con la que se compara: la de Terminal-Bench en listas/potencia.json. */
const CATEGORIA_CODIGO = 'codigo-agentes'
/** Cuánto vale una lectura de horas de fb.py estado (abre freebuff unos segundos: no en cada agente). */
export const HORAS_VALEN_MS = 10 * 60_000

type Modo = 'on' | 'off' | 'auto'

// cuántos agentes mandó este mod a freebuff en esta sesión, y si ya avisó de que falta el router
const mandados = atom({ plugin: 'freebuff', key: 'mandados' } as const, 0)
const avisado = atom({ plugin: 'freebuff', key: 'avisado' } as const, false)
const horasLeidas = atom({ plugin: 'freebuff', key: 'horas' } as const, null as Horas | null)
const ultimo = atom({ plugin: 'freebuff', key: 'veredicto' } as const, null as Veredicto | null)
const CEREBRO_HISTORIAL = { plugin: 'cerebro', key: 'historial' } as const

/** Las categorías de cerebro que son código: un general-purpose con una de estas va a freebuff. */
const CATEGORIAS_CODIGO = ['codigo', 'codigo_largo']

// ---------------------------------------------------------------------------- piezas

type Ajustes = { modo: Modo; modelo: string | null }

const esModo = (m: unknown): m is Modo => m === 'on' || m === 'off' || m === 'auto'

/** El archivo compartido con el panel de /modelos, o null si no está o no se entiende. */
const leerAjustes = async ($: EngineInterface): Promise<Ajustes | null> => {
  try {
    const j = JSON.parse(String(await $.fs.read(AJUSTES_JSON))) as { modo?: unknown; modelo?: unknown }
    if (!esModo(j.modo)) return null

    return { modo: j.modo, modelo: typeof j.modelo === 'string' && j.modelo !== '' ? j.modelo : null }
  } catch {
    return null
  }
}

/**
 * Lo que el usuario eligió con /freebuff on|off|auto o en el panel de /modelos. Manda el archivo compartido; sin él, el
 * almacén de este mod (por defecto, apagado; `encendido` es el nombre de antes de auto).
 */
const ajustesActuales = async ($: EngineInterface): Promise<Ajustes> => {
  const a = await leerAjustes($)
  if (a !== null) return a
  const m = await $.store.get('modo')
  if (esModo(m)) return { modo: m, modelo: null }

  return { modo: (await $.store.get('encendido')) === true ? 'on' : 'off', modelo: null }
}

/** El modo de opencode (archivo de su mod): si está en on y freebuff no, freebuff cede. Cualquier fallo cuenta como no. */
const opencodeEncendido = async ($: EngineInterface): Promise<boolean> => {
  try {
    return (JSON.parse(String(await $.fs.read(OPENCODE_JSON))) as { modo?: unknown }).modo === 'on'
  } catch {
    return false
  }
}

const modoActual = async ($: EngineInterface): Promise<Modo> => (await ajustesActuales($)).modo

const encendido = async ($: EngineInterface): Promise<boolean> => (await modoActual($)) === 'on'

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

/** Si este agente es de los que hace freebuff: constructor siempre; general-purpose solo si cerebro lo anotó como código. */
const esDeCodigo = async ($: EngineInterface, e: AgentSpawnInput): Promise<boolean> => {
  if (e.fork || e.subagentType === 'fork' || e.subagentType === 'Plan' || e.subagentType === TIPO_FREEBUFF) return false
  if (e.model !== undefined && e.model.toLowerCase().includes('fable')) return false
  if (e.subagentType === 'constructor') return true
  if (e.subagentType !== 'general-purpose') return false

  return CATEGORIAS_CODIGO.includes((await categoriaDeCerebro($, e.description)) ?? '')
}

// Solo «on» deja línea: es lo que el usuario enciende a mano. El modo auto (el de fábrica) no pinta nada.
const lineaEstado = ($: EngineInterface, modo: Modo): void =>
  $.ui.status(modo === 'on' ? LINEA_ON : undefined)

// ---------------------------------------------------------------------------- modo auto: el más potente gana

type Candidato = { id: string | null; nota: number | null }
type FilaPotencia = { notas?: Record<string, number | null>; nombre_freebuff?: string; multiplicador?: number }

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

/** Horas de freebuff que quedan: la lectura guardada si tiene menos de 10 min; si no, `fb.py estado`. Sin lectura, 0. */
export const horasFreebuff = async ($: EngineInterface): Promise<number> => {
  const ahora = await $.clock.now()
  const guardada = await read($, horasLeidas)
  if (guardada !== null && ahora - guardada.leido < HORAS_VALEN_MS) return guardada.horas
  let horas = 0
  try {
    const r = await $.process.run(['python', FB_PY, 'estado'], { timeoutMs: 120_000 })
    const h = (JSON.parse(r.stdout) as { horas_restantes?: unknown }).horas_restantes
    if (r.exitCode === 0 && typeof h === 'number') horas = h
  } catch {
    // fb.py no contestó: freebuff cuenta como sin horas
  }
  await update($, horasLeidas, () => ({ horas, leido: ahora }))

  return horas
}

/** El modelo de freebuff con más nota de código que cabe en las horas (multiplicador 0 cabe siempre). */
export const mejorDeFreebuff = async ($: EngineInterface, horas: number): Promise<Candidato & { nombre: string | null }> => {
  try {
    const p = JSON.parse(String(await $.fs.read(POTENCIA_JSON))) as { modelos?: Record<string, FilaPotencia> }
    let mejor: Candidato & { nombre: string | null } = { id: null, nota: null, nombre: null }
    for (const [id, m] of Object.entries(p.modelos ?? {})) {
      if (!id.startsWith('fb:') || typeof m.nombre_freebuff !== 'string') continue
      if ((m.multiplicador ?? 0) > horas) continue
      const nota = m.notas?.[CATEGORIA_CODIGO] ?? null
      if (mejor.id === null || peso(nota) > peso(mejor.nota)) mejor = { id, nota, nombre: m.nombre_freebuff }
    }

    return mejor
  } catch {
    return { id: null, nota: null, nombre: null }
  }
}

/** Decide quién hace este agente de código: freebuff solo si su mejor modelo tiene MÁS nota que el mejor libre del router. */
const decidir = async ($: EngineInterface): Promise<Veredicto> => {
  const router = await mejorDelRouter($)
  const horas = await horasFreebuff($)
  const fb = await mejorDeFreebuff($, horas)
  const gana = fb.nombre !== null && peso(fb.nota) > peso(router.nota)
  const v: Veredicto = {
    quien: gana ? 'freebuff' : 'router',
    nota_router: router.nota,
    modelo_router: router.id,
    nota_freebuff: fb.nota,
    modelo_freebuff: fb.nombre,
    horas,
  }
  await update($, ultimo, () => v)

  return v
}

const textoVeredicto = (v: Veredicto | null): string => {
  if (v === null) return 'Modo auto: aún no ha decidido ningún agente.'
  const nota = (n: number | null): string => (n === null ? 'sin nota' : String(n))

  return `Último en auto: ${v.quien} (router ${v.modelo_router ?? 'ninguno libre'} ${nota(v.nota_router)} · freebuff ${v.modelo_freebuff ?? 'ninguno'} ${nota(v.nota_freebuff)} · ${v.horas} h).`
}

/** «3,3» en vez de 3.3333: una cifra decimal y coma. */
const horasEnLlano = (h: number): string => String(Math.round(h * 10) / 10).replace('.', ',')

/** Lo que dice el JSON de `fb.py estado` en una frase: las horas que quedan y el último trabajo. Null si no es ese JSON. */
const resumenFb = (crudo: string): string | null => {
  const ultima = crudo.split('\n').map(l => l.trim()).filter(l => l !== '').at(-1) ?? ''
  if (!ultima.startsWith('{')) return null
  try {
    const j = JSON.parse(ultima) as { horas_restantes?: unknown; trabajos?: unknown }
    const horas = typeof j.horas_restantes === 'number' ? `quedan ${horasEnLlano(j.horas_restantes)} h` : 'horas sin leer'
    const lista = Array.isArray(j.trabajos) ? (j.trabajos as { estado?: unknown; modelo?: unknown }[]) : []
    const t = lista.at(-1)
    const trabajo =
      t === undefined ? 'sin trabajos' : `${typeof t.estado === 'string' && t.estado !== '' ? t.estado : 'sin estado'}${typeof t.modelo === 'string' && t.modelo !== '' ? ` (${t.modelo})` : ''}`

    return `Horas de freebuff: ${horas} · último trabajo: ${trabajo}.`
  } catch {
    return null
  }
}

/** La salida corta de `fb.py estado` (las horas que quedan y el último trabajo), o por qué no la hay. */
const estadoFb = async ($: EngineInterface): Promise<string> => {
  try {
    if (!(await $.fs.exists(FB_PY))) return 'fb.py aún no existe: sin horas que mostrar.'
    // fb.py espera hasta 90 s la pantalla de inicio de freebuff: con menos, moriría sin cerrar bien
    const r = await $.process.run(['python', FB_PY, 'estado'], { timeoutMs: 120_000 })
    const una = r.stdout.replace(/\s+/g, ' ').trim()
    if (r.exitCode !== 0 || una === '') return 'fb.py estado no contestó.'
    const resumen = resumenFb(r.stdout)
    if (resumen !== null) return resumen

    return `fb.py: ${una.length > 300 ? `${una.slice(0, 299)}…` : una}`
  } catch {
    return 'fb.py estado no contestó.'
  }
}

/** Lo que hace /freebuff con un texto: el hook command.run y el campo de la pestaña llaman a esto (el campo no pasa por $.command.run). */
export async function atenderComando($: EngineInterface, ctx: ReturnType<typeof nuevoCtx>, e: { args: string; presentation?: { columns?: number } }): Promise<Respuesta> {
  const deConsola = await comandoConsola($, ctx, e.args, e.presentation?.columns)
  if (deConsola !== null) return deConsola
  const partes = e.args.trim().split(/\s+/).filter(p => p !== '')
  const orden = (partes[0] ?? '').toLowerCase()

  if (orden === 'on' || orden === 'off' || orden === 'auto') {
    // «on <modelo>» fija el modelo (el nombre exacto de freebuff); comandoConsola ya dejó fuera cualquier otro texto
    const modelo = orden === 'on' && partes.length > 1 ? await modeloConocido($, partes.slice(1).join(' ')) : null
    if (orden === 'on' && partes.length > 1 && modelo === null) return { text: USO }
    await $.store.set('modo', orden)
    await $.store.set('encendido', orden === 'on')
    try {
      await $.fs.write(AJUSTES_JSON, `${JSON.stringify({ modo: orden, modelo })}\n`)
    } catch {
      // sin el archivo compartido manda el almacén; el panel de /modelos no lo verá hasta la próxima orden
    }
    lineaEstado($, orden)
    const textos: Record<Modo, string> = {
      on: `freebuff encendido: los agentes de código (constructor) los hará freebuff en ${NIVEL_FREEBUFF}${modelo === null ? '' : ` con ${modelo}`}, solo si la sesión pasa por el router (${URL_ROUTER}). Apágalo con /freebuff off.`,
      auto: 'freebuff en automático: cada agente de código lo hace el más potente entre el mejor modelo libre del router y el mejor de freebuff que quepa en sus horas.',
      off: 'freebuff apagado: los agentes salen como siempre.',
    }

    return { text: sinPrefijo(textos[orden]) }
  }
  if (orden === 'estado') {
    const n = await read($, mandados)
    const { modo, modelo } = await ajustesActuales($)
    const lineas = [
      `freebuff ${modo === 'on' ? 'encendido' : modo === 'auto' ? 'en automático' : 'apagado'}${modo === 'on' && modelo !== null ? ` (fijado: ${modelo})` : ''}.`,
      `Esta sesión mandó ${n} ${n === 1 ? 'agente' : 'agentes'} a freebuff.`,
      ...(modo === 'auto' ? [textoVeredicto(await read($, ultimo))] : []),
      await estadoFb($),
      await lineaPestana($),
    ]

    return { text: sinPrefijo(lineas.join('\n')) }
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
      name: 'freebuff',
      description: 'Manda un encargo a freebuff (gratis) en su pestaña; /freebuff a secas la abre. También: on|off|auto|estado|nuevo|cerrar|cd <ruta>|modelo <nombre>',
      argumentHint: '[encargo] | on|off|auto|estado|nuevo|cerrar|cd <ruta>|modelo <nombre>',
      immediate: true,
    })
    try {
      const a = await ajustesActuales($)
      // un modo puesto antes de que existiera el archivo compartido solo estaba en el almacén: se copia para el panel
      if ((await leerAjustes($)) === null) await $.fs.write(AJUSTES_JSON, `${JSON.stringify(a)}\n`).catch(() => undefined)
      lineaEstado($, a.modo)
    } catch {
      // sin almacén: la línea se queda como estaba
    }
    await alArrancar($, ctx)

    return next(e)
  })

  on('command.run', { command: 'freebuff' }, ($, e) => atenderComando($, ctx, e))

  // Encendido: un agente de código pasa al agente freebuff en libre/rapido, con el prompt entero, si hay router.
  // Auto: igual, pero solo si el mejor modelo de freebuff que cabe en sus horas tiene más nota que el mejor libre del router.
  on('agent.spawn', async ($, e, next) => {
    const { modo, modelo } = await ajustesActuales($)
    // el panel de /modelos pudo cambiar el modo: la línea se pone al día aquí
    lineaEstado($, modo)
    if (modo === 'off') return next(e)
    // opencode en on y freebuff no: freebuff cede
    if (modo !== 'on' && (await opencodeEncendido($))) return next(e)
    if (!(await esDeCodigo($, e))) return next(e)
    if (!(await hayRouter($))) {
      if (!(await read($, avisado))) {
        await update($, avisado, () => true)
        $.ui.notice(e.tool_use_id, AVISO_SIN_ROUTER)
      }

      return next(e)
    }
    let prompt = modelo === null ? e.prompt : `Modelo: ${modelo}\n\n${e.prompt}`
    if (modo === 'auto') {
      const v = await decidir($)
      if (v.quien === 'router') return next(e)
      prompt = `Modelo: ${v.modelo_freebuff}\n\n${e.prompt}`
    }
    await update($, mandados, n => n + 1)

    return next({ ...e, subagentType: TIPO_FREEBUFF, model: NIVEL_FREEBUFF, prompt })
  }).catch(($, e, next) => next(e))
}
