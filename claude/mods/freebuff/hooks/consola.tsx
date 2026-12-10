import { atom, read, update } from 'claude-code'
import type { Elements, EngineInterface } from 'claude-code'

import type { ConsolaConv, ConsolaMsg, ConsolaSeg } from '../types'
import { atenderComando } from './register'

/**
 * La consola lateral de freebuff: una pestaña a la derecha donde el usuario escribe encargos y ve cómo avanzan. Quien
 * contesta es el motor (consola.py lanza fb.py), no Claude. El mod freebuff copia este archivo cambiando SOLO las
 * líneas de este bloque y las de los atoms (`plugin: 'freebuff'`).
 */
const MOTOR = 'freebuff' as const
export const PANE_ID = 'consola-freebuff'
export const HERRAMIENTA = 'freebuff_resultado'
export const HERRAMIENTA_MCP = 'mcp__freebuff__freebuff_resultado'
const SECCION_PROMPT = 'freebuff:consola'
const COMANDO = '/freebuff'
const PLACEHOLDER = 'Escribe a freebuff y pulsa Intro'
const AVISO_NO_VA = 'freebuff: no pude ejecutar consola.py'
const ACENTO = 'merged' // color de acento de la pestaña (clave de tema): spinner, › de cada mensaje, ⌂ y el cometa de la regla
const FASES_SIN_AVISO: readonly string[] = ['esperando', 'cerrando'] // fases en que callar es normal: no se avisa de «sin novedades»

export const CONSOLA_PY = '__MOTOR__/consola/consola.py'
const COLUMNAS_SIN_DATO = 66 // un tercio de 200: si no se sabe el ancho del terminal
const COLUMNAS_MIN = 40
const CADA_MS = 1500
const PAUSA_CAMPO_MS = 150 // lo que tarda en dibujarse el valor intermedio del campo (ver conservarCampo)
const FILAS_SIN_DATO = 40 // si el panel no dice cuántas filas tiene
const FILAS_CAMPO = 3 // el campo (hasta 2 filas) y la fila de botones (1): para saber si la ventana está al final
const FILAS_FIJAS = 4 // carpeta y regla de arriba; regla y línea de estado de abajo (todas de una fila)
const CACHE_MAX = 400
const COLA_CORTO = 60 // caracteres del texto que se enseña en «en cola: …»
const LINEA_PROMPT =
  'Lo que el usuario manda con /freebuff … o desde la pestaña freebuff lo hace freebuff, no tú: no lo repitas ni lo hagas. Para saber qué hizo, usa la herramienta freebuff_resultado.'

/** La lista de la que sale la nota de cada modelo de freebuff (la misma que lee register.tsx para el modo auto). */
export const POTENCIA_JSON = '__MOTOR__/listas/potencia.json'
/** Los modelos medidos a 0 h de saldo (igual que MODELOS_0H de fb.py): siempre se conocen aunque no se pueda leer la lista. */
const MODELOS_0H = ['Nemotron 3.5 Lightning']

/** Los nombres de los modelos de freebuff que se conocen: los de la lista de potencia (`fb:`) y los medidos a 0 h. */
export async function modelosFreebuff($: EngineInterface): Promise<string[]> {
  const nombres = [...MODELOS_0H]
  try {
    const p = JSON.parse(String(await $.fs.read(POTENCIA_JSON))) as { modelos?: Record<string, { nombre_freebuff?: unknown }> }
    for (const [id, m] of Object.entries(p.modelos ?? {})) {
      if (id.startsWith('fb:') && typeof m.nombre_freebuff === 'string' && !nombres.includes(m.nombre_freebuff)) nombres.push(m.nombre_freebuff)
    }
  } catch {
    // sin la lista: valen los medidos a 0 h
  }

  return nombres
}

/** El nombre exacto del modelo de freebuff que es `nombre` (sin mirar mayúsculas), o null si no es uno conocido. */
export async function modeloConocido($: EngineInterface, nombre: string): Promise<string | null> {
  const buscado = nombre.trim().toLowerCase()

  return (await modelosFreebuff($)).find(n => n.toLowerCase() === buscado) ?? null
}

const conv = atom({ plugin: 'freebuff', key: 'consola' } as const, { cwd: '', msgs: [] } as ConsolaConv)
const seguimiento = atom({ plugin: 'freebuff', key: 'seguimiento' } as const, { trabajoId: null, desde: 0, logueado: true } as ConsolaSeg)
const campo = atom({ plugin: 'freebuff', key: 'campo' } as const, '')

type Obj = Record<string, unknown>
/** Lo que comparten el registro y los hooks: el reloj del seguimiento (uno por sesión). */
type Ctx = { parar: (() => void) | null; ocupado: boolean }
export type Respuesta = { text?: string }

// ---------------------------------------------------------------------------- piezas (todas las que reciben `$`, arriba)

const txt = (v: unknown): string => (typeof v === 'string' ? v : '')

/** Claude Code ya antepone «<motor>: » a la salida del comando y a ui.log: el texto propio no lo repite. */
export const sinPrefijo = (t: string): string => t.replace(new RegExp(`^${MOTOR}(:\\s*|\\s+)`, 'i'), '')

/** Marcas de los avisos del momento (no del mensaje): «momento» se va al acabar el trabajo; «campo» al editar el texto. */
const MOMENTO = 'momento'
const CAMPO = 'campo'
const AVISO_CAMPO = `esto es el campo de ${MOTOR}: pulsa Esc para volver al chat`
/** Marca de las notas del OTRO motor («opencode: apagado…»): valen un momento, no se quedan en la pestaña. */
const OTRO = 'otro-motor'
const OTRO_VALE_MS = 20_000
const MAX_LINEA_CHAT = 140
const SIN_NOVEDAD_S = 180 // desde aquí la pestaña avisa de que el motor lleva rato sin escribir nada
const lista = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])
const num = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v : undefined)

/** Lo que la pestaña sabe de un mensaje además de ConsolaMsg (el tipo compartido no se toca). */
type Extra = { segundos?: number; inactivo?: number; fase?: string; ancla?: number; enviado?: number; fin?: number }
const ext = (m: ConsolaMsg): Extra => m as ConsolaMsg & Extra

// ---------------------------------------------------------------------------- animación (solo mientras hay algo que mover)

const CUADRO_MS = 90
const SPIN = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
const NUEVO_MS = 1500 // un mensaje recién enviado enseña su › en negrita
const FIN_MS = 2000 // lo que acaba de terminar enseña su ✓ en negrita
const COMETA = 8
const RENUEVA_MS = 4000 // cada sondeo alarga el latido: si el seguimiento muere, el latido se apaga solo
let latido: { cancel: () => void } | null = null
let latidoHasta = 0

/** Anima hasta `hasta` (ms del reloj del motor); Infinity mientras haya trabajo. Llamarlo cuando cambie el estado. */
function animar($: EngineInterface, hasta: number): void {
  latidoHasta = hasta
  if (latido !== null) return
  latido = $.clock.every(CUADRO_MS, async () => {
    if ((await $.clock.now()) > latidoHasta) {
      latido?.cancel()
      latido = null
    }
    try {
      $.ui.invalidate('ui.render')
    } catch {
      // sin superficie
    }
  })
}

/** Anima `ms` más desde ahora. */
async function animarDurante($: EngineInterface, ms: number): Promise<void> {
  try {
    animar($, (await $.clock.now()) + ms)
  } catch {
    // sin reloj: la pestaña se redibuja con cada sondeo
  }
}

const spinner = (ahora: number): string => SPIN[Math.floor(ahora / CUADRO_MS) % SPIN.length] ?? '⠋'

/** 73 → «1 min 13 s»; 45 → «45 s»; 3725 → «1 h 2 min» (igual que consola.py). */
export const duracion = (segundos: number): string => {
  const s = Math.round(segundos)
  if (s < 60) return `${s} s`
  if (s < 3600) return s % 60 === 0 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 60)} min ${s % 60} s`
  const m = Math.floor((s % 3600) / 60)

  return m === 0 ? `${Math.floor(s / 3600)} h` : `${Math.floor(s / 3600)} h ${m} min`
}

const VIEJA = /^(\d\d:\d\d:\d\d\s+)?(\S.*?)\s+\[(completed|error)\](.*)$/

/** Las líneas viejas «<herramienta> <objetivo> [completed]» se leen como «paso N · <herramienta> <objetivo>»; las nuevas (ya «paso N · …») no se tocan. */
export const limpiarProgreso = (texto: string): string => {
  let paso = 0

  return texto
    .split('\n')
    .map(linea => {
      const m = VIEJA.exec(linea)
      if (m === null) return linea
      paso++
      const motivoError = m[3] === 'error' ? ` · error${m[4].trim() === '' ? '' : `: ${m[4].trim()}`}` : ''

      return `${m[1] ?? ''}paso ${paso} · ${m[2].trim()}${motivoError}`
    })
    .join('\n')
}

/** Corre una orden de consola.py. Devuelve el JSON de la última línea, el texto crudo si no es JSON, o null si no corrió. */
async function llamar($: EngineInterface, orden: string, extra: readonly string[] = []): Promise<Obj | string | null> {
  try {
    const r = await $.process.run(['python', CONSOLA_PY, orden, '--motor', MOTOR, ...extra], { timeoutMs: 30_000 })
    const crudo = String(r.stdout)
    const ultima = crudo.split('\n').map(l => l.trim()).filter(l => l !== '').at(-1) ?? ''
    if (ultima.startsWith('{')) {
      try {
        return JSON.parse(ultima) as Obj
      } catch {
        // no era JSON entero: se devuelve el texto
      }
    }

    return r.exitCode === 0 && crudo.trim() !== '' ? crudo : null
  } catch {
    return null
  }
}

const esObj = (r: Obj | string | null): r is Obj => r !== null && typeof r === 'object'

/** Lo que va en pantalla cuando una orden falla. */
const motivo = (r: Obj | string | null): string => (esObj(r) ? txt(r.aviso) || txt(r.error) || AVISO_NO_VA : AVISO_NO_VA)

/** Si el driver no pudo listar la carpeta: su aviso y, si hay, los archivos «según el motor» (en vez de un «ninguno» falso). */
const colaCarpeta = (m: Obj): string => {
  const aviso = txt(m.aviso_carpeta).trim()
  if (aviso === '') return ''
  const segun = lista(m.archivos_segun_motor)

  return `\n${aviso}${segun.length > 0 ? `\narchivos (según el motor): ${segun.join(', ')}` : ''}`
}

const msgDeEstado = (m: Obj): ConsolaMsg =>
  ({
    trabajoId: typeof m.trabajo_id === 'string' ? m.trabajo_id : null,
    texto: txt(m.texto),
    estado: txt(m.estado),
    progreso: '', // el progreso de un trabajo en marcha se vuelve a leer entero con `seguir --desde 0`
    final: `${txt(m.final)}${colaCarpeta(m)}`.replace(/^\n/, ''),
    archivos: lista(m.archivos_cambiados),
    aviso: txt(m.aviso),
    segundos: num(m.segundos),
    inactivo: num(m.sin_novedad_s),
    fase: txt(m.fase),
  }) as ConsolaMsg

const nota = (texto: string, marca = ''): ConsolaMsg => ({ trabajoId: null, texto, estado: 'nota', progreso: '', final: '', archivos: [], aviso: marca })

const sinAvisos = (msgs: ConsolaMsg[], marcas: readonly string[]): ConsolaMsg[] => msgs.filter(m => !(m.estado === 'nota' && marcas.includes(m.aviso)))

/** Un aviso que vale solo ahora: sustituye al anterior de su clase y sale de la pestaña cuando deja de valer. */
async function avisarAhora($: EngineInterface, texto: string, marca: string): Promise<void> {
  await update($, conv, c => ({ ...c, msgs: [...sinAvisos(c.msgs, [marca]), nota(texto, marca)] }))
}

async function quitarAvisos($: EngineInterface, marcas: readonly string[]): Promise<void> {
  await update($, conv, c => ({ ...c, msgs: sinAvisos(c.msgs, marcas) }))
}

/**
 * Los envíos a consola.py van APARTE del comando y del Intro (F11): el comando vuelve al momento y el envío corre en una cola
 * propia (en orden).
 */
let envioPendiente: Promise<void> = Promise.resolve()

/** El texto que el usuario acaba de escribir en el campo, mientras se atiende su «/<motor> <texto>»: si el envío no sale, vuelve al campo. */
let textoDelCampo: string | null = null

const pararReloj = (ctx: Ctx): void => {
  if (ctx.parar !== null) ctx.parar()
  ctx.parar = null
}

/** Una vuelta del seguimiento: lee lo nuevo de `seguir`, lo suma a la pestaña y, al terminar, escribe la línea del chat UNA vez. */
async function vuelta($: EngineInterface, ctx: Ctx): Promise<void> {
  if (ctx.ocupado) return
  ctx.ocupado = true
  try {
    const seg = await read($, seguimiento)
    if (seg.trabajoId === null) {
      pararReloj(ctx)

      return
    }
    const r = await llamar($, 'seguir', ['--desde', String(seg.desde)])
    if (!esObj(r)) return
    if (r.ok === false) {
      if (txt(r.error).includes('ningún mensaje')) pararReloj(ctx)

      return
    }
    const tid = txt(r.trabajo_id) || seg.trabajoId
    const siguiente = txt(r.siguiente) // consola.py acaba de lanzar lo que esperaba en la cola
    const terminado = r.terminado === true
    const ahoraMs = await $.clock.now()
    const segundosR = num(r.segundos)
    const fase = txt(r.fase)
    let aviso = txt(r.aviso)
    if (aviso !== '' && fase === 'esperando' && !aviso.startsWith('esperando') && !aviso.startsWith('carpeta ocupada')) aviso = `esperando: ${aviso}`
    await update($, conv, c => ({
      ...c,
      msgs: c.msgs.map(m =>
        m.trabajoId === tid
          ? ({ ...m, estado: txt(r.estado) || m.estado, progreso: m.progreso + txt(r.progreso), aviso, segundos: segundosR, ancla: terminado || segundosR === undefined ? undefined : Math.min(ext(m).ancla ?? Infinity, ahoraMs - segundosR * 1000), inactivo: terminado ? undefined : num(r.sin_novedad_s), fase: txt(r.fase), fin: terminado ? ahoraMs : ext(m).fin, ...(terminado ? { final: `${txt(r.final)}${colaCarpeta(r)}`.replace(/^\n/, ''), archivos: lista(r.archivos_cambiados) } : {}) } as ConsolaMsg)
          : m,
      ),
    }))
    if (terminado) {
      await quitarAvisos($, [MOMENTO])
      if (yaAbierta) animar($, ahoraMs + FIN_MS) // el ✓ de lo que acaba de terminar sale en negrita y el latido se apaga solo
    }
    if (terminado || (r.progreso !== undefined && txt(r.progreso) !== '')) await seguirElFinal($)
    await update($, seguimiento, s => ({ ...s, desde: typeof r.desde === 'number' ? r.desde : s.desde }))
    if (terminado) {
      if (!seg.logueado) {
        await update($, seguimiento, s => ({ ...s, logueado: true }))
        const linea = sinPrefijo(txt(r.linea_chat))
        if (linea !== '') $.ui.log(linea.length > MAX_LINEA_CHAT ? `${linea.slice(0, MAX_LINEA_CHAT - 1).trimEnd()}…` : linea)
      }
      if (siguiente !== '' && siguiente !== tid) {
        // el primero en cola pasa a ser el trabajo que se sigue; el reloj no se para
        await update($, conv, c => {
          let hecho = false

          return { ...c, msgs: c.msgs.map(m => (!hecho && m.estado === 'en_cola' ? ((hecho = true), { ...m, trabajoId: siguiente, estado: 'trabajando', progreso: '' }) : m)) }
        })
        await update($, seguimiento, () => ({ trabajoId: siguiente, desde: 0, logueado: false }))
      } else pararReloj(ctx)
    }
  } catch {
    // una vuelta que falla se repite en la siguiente
  } finally {
    ctx.ocupado = false
  }
}

function seguir($: EngineInterface, ctx: Ctx): void {
  if (ctx.parar !== null) return
  // la función devuelve la promesa: el reloj espera a que acabe la vuelta antes de contar la siguiente
  const reloj = $.clock.every(CADA_MS, async () => {
    // el tiempo en vivo se redibuja en cada vuelta aunque el motor no diga nada nuevo; con la pestaña abierta el spinner sigue girando
    if (yaAbierta) await animarDurante($, RENUEVA_MS)
    try {
      $.ui.invalidate('ui.render')
    } catch {
      // sin superficie
    }

    return vuelta($, ctx)
  })
  ctx.parar = () => reloj.cancel()
}

/** La carpeta y el id de la sesión de Claude Code, para que consola.py ponga al día la carpeta de la pestaña. Vacío si no se pueden leer. */
async function datosSesion($: EngineInterface): Promise<string[]> {
  try {
    return ['--cwd-cc', await $.session.cwd(), '--sesion-cc', await $.session.id()]
  } catch {
    return []
  }
}

/** Pone al día la pestaña desde `estado`; si hay un trabajo en marcha, empieza (o sigue) a seguirlo. */
async function cargarEstado($: EngineInterface, ctx: Ctx): Promise<boolean> {
  const r = await llamar($, 'estado', await datosSesion($))
  if (!esObj(r) || r.ok === false) return false
  const msgs = (Array.isArray(r.mensajes) ? (r.mensajes as Obj[]) : []).map(msgDeEstado)
  await update($, conv, () => ({ cwd: txt(r.cwd), msgs }))
  if (r.activo !== true) await quitarAvisos($, [MOMENTO])
  const ultimo = msgs.filter(m => m.trabajoId !== null).at(-1)
  if (r.activo === true && ultimo !== undefined) {
    await update($, seguimiento, s => ({ trabajoId: ultimo.trabajoId, desde: 0, logueado: s.trabajoId === ultimo.trabajoId ? s.logueado : false }))
    seguir($, ctx)
  }

  return r.activo === true
}

/** consola.py contestó que lo escrito no es un modelo (entonces el texto es un mensaje para el motor). */
const noEsModelo = (r: Obj | string | null): boolean => esObj(r) && r.ok === false && txt(r.codigo) === 'no_es_modelo'

/** consola.py contestó que la carpeta de `cd` no existe. */
const noExisteCarpeta = (r: Obj | string | null): boolean =>
  esObj(r) && r.ok === false && (txt(r.codigo) === 'no_existe' || /no existe/i.test(txt(r.error) || txt(r.aviso)))

/** Órdenes sueltas del otro motor (el mensaje entero): no son un mensaje libre y su respuesta no significa «no llegó». */
const ORDEN_SUELTA = /^(?:on|off|auto|estado|probar|nuevo|cerrar)$|^(?:on|cd|modelo)\s/i

let serieOtro = 0

/** La nota del otro motor: sustituye a la anterior y se retira sola a los 20 s (si no la reemplazó otra). */
async function avisarOtro($: EngineInterface, texto: string): Promise<void> {
  const mia = ++serieOtro
  await avisarAhora($, texto, OTRO)
  void (async () => {
    try {
      await $.clock.sleep(OTRO_VALE_MS)
      if (serieOtro === mia) await quitarAvisos($, [OTRO])
    } catch {
      // sin reloj: la nota se va igualmente al teclear o al mandar
    }
  })()
}

/** Quita de un nombre de modelo el prefijo de proveedor y los sufijos de tamaño: «nvidia/nvidia/nemotron-3-ultra-550b-a55b» → «nemotron-3-ultra». */
export const modeloCorto = (nombre: string): string => {
  let n = nombre.slice(nombre.lastIndexOf('/') + 1)
  for (;;) {
    const m = n.replace(/[-:]a?\d+(?:\.\d+)?[bm]$/i, '')
    if (m === n || m === '') break
    n = m
  }

  return n
}

/** Acorta los nombres de modelo de un texto de la pestaña («modelo: <nombre>»); el completo sigue en `estado` y en la herramienta. */
const acortarModelos = (texto: string): string => texto.replace(/\bmodelo: (\S+)/g, (_t, nombre: string) => `modelo: ${modeloCorto(nombre)}`)

/**
 * La línea de la pestaña para `estado`: carpeta, cuántos mensajes y cómo va el último, tal como los dice `consola.py estado`.
 */
export async function lineaPestana($: EngineInterface): Promise<string> {
  const r = await llamar($, 'estado', await datosSesion($))
  if (!esObj(r) || r.ok === false) return 'pestaña: sin datos de consola.py'
  // las notas de la pestaña («carpeta cambiada…») no son mensajes del usuario: ni se cuentan ni son «el último»
  const msgs = (Array.isArray(r.mensajes) ? (r.mensajes as Obj[]) : []).filter(m => txt(m.estado) !== 'nota')
  const ultimo = msgs.at(-1)
  const cuantos = msgs.length === 1 ? '1 mensaje' : `${msgs.length} mensajes`

  return `pestaña: carpeta ${txt(r.cwd)} · ${cuantos} · último: ${ultimo === undefined ? 'ninguno' : txt(ultimo.estado) || 'sin estado'}`
}

/** Ancho con que se abre la pestaña: un tercio del terminal (mínimo 40; 66 sin dato), para poder ensancharla hasta el 45 % o estrecharla. */
export const anchoPestana = (columnasTerminal?: number): number =>
  typeof columnasTerminal === 'number' && Number.isFinite(columnasTerminal) && columnasTerminal > 0
    ? Math.max(COLUMNAS_MIN, Math.round(columnasTerminal / 3))
    : COLUMNAS_SIN_DATO

/** La última pintura dejó la ventana al final (o el árbol cabe): si llega texto nuevo, se vuelve a pegar al final. Si la persona subió, no. */
let pegado = true

/** True si la ventana de `bodyRows` filas, empezando en `offset`, llega al final de un árbol de `filas` filas (con una fila de margen) o el offset no se sabe. */
export const ventanaAlFinal = (offset: number, bodyRows: number, filas: number): boolean =>
  !Number.isFinite(offset) || offset + bodyRows >= filas - 1

/** Pega la ventana de la pestaña al final: el motor la mantiene ahí mientras el árbol crece, hasta que la persona la mueva. */
async function pegarAlFinal($: EngineInterface): Promise<void> {
  try {
    await $.ui.scroll({ in: PANE_ID, to: 'end' })
    pegado = true
  } catch {
    // sin pestaña pintada todavía o sin superficie: se pega en la siguiente
  }
}

/** La pestaña no estaba a la vista en la comprobación anterior (o es la primera). */
let vistaAntes = false
let vigia: { cancel: () => void } | null = null

/**
 * Al volver a la pestaña pulsando su título no hay evento (medido: `isFocused` del Pane no cambia a tiempo): un reloj ligero,
 * cada segundo y también sin trabajar, mira `$.ui.panes()` y, cuando la pestaña pasa de no verse a verse, la pega al final.
 * Mientras se ve no la vuelve a bajar: si la persona sube a propósito, se queda donde está.
 */
export function vigilarPestana($: EngineInterface): void {
  vigia?.cancel() // cada apertura empieza su reloj de cero (el anterior era de otra sesión o de la apertura anterior)
  vistaAntes = false
  try {
    vigia = $.clock.every(1000, async () => {
      try {
        const pane = (await $.ui.panes()).find(x => x.id === PANE_ID)
        const vista = pane !== undefined && pane.isShown && pane.isPlaced
        const antes = vistaAntes
        vistaAntes = vista
        if (alVolver(antes, vista)) await pegarAlFinal($)
      } catch {
        // sin superficie: no hay pestaña que mirar
      }
    }) as unknown as { cancel: () => void }
  } catch {
    vigia = null
  }
}

/** La pestaña estaba sin foco en la pintura anterior (o es la primera). */
let enfocadaAntes = false

/** True si la pestaña acaba de recibir el foco / volver a verse: ahí se pega al final. */
export const alVolver = (antes: boolean, ahora: boolean): boolean => ahora && !antes

/** Si la persona subió (la ventana no está al final) no se la baja. */
async function seguirElFinal($: EngineInterface): Promise<void> {
  if (pegado) await pegarAlFinal($)
}

/** Si la pestaña ya se abrió en esta sesión: las aperturas siguientes no mandan `columns`, para no pisar el ancho que el usuario arrastró. */
let yaAbierta = false

async function abrir($: EngineInterface, conFoco: boolean, columnasTerminal?: number): Promise<void> {
  try {
    const base = { id: PANE_ID, title: MOTOR, ...(yaAbierta ? {} : { columns: anchoPestana(columnasTerminal) }) }
    await $.ui.open(conFoco ? { ...base, focus: true } : base)
    yaAbierta = true
    void animarDurante($, NUEVO_MS) // al abrir, si hay un trabajo en marcha el spinner gira desde el primer cuadro (luego lo mantiene cada sondeo)
    vigilarPestana($)
    // al abrir o volver a la pestaña queda pegada al final (se ve el campo): el primer intento puede llegar antes de que
    // se pinte, así que se repite un par de veces; de mejor esfuerzo, no hace esperar al comando
    pegado = true
    void pegarAlFinal($)
    for (const ms of [150, 600, 1500]) setTimeout(() => void (pegado && pegarAlFinal($)), ms)
  } catch {
    // sin superficie (p. ej. claude -p): no hay pestaña que abrir
  }
}

/** Manda un mensaje al motor. Devuelve el motivo si no salió, o null si salió. */
async function enviar($: EngineInterface, ctx: Ctx, texto: string): Promise<{ aviso: string | null; n: string; cola?: boolean }> {
  let cwd = ''
  let sesion = ''
  try {
    ;[cwd, sesion] = await Promise.all([$.session.cwd(), $.session.id()])
  } catch {
    return { aviso: 'no pude leer la carpeta o la sesión de Claude Code', n: '' }
  }
  const r = await llamar($, 'enviar', [`--texto=${texto}`, '--cwd-cc', cwd, '--sesion-cc', sesion])
  if (!esObj(r) || r.ok !== true) {
    const aviso = motivo(r)
    await avisarAhora($, aviso, MOMENTO)

    return { aviso, n: '' }
  }
  await quitarAvisos($, [MOMENTO, CAMPO, OTRO])
  await cargarEstado($, ctx)
  // la carpeta de la pestaña es siempre la que usó `enviar` (si lo dice), aunque `estado` aún no la refleje
  const carpeta = txt(r.cwd)
  if (carpeta !== '') await update($, conv, c => ({ ...c, cwd: carpeta }))
  const tid = txt(r.trabajo_id)
  if (tid !== '') {
    // el mensaje recién enviado enseña su › en negrita un momento (NUEVO_MS): hace falta cuándo se envió
    try {
      const ahora = await $.clock.now()
      await update($, conv, c => ({ ...c, msgs: c.msgs.map(m => (m.trabajoId === tid ? ({ ...m, enviado: ahora } as ConsolaMsg) : m)) }))
      animar($, ahora + RENUEVA_MS)
    } catch {
      // sin reloj: el mensaje sale sin el efecto
    }
    await update($, seguimiento, () => ({ trabajoId: tid, desde: 0, logueado: false }))
    seguir($, ctx)
  }
  await pegarAlFinal($)

  return { aviso: null, n: typeof r.n === 'number' ? String(r.n) : txt(r.n), cola: r.en_cola === true }
}

/** Manda `texto` a consola.py sin hacer esperar a quien llama; si no sale, lo dice en la pestaña y en el chat y devuelve el texto al campo. */
function enviarAparte($: EngineInterface, ctx: Ctx, texto: string): void {
  const devolver = textoDelCampo
  const trabajo = envioPendiente.then(async () => {
    const { aviso } = await enviar($, ctx, texto)
    if (aviso === null) return
    try {
      $.ui.log(sinPrefijo(aviso))
    } catch {
      // sin chat
    }
    if (devolver !== null) await conservarCampo($, devolver)
  })
  envioPendiente = trabajo.catch(() => undefined)
}

async function cerrar($: EngineInterface): Promise<void> {
  // Cerrar no para el trabajo: consola.py lo deja acabar y el reloj de seguimiento sigue.
  await llamar($, 'cerrar') // vacía la cola en disco
  await update($, conv, c => ({ ...c, msgs: c.msgs.filter(m => m.estado !== 'en_cola') }))
  yaAbierta = false
  latidoHasta = 0 // sin pestaña abierta no hay nada que animar: el latido se apaga en su próximo cuadro
  try {
    await $.ui.close({ id: PANE_ID })
  } catch {
    // ya estaba cerrada
  }
}

async function alEscribir($: EngineInterface, valor: string): Promise<void> {
  await update($, campo, () => valor)
  await quitarAvisos($, [CAMPO, OTRO])
}

/**
 * Devuelve el texto al campo cuando el motor no lo recibió. El Input se vacía solo al pulsar Intro y lo tecleado manda hasta que el hook
 * dibuja OTRO valor: si el átomo ya valía `valor`, dibujarlo otra vez no cambia nada y el campo se queda en blanco. Pasar por '' y volver
 * en el mismo turno tampoco vale (se juntan en un dibujo; medido en vivo 27-10). Medido en vivo 27-10: un valor DISTINTO dibujado de
 * verdad (el texto y un espacio), una pausa para que se dibuje y luego el texto, deja el campo con el texto y con el teclado.
 */
async function conservarCampo($: EngineInterface, valor: string): Promise<void> {
  const intermedio = `${valor} `
  await update($, campo, () => intermedio)
  // la pausa corre aparte: quien llama no espera 150 ms (y si el usuario ha tecleado mientras tanto, su texto manda)
  void $.clock
    .sleep(PAUSA_CAMPO_MS)
    .then(() => update($, campo, a => (a === intermedio ? valor : a)))
    .catch(() => undefined)
}

/** «/opencode …» o «/freebuff …» escrito en el campo: es esa orden, de cualquiera de los dos motores (la misma lógica que command.run). */
const ORDEN_DE_MOTOR = /^\/(opencode|freebuff)(?:\s+([\s\S]*))?$/i

/**
 * Intro en el campo. Un texto normal va al motor de esta pestaña. «/opencode …» y «/freebuff …» son esas órdenes. Cualquier otra
 * barra (/clear, /modelos…) no se manda: el campo es del motor, no del chat. Si el motor no recibe el texto, el campo lo conserva.
 */
async function alEnviarCampo($: EngineInterface, ctx: Ctx, valor: string): Promise<void> {
  const t = valor.trim()
  if (t === '') {
    await update($, campo, () => '')

    return
  }
  const orden = ORDEN_DE_MOTOR.exec(t)
  if (orden !== null) {
    const comando = orden[1].toLowerCase()
    await update($, campo, () => '')
    await quitarAvisos($, [CAMPO])
    const args = (orden[2] ?? '').trim()
    let texto = ''
    let sinRecibir = false // el otro motor no recibió el mensaje: el texto vuelve al campo
    if (comando === MOTOR) {
      // una orden del propio motor se atiende llamando directo a lo mismo que hace el hook command.run: sin pasar por $.command.run
      // (si es un mensaje, el envío va aparte y, si falla, devuelve este texto al campo)
      textoDelCampo = valor
      try {
        const r = await atenderComando($, ctx, { args })
        texto = txt(r?.text)
      } catch {
        texto = `no pude ejecutar /${MOTOR} ${args}`.trim()
      } finally {
        textoDelCampo = null
      }
    } else {
      // la orden del OTRO motor sí pasa por $.command.run; si falla se explica
      try {
        const r = (await $.command.run({ command: comando, args } as never)) as Respuesta | undefined
        const t = txt(r?.text).trim()
        // la pestaña del otro motor NO sube sola al pulsar Esc (medido en vivo 27-10: sigue la de este motor): se dice lo que sí funciona
        if (args === '' || t === '' || t.startsWith('→')) texto = `→ ${comando} abierto: pulsa Esc y escribe /${comando} en el chat para verlo`
        // la respuesta del otro motor sale en ESTA pestaña: lleva delante su nombre para que no parezca de este
        else {
          texto = t.toLowerCase().startsWith(comando) ? t : `${comando}: ${t}`
          // un mensaje libre (no una orden) que no contesta «→ mensaje …» no llegó (p. ej. «sigue con el mensaje anterior»): no se pierde
          sinRecibir = !ORDEN_SUELTA.test(args)
        }
      } catch {
        texto = `no pude pasarlo a ${comando} desde aquí: escríbelo en el chat (pulsa Esc)`
      }
    }
    // la nota del OTRO motor vale un momento: se va al teclear, al mandar un mensaje o a los 20 s
    if (texto.trim() !== '') {
      if (comando === MOTOR) await avisarAhora($, sinPrefijo(texto), MOMENTO)
      else await avisarOtro($, texto)
    }
    // una orden (salga bien o mal) deja el campo vacío: su resultado o su error salen en la pestaña. Solo un mensaje que el motor no recibió vuelve al campo
    if (sinRecibir) await conservarCampo($, valor)

    return
  }
  if (t.startsWith('/')) {
    await avisarAhora($, AVISO_CAMPO, CAMPO)

    return
  }
  await abrir($, true)
  await update($, campo, () => '') // el Intro vuelve al momento: el envío va aparte
  textoDelCampo = valor
  try {
    enviarAparte($, ctx, t)
  } finally {
    textoDelCampo = null
  }
}

async function alCerrar($: EngineInterface): Promise<void> {
  await cerrar($)
}

async function registrarHerramienta($: EngineInterface): Promise<void> {
  try {
    await $.tool.register({
      name: HERRAMIENTA,
      description: `Lo que hizo ${MOTOR} (el motor de la pestaña ${MOTOR}) con lo que el usuario le mandó con ${COMANDO} o desde su pestaña: los últimos mensajes (hasta 30) con su estado, el modelo, la respuesta y los archivos que cambió. Úsala si el usuario pregunta qué hizo ${MOTOR} o su pedido lo necesita; no relances ese trabajo.`,
      inputSchema: { type: 'object', properties: { ultimos: { type: 'number', description: 'Cuántos mensajes (por defecto toda la conversación actual, 30 como mucho)' } } },
      isDeferred: false,
    })
  } catch {
    // sin registro de herramientas (pruebas viejas, claude -p): el resto del mod sigue
  }
}

async function alEmpezar($: EngineInterface, ctx: Ctx): Promise<void> {
  await registrarHerramienta($)
  try {
    await Promise.race([cargarEstado($, ctx), $.clock.sleep(5000)])
  } catch {
    // sin historial: la pestaña sale vacía
  }
}

/** Parte una palabra más larga que la fila: por `\\` o `/` si los trae (una ruta), y a ciegas solo si no hay otra. */
const trozos = (palabra: string, n: number): string[] => {
  const salida: string[] = []
  let resto = palabra
  while (resto.length > n) {
    const corte = Math.max(resto.lastIndexOf('\\', n - 1), resto.lastIndexOf('/', n - 1))
    const k = corte > 0 ? corte + 1 : n
    salida.push(resto.slice(0, k))
    resto = resto.slice(k)
  }
  salida.push(resto)

  return salida
}

/** Una línea al ancho n, partida por los espacios; solo una palabra que no cabe sola se parte (ver `trozos`). */
const ajustarLinea = (linea: string, n: number): string[] => {
  if (linea.length <= n) return [linea]
  const salida: string[] = []
  let actual: string | null = null
  for (const palabra of linea.split(' ')) {
    if (actual !== null && actual.length + 1 + palabra.length <= n) {
      actual += ` ${palabra}`
      continue
    }
    if (actual !== null) salida.push(actual)
    const partes = trozos(palabra, n)
    salida.push(...partes.slice(0, -1))
    actual = partes[partes.length - 1]
  }
  if (actual !== null) salida.push(actual)

  return salida
}

/** Ajusta un texto al ancho de la pestaña: una fila por tramo, sin cortar palabras. */
const filas = (texto: string, ancho: number): string[] => {
  const n = Math.max(20, ancho)

  return texto
    .replace(/\s+$/, '')
    .split('\n')
    .flatMap(linea => ajustarLinea(linea, n))
}

/** Un trozo de una fila con su estilo (cada uno es un Text). */
type Seg = { t: string; tenue?: boolean; negrita?: boolean; color?: string }
/** Una fila de la pestaña: todos sus trozos caben en UNA línea del ancho (si no, el conteo de ventanaAlFinal falla). */
type Fila = Seg[]

/** Las filas de un mensaje que ya no cambia (terminado): se calculan una vez por ancho, para que una conversación larga siga pintándose rápido. */
const cacheFilas = new Map<string, Fila[]>()

const RE_NOTA_CARPETA = /^carpeta cambiada a (.+)$/s
const esNotaCarpeta = (m: ConsolaMsg): boolean => m.estado === 'nota' && RE_NOTA_CARPETA.test(m.texto.trim())

/**
 * Las notas «carpeta cambiada a …» seguidas se juntan en la última; la nota lleva siempre la ruta.
 */
const juntarNotasCarpeta = (msgs: ConsolaMsg[]): ConsolaMsg[] => {
  const salida: ConsolaMsg[] = []
  for (const m of msgs) {
    const ant = salida.at(-1)
    if (ant !== undefined && esNotaCarpeta(m) && esNotaCarpeta(ant)) salida.pop()
    salida.push(m)
  }

  return salida
}

const corto = (t: string, n: number): string => {
  const l = t.replace(/\s+/g, ' ').trim()

  return l.length <= n ? l : `${l.slice(0, n - 1).trimEnd()}…`
}

const sangria = (n: number): Seg => ({ t: ' '.repeat(n) })

/** Recorta `t` a `n` columnas con «…» al final. */
const recortar = (t: string, n: number): string => (n <= 0 ? '' : t.length <= n ? t : n === 1 ? '…' : `${t.slice(0, n - 1).trimEnd()}…`)

/** Recorta `t` a `n` columnas con «…» al principio (de una ruta importa el final). */
const recortarIzq = (t: string, n: number): string => (n <= 0 ? '' : t.length <= n ? t : n === 1 ? '…' : `…${t.slice(t.length - (n - 1))}`)

/** Red de seguridad: ninguna fila pasa de `n` columnas (si no, el conteo de ventanaAlFinal falla); lo que sobra se recorta con «…». */
const ajustarFila = (f: Fila, n: number): Fila => {
  const salida: Fila = []
  let usado = 0
  for (const s of f) {
    if (usado + s.t.length <= n) {
      salida.push(s)
      usado += s.t.length
      continue
    }
    if (n - usado > 0) salida.push({ ...s, t: recortar(s.t, n - usado) })
    break
  }

  return salida
}

/** Un texto partido al ancho que deja el glifo `g`: la primera fila lleva `g` y las siguientes su sangría. */
const bloque = (texto: string, ancho: number, g: Seg, estilo: Omit<Seg, 't'> = {}): Fila[] =>
  filas(texto, ancho - g.t.length).map((l, i) => [i === 0 ? g : sangria(g.t.length), { t: l === '' ? ' ' : l, ...estilo }])

const nombreArchivo = (ruta: string): string => {
  const n = ruta.replace(/[\\/]+$/, '').split(/[\\/]/).at(-1)

  return n === undefined || n === '' ? ruta : n
}

/** Hasta 3 nombres cortos y «+n» si hay más: «a.py, b.py, c.py +2». */
const archivosCortos = (archivos: string[]): string => {
  const nombres = archivos.map(nombreArchivo)
  const resto = nombres.length - 3

  return `${nombres.slice(0, 3).join(', ')}${resto > 0 ? ` +${resto}` : ''}`
}

/** Los segundos de un mensaje: en vivo (desde el ancla) mientras trabaja, los guardados al acabar. */
const segundosDe = (m: ConsolaMsg, ahoraMs: number): number | undefined => {
  const { ancla, segundos } = ext(m)

  return m.estado === 'trabajando' && ancla !== undefined ? Math.max(0, (ahoraMs - ancla) / 1000) : segundos
}

const textoTrabajando = (m: ConsolaMsg, ahoraMs: number): string => {
  const s = segundosDe(m, ahoraMs)

  return s === undefined ? 'trabajando' : `trabajando · ${duracion(s)}`
}

const PASOS_VISIBLES = 4 // las últimas líneas de progreso que se ven sin pulsar «ver pasos»

const filasDeMensaje = (m: ConsolaMsg, ancho: number, ahoraMs: number, pasos: boolean): Fila[] => {
  m = { ...m, progreso: acortarModelos(limpiarProgreso(m.progreso)) }
  const tenue = { tenue: true }
  if (m.estado === 'nota') return bloque(m.texto, ancho, { t: '  · ', ...tenue }, tenue)
  if (m.estado === 'en_cola') return bloque(`en cola: ${corto(m.texto, COLA_CORTO)}`, ancho, { t: '  ◷ ', ...tenue }, tenue)
  const { inactivo, fase, enviado, fin } = ext(m)
  const trabajando = m.estado === 'trabajando'
  const nuevo = enviado !== undefined && ahoraMs - enviado < NUEVO_MS
  const f: Fila[] = bloque(m.texto, ancho, { t: '› ', color: ACENTO, negrita: nuevo }, { negrita: true })
  // el tiempo total que el motor escribió en el progreso («terminó en …») sube al resumen y no se repite entre los pasos
  let progreso = m.progreso
  let tiempoFinal: string | undefined
  if (!trabajando) {
    const mt = /^(?:\d\d:\d\d:\d\d\s+)?(terminó en [^\n]+)$/m.exec(progreso)
    if (mt !== null) {
      tiempoFinal = (mt[1] ?? '').trim()
      progreso = progreso.replace(mt[0], '')
    }
  }
  // los pasos: trabajando, las últimas líneas; al acabar con respuesta o aviso se ocultan (salvo «ver pasos»); sin ninguno de los dos, las últimas
  const lineas = progreso
    .split('\n')
    .map(l => l.trimEnd())
    .filter(l => l.trim() !== '')
  const remate = m.final.trim() !== '' || m.aviso.trim() !== ''
  const visibles = pasos ? lineas : !trabajando && remate ? [] : lineas.slice(-PASOS_VISIBLES)
  for (const l of visibles) f.push(...bloque(l, ancho, { t: '  │ ', ...tenue }, tenue))
  if (trabajando) {
    f.push([{ t: `  ${spinner(ahoraMs)} `, color: ACENTO }, { t: textoTrabajando(m, ahoraMs) }])
    if (inactivo !== undefined && inactivo >= SIN_NOVEDAD_S && !FASES_SIN_AVISO.includes(fase ?? '')) {
      f.push(...bloque(`sin novedades desde hace ${duracion(inactivo)} · /${MOTOR} nuevo si no avanza`, ancho, { t: '  ⚠ ', color: 'warning' }, { color: 'warning' }))
    }
  } else {
    // el resumen: icono, cuánto tardó y los archivos que cambió (si oc.py/fb.py ya escribió el tiempo en el progreso, no se repite)
    const segundos = segundosDe(m, ahoraMs)
    const tiempo = tiempoFinal ?? (segundos === undefined ? undefined : m.estado === 'hecho' ? `terminó en ${duracion(segundos)}` : `paró tras ${duracion(segundos)}`)
    const archivos = archivosCortos(m.archivos)
    if (tiempo !== undefined || archivos !== '') {
      const fresco = fin !== undefined && ahoraMs - fin < FIN_MS
      const hecho = m.estado === 'hecho'
      const fallo = m.estado === 'fallo'
      const icono: Seg = { t: `  ${hecho ? '✓' : fallo ? '✗' : '■'} `, color: hecho ? 'success' : fallo ? 'error' : 'warning', negrita: fresco }
      const fila: Fila = [icono]
      let usado = icono.t.length
      if (tiempo !== undefined) {
        fila.push({ t: tiempo, ...tenue })
        usado += tiempo.length
      }
      if (archivos !== '') {
        if (tiempo !== undefined) {
          fila.push({ t: ' · ', ...tenue })
          usado += 3
        }
        fila.push({ t: recortar(archivos, ancho - usado) })
      }
      f.push(fila)
    }
  }
  // el progreso (si se ve) ya termina con la misma línea que el aviso o la respuesta final (p. ej. «sin modelo gratis: …»): no se repite
  let ultima = visibles.at(-1)?.trim() ?? ''
  for (const texto of [m.aviso, m.final]) {
    if (texto.trim() === '' || texto.trim() === ultima) continue
    f.push(...bloque(texto, ancho, sangria(2)))
    ultima = texto.trim()
  }

  return f
}

// ---------------------------------------------------------------------------- el comando

/**
 * Lo que /freebuff hace con la consola. Devuelve null si el texto es una orden de hoy (on, off, auto, estado) para
 * que register.tsx la atienda. Las órdenes de la consola solo valen si son el mensaje entero.
 */
export async function comandoConsola($: EngineInterface, ctx: Ctx, args: string, columnasTerminal?: number): Promise<Respuesta | null> {
  const t = args.trim()
  if (t === '') {
    await abrir($, true, columnasTerminal)
    // la carpeta de la pestaña es la de la sesión de Claude Code desde que se abre, no desde el primer mensaje
    await cargarEstado($, ctx)

    return {}
  }
  const partes = t.split(/\s+/)
  const orden = partes[0].toLowerCase()
  // «on» solo, u «on <modelo>» con un modelo de freebuff conocido, es la orden de hoy; «on algo más» es un mensaje para el motor
  if (orden === 'on' && (partes.length === 1 || (await modeloConocido($, partes.slice(1).join(' '))) !== null)) return null
  if ((orden === 'off' || orden === 'auto' || orden === 'estado') && partes.length === 1) return null

  if (orden === 'nuevo' && partes.length === 1) {
    const r = await llamar($, 'nuevo')
    if (!esObj(r) || r.ok !== true) {
      return { text: sinPrefijo(motivo(r)) }
    }
    await cargarEstado($, ctx)
    const aviso = txt(r.aviso).trim()
    if (aviso !== '') await avisarAhora($, aviso, MOMENTO)

    return { text: aviso === '' ? 'conversación nueva.' : `conversación nueva. ${aviso}` }
  }
  if (orden === 'cerrar' && partes.length === 1) {
    await cerrar($)

    return {}
  }
  if (orden === 'cd' && partes.length >= 2) {
    const ruta = t.slice(2).trim()
    const r = await llamar($, 'cd', ['--ruta', ruta])
    // «cd src y arregla el test»: si la ruta no existe y lleva espacios, el texto entero es un mensaje para el motor
    const esFrase = partes.length > 2 && noExisteCarpeta(r)
    if (!esFrase) {
      if (!esObj(r) || r.ok !== true) {
        return { text: sinPrefijo(motivo(r)) }
      }
      await cargarEstado($, ctx)
      const carpeta = txt(r.cwd)
      if (carpeta !== '') await update($, conv, c => ({ ...c, cwd: carpeta }))

      return { text: `carpeta cambiada a ${txt(r.cwd) || ruta}` }
    }
  }
  if (orden === 'modelo' && partes.length >= 2 && !t.includes(':') && !t.includes('\n')) {
    const r = await llamar($, 'modelo', ['--nombre', partes.slice(1).join(' ')])
    // si consola.py dice que eso no es un modelo, el texto entero es un mensaje para el motor
    if (!noEsModelo(r)) {
      if (!esObj(r) || r.ok !== true) {
        return { text: sinPrefijo(motivo(r)) }
      }

      return { text: `modelo ${txt(r.modelo) || 'auto'}` }
    }
  }

  // cualquier otro texto es un mensaje para el motor
  await abrir($, true, columnasTerminal)
  // el envío va aparte: el comando vuelve ya (consola.py y el lanzamiento tardan lo que tarden); si no sale, la pestaña y el chat lo dicen
  enviarAparte($, ctx, t)

  // la línea es la salida del propio comando: sin ella Claude Code no guarda la orden local
  return { text: '→ mensaje enviado' }
}

// ---------------------------------------------------------------------------- lo que register.tsx engancha
// (los `on(...)` van escritos a mano en register.tsx: el validador no deja pasar `on` a otra función)

export const nuevoCtx = (): Ctx => ({ parar: null, ocupado: false })

/** session.start: registra la herramienta y pinta el historial guardado (la pestaña no se abre sola). */
export async function alArrancar($: EngineInterface, ctx: Ctx): Promise<void> {
  await alEmpezar($, ctx)
}

/** Las dos últimas carpetas de una ruta («proyectos\x»), con el separador de la propia ruta. */
const ultimasCarpetas = (ruta: string): string =>
  ruta
    .split(/[\\/]+/)
    .filter(p => p !== '')
    .slice(-2)
    .join(ruta.includes('\\') ? '\\' : '/')

/** La regla de una fila: tenue y quieta, o (con `ahora`) con el cometa de 8 celdas `━` en acento que la recorre. */
const regla = (ancho: number, ahora: number | null): Fila => {
  if (ahora === null) return [{ t: '─'.repeat(ancho), tenue: true }]
  const pos = (Math.floor(ahora / 45) % (ancho + COMETA)) - COMETA
  const ini = Math.max(0, pos)
  const fin = Math.min(ancho, pos + COMETA)

  return [
    { t: '─'.repeat(ini), tenue: true },
    { t: '━'.repeat(Math.max(0, fin - ini)), color: ACENTO },
    { t: '─'.repeat(ancho - Math.max(ini, fin)), tenue: true },
  ].filter(s => s.t !== '')
}

const anchoDe = (f: Fila): number => f.reduce((n, s) => n + s.t.length, 0)

/** «ver pasos»: el progreso entero en todos los mensajes (si no, las últimas líneas, y nada al acabar con respuesta). Vive en el módulo, no en un átomo. */
let verPasos = false

function alternarPasos($: EngineInterface): void {
  verPasos = !verPasos
  try {
    $.ui.invalidate('ui.render')
  } catch {
    // sin superficie
  }
}

/** ui.render de la pestaña: carpeta, conversación, regla y estado, campo y botones. */
export async function pintarPestana($: EngineInterface, e: Parameters<EngineInterface['ui']['resolve']>[0], ctx: Ctx) {
  // la tabla de elementos con Input y Button (la del terminal; la unión de superficies no los garantiza todos en el tipo)
  const { Box, Text, Input, Button } = $.ui.resolve(e) as unknown as Elements['terminal']
  const c = await read($, conv)
  const escrito = await read($, campo)
  const props = (e as { props?: { bodyColumns?: number; scroll?: { bodyRows?: number; offset?: number } } }).props
  // una columna libre: una fila que llena justo bodyColumns puede desplazar el borde izquierdo en algunos terminales
  // al volver a la pestaña (pasa a tener el foco o a verse) se pega al final: el campo a la vista. Solo en ese cambio: si la
  // persona sube a propósito durante la visita, no se la baja (las pinturas siguientes no vuelven a pegar).
  const enfocada = Boolean((e as { props?: { isFocused?: boolean } }).props?.isFocused)
  if (alVolver(enfocadaAntes, enfocada)) void pegarAlFinal($)
  enfocadaAntes = enfocada
  const ancho = Number(props?.bodyColumns ?? 80) - 1
  const alto = Number(props?.scroll?.bodyRows)
  const maxFilas = Number.isFinite(alto) && alto > 0 ? alto : FILAS_SIN_DATO
  const ahoraMs = await $.clock.now()
  const pasos = verPasos
  const msgs = juntarNotasCarpeta(c.msgs)
  // los mensajes terminados no cambian: sus filas se calculan una vez (la clave lleva todo lo que cambia el dibujo)
  const cuerpo: Fila[] = msgs.flatMap((m, i) => {
    let filasM: Fila[]
    if (m.estado === 'trabajando' || m.estado === 'en_cola') filasM = filasDeMensaje(m, ancho, ahoraMs, pasos)
    else {
      const { fin, enviado } = ext(m)
      const fresco = fin !== undefined && ahoraMs - fin < FIN_MS
      const nuevo = enviado !== undefined && ahoraMs - enviado < NUEVO_MS
      const clave = `${ancho}|${m.trabajoId ?? ''}|${m.estado}|${m.texto}|${m.progreso.length}|${m.final.length}|${m.aviso}|${m.archivos.join('/')}|${ext(m).segundos ?? ''}|${pasos ? 1 : 0}|${fresco ? 1 : 0}|${nuevo ? 1 : 0}`
      let cacheada = cacheFilas.get(clave)
      if (cacheada === undefined) {
        cacheada = filasDeMensaje(m, ancho, ahoraMs, pasos)
        if (cacheFilas.size >= CACHE_MAX) cacheFilas.clear()
        cacheFilas.set(clave, cacheada)
      }
      filasM = cacheada
    }
    // una fila en blanco separa cada mensaje del anterior (las notas y «en cola» van pegadas al bloque de arriba)
    return i > 0 && m.estado !== 'nota' && m.estado !== 'en_cola' ? [[{ t: ' ' }], ...filasM] : filasM
  })
  // arriba, la carpeta y una regla quieta; abajo, la regla con el barrido y la línea de estado
  const cabeza: Fila = [{ t: '⌂ ', color: ACENTO }, c.cwd === '' ? { t: 'sin carpeta', tenue: true } : { t: recortarIzq(c.cwd, ancho - 2), tenue: true }]
  const trabajo = [...c.msgs].reverse().find(m => m.estado === 'trabajando')
  const izq: Fila = trabajo !== undefined ? [{ t: `${spinner(ahoraMs)} `, color: ACENTO }, { t: textoTrabajando(trabajo, ahoraMs) }] : [{ t: '● ', tenue: true }, { t: 'listo', tenue: true }]
  const carpetas = recortarIzq(ultimasCarpetas(c.cwd), ancho - anchoDe(izq) - 3)
  const der: Fila = carpetas === '' ? [{ t: ' ' }] : [{ t: '⌂ ', color: ACENTO }, { t: carpetas, tenue: true }]
  // toda la conversación se pinta: el Pane la desplaza (rueda, flechas, RePág/AvPág) y el campo y los botones quedan al final del árbol.
  // Las filas de arriba y de abajo (FILAS_FIJAS) cuentan aquí: la ventana está pegada al final si llega justo debajo de ellas
  const offset = Number(props?.scroll?.offset)
  pegado = ventanaAlFinal(offset, maxFilas, cuerpo.length + FILAS_FIJAS + FILAS_CAMPO)
  const fila = (f: Fila) => (
    <Box flexDirection="row">
      {ajustarFila(f, ancho).map(s => (
        <Text color={s.color} bold={s.negrita} dimColor={s.tenue}>
          {s.t}
        </Text>
      ))}
    </Box>
  )

  return (
    <Box flexDirection="column">
      {fila(cabeza)}
      {fila(regla(ancho, null))}
      {cuerpo.map(fila)}
      {fila(regla(ancho, trabajo !== undefined ? ahoraMs : null))}
      <Box flexDirection="row" justifyContent="space-between" width={ancho}>
        {fila(izq)}
        {fila(der)}
      </Box>
      <Input
        key="campo"
        autoFocus
        placeholder={PLACEHOLDER}
        submitLabel="enviar"
        value={escrito}
        onInput={(v: string) => void alEscribir($, v)}
        onSubmit={(v: string) => void alEnviarCampo($, ctx, v)}
      />
      <Box flexDirection="row" columnGap={2}>
        <Button label="Cerrar" onPress={() => void alCerrar($)} />
        <Button key="ver-pasos" label={pasos ? 'ocultar pasos' : 'ver pasos'} onPress={() => alternarPasos($)} />
      </Box>
    </Box>
  )
}

/** tool.call de freebuff_resultado: el texto de `consola.py leer`. */
export async function leerResultado($: EngineInterface, ultimos: unknown): Promise<{ result: string }> {
  const k = Number(ultimos)
  const extra = Number.isFinite(k) && k > 0 ? ['--ultimos', String(Math.floor(k))] : []
  const r = await llamar($, 'leer', extra)

  return { result: typeof r === 'string' ? r.trim() : esObj(r) ? motivo(r) : AVISO_NO_VA }
}

/** La sección de una línea para prompt.compose. */
export const seccionPrompt = (): { id: string; text: string; scope: 'session' } => ({ id: SECCION_PROMPT, text: LINEA_PROMPT, scope: 'session' })
